import cv2
import numpy as np
from gym_duckietown.tasks.task_solution import TaskSolution


class DontCrushDuckieTaskSolution(TaskSolution):
    DUCKIE_HSV_LO = np.array([20, 100, 100])
    DUCKIE_HSV_HI = np.array([40, 255, 255])

    DUCKIE_AREA_PCT = 5.0
    CRUISE_SPEED = 0.3
    MAX_STEPS = 1000

    def __init__(self, generated_task):
        super().__init__(generated_task)

    def duckie_share(self, frame_rgb):
        hsv = cv2.cvtColor(np.ascontiguousarray(frame_rgb), cv2.COLOR_RGB2HSV)
        mask = cv2.inRange(hsv, self.DUCKIE_HSV_LO, self.DUCKIE_HSV_HI)
        total = frame_rgb.shape[0] * frame_rgb.shape[1]
        return 100.0 * cv2.countNonZero(mask) / total

    def solve(self):
        env = self.generated_task["env"]

        obs, _, _, _ = env.step([0.0, 0.0])
        env.render()

        for _ in range(self.MAX_STEPS):
            if self.duckie_share(obs) > self.DUCKIE_AREA_PCT:
                for _ in range(5):
                    obs, _, _, _ = env.step([0.0, 0.0])
                    env.render()
                return

            obs, _, done, _ = env.step([self.CRUISE_SPEED, 0.0])
            env.render()
            if done:
                break