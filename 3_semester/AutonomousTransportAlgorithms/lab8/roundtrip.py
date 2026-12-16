import math
from collections import deque

import numpy as np

from gym_duckietown.tasks.task_solution import TaskSolution


class RoundtripTaskSolution(TaskSolution):
    CELL = 0.585
    POS_EPS = 0.05
    CRUISE = 0.35
    TURN_LIMIT = 1.0
    HEADING_GATE = 0.5
    KP = 4.0
    MAX_STEPS = 2000

    def __init__(self, generated_task):
        super().__init__(generated_task)

    def load_topology(self, sim):
        self.cols = int(sim.grid_width)
        self.rows = int(sim.grid_height)

        layout = sim.map_data["tiles"]
        self.passable = {}

        for row in range(self.rows):
            for col in range(self.cols):
                kind = layout[row][col].split("/")[0]
                self.passable[(col, row)] = kind != "floor"

    def cell_of(self, point):
        col = int(np.floor(point[0] / self.CELL))
        row = int(np.floor(point[1] / self.CELL))
        return col, row

    def center_of(self, cell):
        col, row = cell
        return np.array([
            (col + 0.5) * self.CELL,
            (row + 0.5) * self.CELL
        ])

    def shortest_path(self, origin, goal):
        if origin == goal:
            return [origin]

        shifts = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        queue = deque([origin])
        came_from = {origin: None}

        while queue:
            current = queue.popleft()

            for dc, dr in shifts:
                nxt = (current[0] + dc, current[1] + dr)

                if nxt in came_from:
                    continue
                if not self.passable.get(nxt, False):
                    continue

                came_from[nxt] = current

                if nxt == goal:
                    chain = [nxt]
                    while chain[-1] != origin:
                        chain.append(came_from[chain[-1]])
                    chain.reverse()
                    return chain

                queue.append(nxt)

        return []

    def heading_correction(self, error, accum):
        accum["sum"] += error
        delta = error - accum["last"]
        accum["last"] = error
        return self.KP * error + delta

    def drive_to(self, env, goal):
        accum = {"sum": 0.0, "last": 0.0}

        for _ in range(self.MAX_STEPS):
            x = env.cur_pos[0]
            z = env.cur_pos[2]

            dx = goal[0] - x
            dz = goal[1] - z

            if math.hypot(dx, dz) < self.POS_EPS:
                return True

            want = math.atan2(-dz, dx)
            error = (
                want - env.cur_angle + math.pi
            ) % (2 * math.pi) - math.pi

            turn = self.heading_correction(error, accum)
            turn = float(np.clip(turn, -self.TURN_LIMIT, self.TURN_LIMIT))

            forward = self.CRUISE if abs(error) < self.HEADING_GATE else 0.0

            _, _, finished, _ = env.step([forward, turn])

            if finished:
                return False

        return False

    def get_target_xy(self):
        coords = self.generated_task["target_coordinates"]

        if not isinstance(coords[0], (list, tuple, np.ndarray)):
            return np.array([float(coords[0]), float(coords[2])])

        point = coords[-1]
        return np.array([float(point[0]), float(point[2])])

    def solve(self):
        env = self.generated_task["env"]
        sim = env.unwrapped

        start_xy = np.array([
            float(sim.cur_pos[0]),
            float(sim.cur_pos[2])
        ])

        target_xy = self.get_target_xy()

        self.load_topology(sim)

        start_cell = self.cell_of(start_xy)
        target_cell = self.cell_of(target_xy)

        path_to_target = self.shortest_path(start_cell, target_cell)
        path_home = self.shortest_path(target_cell, start_cell)

        if not path_to_target or not path_home:
            return

        checkpoints = []

        for cell in path_to_target[1:]:
            checkpoints.append(self.center_of(cell))

        checkpoints.append(target_xy)

        for cell in path_home[1:]:
            checkpoints.append(self.center_of(cell))

        checkpoints.append(start_xy)

        for point in checkpoints:
            if not self.drive_to(env, point):
                return