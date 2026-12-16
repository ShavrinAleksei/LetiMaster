import math

import numpy as np

from gym_duckietown.tasks.task_solution import TaskSolution


class RightCornerTaskSolution(TaskSolution):
    MAX_STEPS = 1500

    WAYPOINT_TOL = 0.02
    ANGLE_STEP = math.pi / 2.0

    TURN_GAIN = 4.0
    TURN_LIMIT = 2.5
    TURN_GATE = 0.15

    CRUISE_SPEED = 0.65
    BRAKE_GAIN = 4.0

    def __init__(self, generated_task):
        super().__init__(generated_task)

    def _wrap_angle(self, angle):
        return (angle + math.pi) % (2.0 * math.pi) - math.pi

    def _snap_direction(self, angle):
        snapped = round(angle / self.ANGLE_STEP) * self.ANGLE_STEP

        return np.array([
            math.cos(snapped),
            0.0,
            -math.sin(snapped)
        ])

    def _build_waypoints(self, env, target):
        start = env.cur_pos.copy()
        direction = self._snap_direction(env.cur_angle)

        forward_distance = np.dot(target - start, direction)

        corner = (
            start
            + max(0.0, forward_distance) * direction
        )

        return [corner, target]

    def _steering(self, angle_error):
        return float(np.clip(
            self.TURN_GAIN * angle_error,
            -self.TURN_LIMIT,
            self.TURN_LIMIT
        ))

    def _throttle(self, distance, angle_error):
        if abs(angle_error) > self.TURN_GATE:
            return 0.0

        return min(
            self.CRUISE_SPEED,
            self.BRAKE_GAIN * distance
        )

    def _drive_to(self, env, waypoint, budget):
        for used in range(1, budget + 1):
            position = env.cur_pos

            dx = waypoint[0] - position[0]
            dz = waypoint[2] - position[2]
            distance = math.hypot(dx, dz)

            if distance < self.WAYPOINT_TOL:
                return True, used, False

            desired_angle = math.atan2(-dz, dx)
            angle_error = self._wrap_angle(
                desired_angle - env.cur_angle
            )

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
                return False, used, True

        return False, budget, False

    def solve(self):
        env = self.generated_task["env"]

        target = np.asarray(
            self.generated_task["target_coordinates"][-1]
        )

        waypoints = self._build_waypoints(env, target)
        max_steps = getattr(env, "max_steps", self.MAX_STEPS)
        steps = 0

        for waypoint in waypoints:
            remaining = max_steps - steps

            if remaining <= 0:
                return

            reached, spent, finished = self._drive_to(
                env,
                waypoint,
                remaining
            )

            steps += spent

            if finished:
                return

            if not reached:
                return

        env.step([0, 0])
        env.render()