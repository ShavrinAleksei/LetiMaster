import cv2
import numpy as np
from gym_duckietown.tasks.task_solution import TaskSolution


class Ride3MDuckiebotTaskSolution(TaskSolution):
    RED_LO = np.array([150, 0, 0])
    RED_HI = np.array([255, 80, 80])
    RED_LIMIT = 7000

    SPEED = 1.0
    TARGET_STEPS = 75

    def __init__(self, generated_task):
        super().__init__(generated_task)
        self.moved_steps = 0

    def red_pixels(self, obs):
        mask = cv2.inRange(np.ascontiguousarray(obs), self.RED_LO, self.RED_HI)
        return cv2.countNonZero(mask)

    def solve(self):
        env = self.generated_task["env"]

        obs, _, _, _ = env.step([0.0, 0.0])
        env.render()

        while self.moved_steps < self.TARGET_STEPS:
            blocked = self.red_pixels(obs) > self.RED_LIMIT
            if blocked:
                linear = 0.0
            else:
                linear = self.SPEED
                self.moved_steps += 1

            obs, _, _, _ = env.step([linear, 0.0])
            env.render()