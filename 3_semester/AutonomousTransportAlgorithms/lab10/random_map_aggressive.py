import math
from collections import deque

import numpy as np

from gym_duckietown.tasks.task_solution import TaskSolution


class RandomMapAggressiveTaskSolution(TaskSolution):
    LANE_POINTS = 81
    POS_TOL = 0.05
    GOAL_TOL = 0.06
    LINK_TOL = 0.075

    START_HEADING_WEIGHT = 0.18
    SIDE_CLEARANCE = 0.19
    FRONT_CLEARANCE = 0.26
    FAR_CLEARANCE = 1.2

    MAX_SPEED = 0.72
    MIN_SPEED = 0.08
    MAX_ANGLE = 2.3
    TURN_ERROR = 0.75

    def __init__(self, generated_task):
        super().__init__(generated_task)
        self.logger = None

    def _wrap(self, angle):
        return (angle + math.pi) % (2.0 * math.pi) - math.pi

    def _cell_of(self, point, tile_size):
        return tuple(
            np.floor(np.asarray(point) / tile_size).astype(int)
        )

    def _load_tiles(self, env):
        return {
            tuple(tile["coords"]): tile
            for tile in env.drivable_tiles
        }

    def _read_goal(self, env, tiles, tile_size):
        raw = np.asarray(
            self.generated_task["target_coordinates"][0],
            dtype=float
        ).reshape(-1)

        looks_like_cell = (
            raw.size == 2
            and np.allclose(raw, np.round(raw))
            and tuple(raw.astype(int)) in tiles
        )

        if looks_like_cell:
            cell = tuple(raw.astype(int))
            point = (np.array(cell) + 0.5) * tile_size
            return cell, point, True

        point = raw[[0, 2]] if raw.size >= 3 else raw[:2]
        cell = self._cell_of(point, tile_size)
        return cell, point, False

    def _build_lanes(self, tiles):
        lanes = {}
        by_tile = {}
        t = np.linspace(0, 1, self.LANE_POINTS)[:, None]

        for cell, tile in tiles.items():
            by_tile[cell] = []

            for index, curve in enumerate(tile["curves"]):
                control = np.asarray(curve)[:, [0, 2]]

                points = (
                    (1 - t) ** 3 * control[0]
                    + 3 * t * (1 - t) ** 2 * control[1]
                    + 3 * t ** 2 * (1 - t) * control[2]
                    + t ** 3 * control[3]
                )

                node = (cell, index)
                lanes[node] = points
                by_tile[cell].append(node)

        return lanes, by_tile

    def _build_reverse_edges(self, lanes, by_tile, tile_size):
        reverse = {node: [] for node in lanes}

        for node, points in lanes.items():
            x, z = node[0]

            neighbors = [
                (x - 1, z),
                (x + 1, z),
                (x, z - 1),
                (x, z + 1),
            ]

            for neighbor in neighbors:
                for other in by_tile.get(neighbor, []):
                    gap = np.linalg.norm(
                        points[-1] - lanes[other][0]
                    )

                    if gap < self.LINK_TOL * tile_size:
                        reverse[other].append(node)

        return reverse

    def _mark_reachable(self, goal_cells, reverse):
        queue = deque(goal_cells)
        next_node = {node: None for node in goal_cells}

        while queue:
            node = queue.popleft()

            for previous in reverse[node]:
                if previous not in next_node:
                    next_node[previous] = node
                    queue.append(previous)

        return next_node

    def _pick_initial_lane(self, env, start_cell, by_tile, lanes, next_node):
        position = env.cur_pos[[0, 2]]

        heading = np.array([
            math.cos(env.cur_angle),
            -math.sin(env.cur_angle),
        ])

        options = []

        for node in by_tile.get(start_cell, []):
            if node not in next_node:
                continue

            points = lanes[node]
            distances = np.linalg.norm(points - position, axis=1)
            index = int(np.argmin(distances))

            tangent = (
                points[min(index + 1, self.LANE_POINTS - 1)]
                - points[max(index - 1, 0)]
            )
            tangent /= max(np.linalg.norm(tangent), 1e-9)

            cost = distances[index] + self.START_HEADING_WEIGHT * (
                1.0 - np.dot(heading, tangent)
            )

            options.append((cost, node, index))

        if not options:
            return None

        _, node, index = min(options)
        return node, index

    def _collect_route(self, first_node, next_node):
        route = []
        node = first_node

        while node is not None:
            route.append(node)
            node = next_node[node]

        return route

    def _assemble_trajectory(
        self,
        route,
        lanes,
        target_point,
        target_is_cell,
        initial_index,
    ):
        segments = [lanes[node] for node in route[:-1]]
        last = lanes[route[-1]]

        stop_index = int(np.argmin(
            np.linalg.norm(last - target_point, axis=1)
        ))
        stop_index = int(np.clip(stop_index, 15, 65))

        if len(route) == 1:
            stop_index = max(initial_index, stop_index)

        segments.append(last[:stop_index + 1])

        if not target_is_cell:
            gap = np.linalg.norm(last[stop_index] - target_point)
            if gap > 0.03:
                segments.append(
                    np.linspace(last[stop_index], target_point, 21)
                )

        trajectory = np.vstack(segments)

        keep = np.r_[
            True,
            np.linalg.norm(
                np.diff(trajectory, axis=0), axis=1
            ) > 1e-8,
        ]

        return trajectory[keep]

    def _arc_length(self, trajectory):
        distances = np.linalg.norm(
            np.diff(trajectory, axis=0), axis=1
        )

        return np.r_[0, np.cumsum(distances)]

    def _point_at(self, distance, arc, trajectory):
        return np.stack([
            np.interp(distance, arc, trajectory[:, 0]),
            np.interp(distance, arc, trajectory[:, 1]),
        ], axis=-1)

    def _read_obstacles(self, env, position, direction, memory):
        obstacles = []
        current = {}

        for obj in env.objects:
            if getattr(obj, "kind", None) != "duckiebot":
                continue

            other = np.asarray(obj.pos)[[0, 2]].copy()
            key = id(obj)

            motion = other - memory.get(key, other)
            current[key] = other

            if np.linalg.norm(other - position) > self.FAR_CLEARANCE:
                continue

            alignment = np.dot(direction, motion) / max(
                np.linalg.norm(motion), 1e-9
            )

            clearance = (
                self.SIDE_CLEARANCE
                if alignment < -0.5
                else self.FRONT_CLEARANCE
            )

            obstacles.append((other, motion, clearance))

        return obstacles, current

    def _safety_margin(
        self,
        speed,
        position,
        lane_point,
        progress,
        arc,
        trajectory,
        obstacles,
    ):
        predicted = (
            position
            + self._point_at(
                np.minimum(
                    arc[-1],
                    progress + self.TIMES * speed * 0.0466
                ),
                arc,
                trajectory,
            )
            - lane_point
        )

        margins = []

        for other, motion, clearance in obstacles:
            future = other + self.TIMES[:, None] * motion

            distance = np.min(
                np.linalg.norm(predicted - future, axis=1)
            )

            margins.append(distance - clearance)

        return min(margins, default=1.0)

    def _choose_speed(
        self,
        desired,
        position,
        lane_point,
        progress,
        arc,
        trajectory,
        obstacles,
    ):
        candidates = [
            desired,
            desired * 0.7,
            desired * 0.4,
            0.0,
        ]

        scores = [
            self._safety_margin(
                speed,
                position,
                lane_point,
                progress,
                arc,
                trajectory,
                obstacles,
            )
            for speed in candidates
        ]

        safe = [
            index
            for index, score in enumerate(scores)
            if score >= 0.0
        ]

        if safe:
            return candidates[safe[0]]

        return candidates[int(np.argmax(scores))]

    def solve(self):
        env = self.generated_task["env"]
        tile_size = env.road_tile_size

        tiles = self._load_tiles(env)
        goal_cell, target_point, target_is_cell = self._read_goal(
            env, tiles, tile_size
        )

        start_cell = self._cell_of(
            env.cur_pos[[0, 2]], tile_size
        )

        lanes, by_tile = self._build_lanes(tiles)
        reverse = self._build_reverse_edges(
            lanes, by_tile, tile_size
        )

        goal_cells = by_tile.get(goal_cell, [])
        if not goal_cells:
            return

        next_node = self._mark_reachable(goal_cells, reverse)

        initial = self._pick_initial_lane(
            env, start_cell, by_tile, lanes, next_node
        )

        if initial is None:
            return

        first_node, initial_index = initial
        route = self._collect_route(first_node, next_node)

        trajectory = self._assemble_trajectory(
            route,
            lanes,
            target_point,
            target_is_cell,
            initial_index,
        )

        arc = self._arc_length(trajectory)
        progress = arc[min(initial_index, len(arc) - 1)]

        self.TIMES = np.array(
            [1, 3, 6, 9, 12, 15, 18, 21],
            dtype=float
        )

        memory = {}

        for _ in range(getattr(env, "max_steps", 1500)):
            position = env.cur_pos[[0, 2]].copy()
            angle = env.cur_angle

            low = max(
                0,
                int(np.searchsorted(arc, progress - 0.1)) - 1
            )
            high = min(
                len(arc),
                int(np.searchsorted(arc, progress + 0.3)) + 1
            )

            nearest = low + int(np.argmin(
                np.linalg.norm(
                    trajectory[low:high] - position, axis=1
                )
            ))

            progress = max(progress, arc[nearest])
            remaining = arc[-1] - progress

            if remaining < self.GOAL_TOL:
                if np.linalg.norm(
                    position - trajectory[-1]
                ) < self.POS_TOL:
                    env.step([0, 0])
                    return

            lane_point = self._point_at(progress, arc, trajectory)
            lookahead = self._point_at(
                min(arc[-1], progress + 0.16),
                arc,
                trajectory,
            )

            delta = lookahead - position
            distance = max(0.035, np.linalg.norm(delta))

            error = self._wrap(
                math.atan2(-delta[1], delta[0]) - angle
            )

            curvature = 2.0 * math.sin(error) / distance
            lateral = np.linalg.norm(position - lane_point)

            desired_speed = min(
                self.MAX_SPEED,
                2.7 / max(abs(curvature), 0.001),
                0.8 / (1.0 + 0.051 * abs(curvature)),
                max(self.MIN_SPEED, 4.0 * remaining),
            )

            desired_speed *= max(0.35, 1.0 - 4.0 * lateral)

            turning = abs(error) > self.TURN_ERROR
            if turning:
                desired_speed = 0.0

            direction = (
                self._point_at(
                    min(arc[-1], progress + 0.08),
                    arc,
                    trajectory,
                )
                - self._point_at(
                    max(0.0, progress - 0.03),
                    arc,
                    trajectory,
                )
            )
            direction /= max(np.linalg.norm(direction), 1e-9)

            obstacles, memory = self._read_obstacles(
                env, position, direction, memory
            )

            linear = self._choose_speed(
                desired_speed,
                position,
                lane_point,
                progress,
                arc,
                trajectory,
                obstacles,
            )

            angular = linear * curvature

            far_from_obstacles = all(
                np.linalg.norm(other - position) > 0.28
                for other, _, _ in obstacles
            )

            if turning and far_from_obstacles:
                angular = float(np.clip(
                    3.0 * error,
                    -self.MAX_ANGLE,
                    self.MAX_ANGLE,
                ))

            _, _, done, _ = env.step([linear, angular])

            if done:
                return