import gymnasium
import numpy as np

from car import Controls
from car_observations import CarObservations
from sim import Sim
import sim

class CarEnv(gymnasium.Env):
    PROGRESS_SCALE = 10	#10 px of progress = +1 reward
    TIME_PENALTY = 0.05	#cost of every step ("hurry up")
    IMPACT_SCALE = 100	#100 px/s wall hit = −1
    LAP_BONUS = 50	#50 points for finishing the lap

    STUCK_TIME = 3
    WRONG_WAY = 200

    ACTION_REPEAT = 4
    MAX_TIME = 45
    ACTIONS = [
        Controls(),                    # 0: coast
        Controls(gas=True),            # 1: gas
        Controls(gas=True, left=True), # 2: gas + left
        Controls(gas=True, right=True), # 3: gas + right
        Controls(brake=True),          # 4: brake
        Controls(brake=True, left=True), # 5: brake + left
        Controls(brake=True, right=True), # 6: brake + right
        Controls(left=True),           # 7: left
        Controls(right=True),          # 8: right
        Controls(handbrake=True, gas=True, left=True),        # 9: handbrake + gas + left
        Controls(handbrake=True, gas=True, right=True),     # 10: handbrake + gas + right
    ]

    def __init__(self, sim=None):
        self.sim = sim if sim is not None else Sim()   # each env gets its own world
        self.observation = CarObservations(self.sim)
        self.action_space = gymnasium.spaces.Discrete(len(self.ACTIONS))
        self.observation_space = gymnasium.spaces.Box(low=-1, high=1, shape=(8,), dtype=np.float32)


    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.sim.reset()
        self.sim.car.last_impact = 0

        # Starting values for this episode; step() reads and updates them.
        self.last_progress = self.sim.progress   # raw (wraps at the finish), only for the delta
        self.total_progress = 0.0                # sum of seam-fixed deltas: never wraps
        self.best_progress = 0.0                 # furthest total_progress this episode
        self.last_improve_time = self.sim.time   # when best_progress last went up

        obs = self.observation.observe()
        return obs, {}

    def step(self, action):
        controls = self.ACTIONS[action]
        impact = 0
        lap_done = False
    
        for i in range(self.ACTION_REPEAT):
            self.sim.car.last_impact = 0
            lap_done = self.sim.step(controls)
            impact = max(impact, self.sim.car.last_impact)
            if lap_done:   
                break

        # Update the progress values for this episode.
        delta = self.sim.progress - self.last_progress

        if delta < -self.sim.centerline.length/2:   # wrapped around the finish line
            delta += self.sim.centerline.length
        elif delta > self.sim.centerline.length/2:   # wrapped the other way (backwards)
            delta -= self.sim.centerline.length
        self.total_progress += delta
        self.last_progress = self.sim.progress


        if self.total_progress > self.best_progress:
            self.best_progress = self.total_progress
            self.last_improve_time = self.sim.time


        terminated = False
        truncated = False
        if(     self.sim.time > self.MAX_TIME 
                or self.sim.time-self.last_improve_time > self.STUCK_TIME 
                or self.best_progress-self.total_progress > self.WRONG_WAY):
            truncated = True
        elif(lap_done):
            terminated = True

        progress = delta / self.PROGRESS_SCALE
        time_penalty = self.TIME_PENALTY * self.sim.time
        impact_penalty = self.IMPACT_SCALE * impact
        if lap_done:
            progress += self.LAP_BONUS

        reward = progress - time_penalty - impact_penalty

        # -- info: notes for YOU (printing, TensorBoard). The AI never sees it. --
        # Why the attempt ended. Lap is checked first, so a lap finished on the
        # same step as a timeout still counts as a lap.
        # if lap_done:
        #     reason = "lap"
        # elif self.sim.time > self.MAX_TIME:
        #     reason = "timeout"
        # elif self.sim.time - self.last_improve_time > self.STUCK_TIME:
        #     reason = "stuck"
        # elif self.best_progress - self.total_progress > self.WRONG_WAY:
        #     reason = "wrong_way"
        # else:
        #     reason = None                       # still driving
        #
        # info = {
        #     "reason": reason,
        #     "time": self.sim.time,                     # seconds since the start
        #     "progress": self.total_progress,           # px along the track (never wraps)
        #     "best_progress": self.best_progress,
        #     "lap_fraction": self.best_progress / self.sim.centerline.length,  # 0..1, how much of the lap
        #     "impact": impact,                          # hardest wall hit this step (px/s)
        #     "reward_progress": progress,               # the reward split into its parts,
        #     "reward_time": -time_penalty,              # so you can see which one dominates
        #     "reward_impact": -impact_penalty,
        #     "is_success": lap_done,                    # Stable-Baselines3 reads this key: success rate
        # }
        # ...then return info as the 5th value:
        # return self.observation.observe(), float(reward), terminated, truncated, info
        return self.observation.observe(), reward, terminated,  truncated




if __name__ == "__main__":   # only runs when you start this file directly, not on import
    env = CarEnv()
    obs, info = env.reset()
    print(obs, obs.shape, obs.dtype, info)
    print(env.last_progress, env.total_progress, env.best_progress, env.last_improve_time)