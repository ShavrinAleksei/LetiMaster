import cv2
import numpy as np
from gym_duckietown.tasks.task_solution import TaskSolution


class DontCrushPedestrianTaskSolution(TaskSolution):
    YELLOW_LO = np.array([150, 150, 0])
    YELLOW_HI = np.array([255, 250, 180])
    YELLOW_LIMIT = 10.0

    ROI_TOP = 0.35
    ROI_BOTTOM = 0.55
    ROI_LEFT = 0.25
    ROI_RIGHT = 0.75

    DRIVE_SPEED = 1.0
    STOP_SPEED = 0.0

    def __init__(self, generated_task):
        super().__init__(generated_task)

    def yellow_share(self, obs):
        img = np.ascontiguousarray(obs)
        h, w = img.shape[:2]

        y1 = int(h * self.ROI_TOP)
        y2 = int(h * self.ROI_BOTTOM)
        x1 = int(w * self.ROI_LEFT)
        x2 = int(w * self.ROI_RIGHT)

        roi = img[y1:y2, x1:x2]
        mask = cv2.inRange(roi, self.YELLOW_LO, self.YELLOW_HI)

        total = roi.shape[0] * roi.shape[1]
        return 100.0 * cv2.countNonZero(mask) / total

    def solve(self):
        env = self.generated_task["env"]
        sim = env.unwrapped
        target_x = self.generated_task["target_coordinates"][-1][0]

        angular = 0.0
        obs, _, _, _ = env.step([0.0, angular])
        env.render()

        while sim.cur_pos[0] <= target_x:
            if self.yellow_share(obs) > self.YELLOW_LIMIT:
                linear = self.STOP_SPEED
            else:
                linear = self.DRIVE_SPEED

            obs, _, _, _ = env.step([linear, angular])
            env.render()
