import math

import numpy as np

from gym_duckietown.tasks.task_solution import TaskSolution


class StraightCornerTaskSolution(TaskSolution):
    MAX_STEPS = 1500
    TARGET_TOL = 0.025

    STEER_GAIN = 4.0
    STEER_LIMIT = 2.0
    TURN_GATE = 0.4

    CRUISE_SPEED = 0.65
    BRAKE_GAIN = 4.0

    def __init__(self, generated_task):
        super().__init__(generated_task)

    def _wrap_angle(self, angle):
        return (angle + math.pi) % (2.0 * math.pi) - math.pi

    def _target_error(self, env, target):
        dx = target[0] - env.cur_pos[0]
        dz = target[2] - env.cur_pos[2]

        distance = math.hypot(dx, dz)
        desired_angle = math.atan2(-dz, dx)
        angle_error = self._wrap_angle(
            desired_angle - env.cur_angle
        )

        return distance, angle_error

    def _steering(self, angle_error):
        return float(np.clip(
            self.STEER_GAIN * angle_error,
            -self.STEER_LIMIT,
            self.STEER_LIMIT
        ))

    def _throttle(self, distance, angle_error):
        if abs(angle_error) > self.TURN_GATE:
            return 0.0

        speed = min(
            self.CRUISE_SPEED,
            self.BRAKE_GAIN * distance
        )

        return speed * math.cos(angle_error)

    def _reached(self, distance):
        return distance < self.TARGET_TOL

    def solve(self):
        env = self.generated_task["env"]
        target = self.generated_task["target_coordinates"][-1]

        for _ in range(getattr(env, "max_steps", self.MAX_STEPS)):
            distance, angle_error = self._target_error(env, target)

            if self._reached(distance):
                env.step([0, 0])
                env.render()
                return

            linear_velocity = self._throttle(
                distance, angle_error
            )
            angular_velocity = self._steering(angle_error)

            _, _, done, _ = env.step([
                linear_velocity,
                angular_velocity
            ])

            env.render()

            if done:
                return