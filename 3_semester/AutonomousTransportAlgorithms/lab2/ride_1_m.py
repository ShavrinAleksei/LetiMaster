from gym_duckietown.tasks.task_solution import TaskSolution


class Ride1MTaskSolution(TaskSolution):
    def __init__(self, generated_task):
        super().__init__(generated_task)
    
    def solve(self):
        env = self.generated_task['env']
        target_coordinates = self.generated_task['target_coordinates'][-1]

        linear_velocity = 0.3
        angular_velocity = 0
        tolerance = 0.01

        while env.cur_pos[0] < target_coordinates[0] - tolerance:
            obs, _, done, _ = env.step([linear_velocity, angular_velocity])
            env.render()
            if done:
                break