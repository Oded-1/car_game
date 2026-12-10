"""The game world with no window: track + car + lap timing.

main.py uses it so a human can play; the AI will use it to train headlessly.
Rule for this file: no pygame.display / font / key / event, no drawing,
no .convert(), and never import main.
"""
from pathlib import Path

import pygame

from car import Car, Controls
from centerline import CenterLine
from track import Track

ROOT = Path(__file__).resolve().parent   # images load no matter where Python starts
FIXED_DT = 1 / 60
MAP_SCALE = 0.9
CAR_SCALE = 0.15


class Sim:
    def __init__(self):
        # The images are loaded plain (no window needed). main.py converts its
        # own copies for fast drawing.
        self.track_img = pygame.transform.scale_by(
            pygame.image.load(ROOT / "public" / "track1.png"), MAP_SCALE)
        self.car_img = pygame.transform.scale_by(
            pygame.image.load(ROOT / "public" / "car_red.png"), CAR_SCALE)

        self.track = Track(self.track_img, MAP_SCALE)
        self.car = Car(self.track, *self.car_img.get_size())
        self.centerline = CenterLine(ROOT,"centerline.json")
        self.reset()

    def reset(self):
        """Car back on the grid, clock to zero."""
        self.car.reset()
        self.progress, self.progress_index = self.centerline.progress(self.car.center())
        self.time = 0.0
        self.finished = False
        # Net crossings of the finish line. The car starts just past it, so 1
        # means a full lap; reversing back over it counts -1 (no cheating).
        self.crossings = 0

    def step(self, controls, dt=FIXED_DT):
        """Advance the world by dt seconds. Returns True on the step the lap is
        completed."""
        if self.finished:
            self.car.update(Controls(), dt)   # roll to a stop, timer frozen
            return False

        prev_center = self.car.center()
        self.car.update(controls, dt)
        self.progress, self.progress_index = self.centerline.progress(self.car.center(), self.progress_index)
        self.time += dt
        self.crossings += self.track.finish_crossing(prev_center, self.car.center())
        if self.crossings >= 1:
            self.finished = True
            return True
        return False
