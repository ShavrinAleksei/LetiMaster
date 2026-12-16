from gym_duckietown.tasks.task_solution import TaskSolution


class NoMoveTaskSolution(TaskSolution):
    def __init__(self, generated_task):
        super().__init__(generated_task)
    
    def solve(self):
        env = self.generated_task['env']
        target_coordinates = self.generated_task['target_coordinates'][-1]
        linear_velocity = 0
        angular_velocity = 0
        obs, _, _, _ = env.step([linear_velocity, angular_velocity])
        env.render()