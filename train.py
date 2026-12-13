"""Train the AI with PPO.

    python train.py                  start training (Ctrl+C stops it and saves)
    tensorboard --logdir runs        graphs at http://localhost:6006 (optional)

Every PRINT_EVERY steps it prints one line, e.g.
    200k steps   4.1 min | avg ████████░░░░░░░░░░░░  41% | best  78% | laps   0 | best lap  -
avg  = how far round the lap the last 100 attempts got, on average (the bar)
best = the furthest any attempt got
laps = attempts that finished the lap; best lap = fastest one (yours is in best_time.txt)
"""
import json
import time
from collections import deque
from pathlib import Path

from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback
from stable_baselines3.common.env_util import make_vec_env
from stable_baselines3.common.vec_env import SubprocVecEnv

from car_env import CarEnv

TOTAL_STEPS = 1_500_000
N_ENVS = 4            # games running in parallel, one per CPU core (Air has no fan: keep it 4)
PRINT_EVERY = 40_000
REPLAY_FOLDER = "replays/"   # fastest lap's actions; play it with watch.py


class ProgressPrinter(BaseCallback):
    """Prints one easy-to-read line every PRINT_EVERY steps."""

    def __init__(self):
        super().__init__()
        self.recent = deque(maxlen=100)   # lap fraction (0..1) of the last 100 attempts
        self.best = 0.0
        self.laps = 0
        self.best_lap = None
        self.next_print = PRINT_EVERY
        self.start = time.time()
        self.actions = {}                 # game number -> actions of its current attempt

        self.run_folder = Path(REPLAY_FOLDER) / time.strftime("%Y-%m-%d_%H-%M")   # e.g. replays/2026-12-13_18-05
        self.run_folder.mkdir(parents=True, exist_ok=True)
        #self.best_actions = None


    def _on_step(self):
        # SB3 calls this after every step of all N_ENVS games; an attempt that
        # just ended has done=True and its last info.
        for i, (info, done) in enumerate(zip(self.locals["infos"], self.locals["dones"])):
            # remember every action, so the best lap can be replayed exactly
            self.actions.setdefault(i, []).append(int(self.locals["actions"][i]))
            if done:
                self.recent.append(info["lap_fraction"])
                self.best = max(self.best, info["lap_fraction"])
                if info["reason"] == "lap":
                    self.laps += 1
                    if self.best_lap is None or info["time"] < self.best_lap:
                        self.best_lap = info["time"]
                        self.save_replay(self.actions[i], info["time"])
                self.actions[i] = []      # this game starts a new attempt

        if self.num_timesteps >= self.next_print and self.recent:
            self.next_print += PRINT_EVERY
            avg = sum(self.recent) / len(self.recent)
            bar = "█" * round(avg * 20) + "░" * (20 - round(avg * 20))
            lap = f"{self.best_lap:.2f}s" if self.best_lap else "-"
            minutes = (time.time() - self.start) / 60
            print(f"{self.num_timesteps // 1000:5d}k steps {minutes:5.1f} min | avg {bar} {avg:4.0%}"
                  f" | best {self.best:4.0%} | laps {self.laps:4d} | best lap {lap}")
        return True   # False would stop training

    def save_replay(self, actions, lap_time):
        """The sim is deterministic: same start + same actions = the same lap."""
        path = self.run_folder / f"{self.num_timesteps // 1000:05d}k_{lap_time:.2f}s.json"
        with open(path, "w") as f:
            json.dump({"lap_time": lap_time, "action_repeat": CarEnv.ACTION_REPEAT,
                       "actions": actions}, f)


if __name__ == "__main__":   # required: each parallel game re-imports this file
    Path(REPLAY_FOLDER).parent.mkdir(exist_ok=True)
    env = make_vec_env(CarEnv, n_envs=N_ENVS, vec_env_cls=SubprocVecEnv)
    model = PPO("MlpPolicy", env, tensorboard_log="runs", device="cpu",
                gamma=0.995, ent_coef=0.01)
    checkpoints = CheckpointCallback(save_freq=100_000 // N_ENVS, save_path="models", name_prefix="car")

    try:
        model.learn(TOTAL_STEPS, callback=[ProgressPrinter(), checkpoints])
    except KeyboardInterrupt:
        print("\nStopped early.")
    model.save("models/latest")
    print("Saved models/latest.zip")
    env.close()
