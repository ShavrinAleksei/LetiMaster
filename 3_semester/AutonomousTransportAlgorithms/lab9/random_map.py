import math
from collections import deque

import numpy as np

from gym_duckietown.tasks.task_solution import TaskSolution


class RandomMapTaskSolution(TaskSolution):
    CELL = 0.585
    POS_EPS = 0.02
    CRUISE = 0.35
    TURN_LIMIT = 1.0
    HEADING_GATE = 0.5
    KP = 4.0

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
        return (col, row)

    def center_of(self, cell):
        col, row = cell
        return np.array([(col + 0.5) * self.CELL, (row + 0.5) * self.CELL])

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
                if nxt in came_from or not self.passable.get(nxt, False):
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

    def heading_correction(self, error, accum, gain=KP):
        accum["sum"] += error
        delta = error - accum["last"]
        accum["last"] = error
        return gain * error + delta

    def drive_to(self, env, goal):
        accum = {"sum": 0.0, "last": 0.0}

        while True:
            x, z = env.cur_pos[0], env.cur_pos[2]
            dx = goal[0] - x
            dz = goal[1] - z
            if math.hypot(dx, dz) < self.POS_EPS:
                return True

            want = math.atan2(-dz, dx)
            error = (want - env.cur_angle + math.pi) % (2 * math.pi) - math.pi

            turn = float(np.clip(self.heading_correction(error, accum), -self.TURN_LIMIT, self.TURN_LIMIT))
            forward = self.CRUISE if abs(error) < self.HEADING_GATE else 0.0

            _, _, finished, _ = env.step([forward, turn])
            env.render()
            if finished:
                return False

    def solve(self):
        env = self.generated_task["env"]
        sim = env.unwrapped

        origin_xy = np.array([sim.cur_pos[0], sim.cur_pos[2]])
        target = self.generated_task["target_coordinates"][-1]
        target_xy = np.array([target[0], target[2]])

        self.load_topology(sim)
        from_cell = self.cell_of(origin_xy)
        to_cell = self.cell_of(target_xy)

        route = self.shortest_path(from_cell, to_cell)
        if not route:
            return

        checkpoints = [self.center_of(c) for c in route[1:]]
        for point in checkpoints:
            if not self.drive_to(env, point):
                return
