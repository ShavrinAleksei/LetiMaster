from gym_duckietown.tasks.task_solution import TaskSolution
from gym_duckietown.objects import TrafficLightObj


class TrafficlightTaskSolution(TaskSolution):
    TILE_SIZE = 0.585
    START_X = 0.2925
    TILES_AHEAD = 20
    APPROACH_DIST = 1.2
    GREEN_PATTERN = 1
    DRIVE_SPEED = 0.5

    def __init__(self, generated_task):
        super().__init__(generated_task)

    def lights_ahead(self, sim, x):
        lights = [obj for obj in sim.objects if isinstance(obj, TrafficLightObj)]
        return [l for l in lights if l.pos[0] >= x - 1e-3]

    def closest_light(self, sim, x):
        ahead = self.lights_ahead(sim, x)
        if not ahead:
            return None
        return min(ahead, key=lambda l: l.pos[0] - x)

    def is_green_ahead(self, sim, x):
        light = self.closest_light(sim, x)
        if light is None:
            return True
        if light.pos[0] - x > self.APPROACH_DIST:
            return True
        return light.pattern == self.GREEN_PATTERN

    def solve(self):
        env = self.generated_task["env"]
        sim = env.unwrapped

        angular = 0.0
        obs, _, _, _ = env.step([0.0, angular])
        env.render()

        finish_x = self.START_X + self.TILES_AHEAD * self.TILE_SIZE

        while sim.cur_pos[0] < finish_x:
            if self.is_green_ahead(sim, sim.cur_pos[0]):
                linear = self.DRIVE_SPEED
            else:
                linear = 0.0

            obs, _, _, _ = env.step([linear, angular])
            env.render()
