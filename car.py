"""Car physics. No drawing and no keyboard: the car is told what to do through a
Controls object, so a human (main.py) and an AI can drive it the same way."""
import math
from dataclasses import dataclass

import pygame


@dataclass
class Controls:
    left: bool = False
    right: bool = False
    gas: bool = False
    brake: bool = False      # brakes while moving forward, reverses when stopped
    handbrake: bool = False


class Car:
    START_POS = (50, 300)    # top-left corner of the car, screen pixels
    START_ANGLE = 180        # degrees; 180 = facing up the start straight, 0 = facing down

    MAX_SPEED = 225          # px/s
    TURN_SPEED = 210         # degrees/s
    ACCELERATION = 300       # px/s^2
    BRAKE_POWER = 500
    FRICTION = 60            # coasting drag

    # grip = how fast the real velocity swings round to where the car points.
    # High = glued to the road, low = slides. It drops as speed rises.
    MAX_GRIP = 24.0
    MIN_GRIP = 11.0

    HANDBRAKE_GRIP = 3.0
    HANDBRAKE_DRAG = 150
    HANDBRAKE_TURN_BOOST = 1.25

    # on grass (all scaled by how many of the 4 wheels are on it)
    GRASS_SPEED_MULT = 0.4   # top speed x0.4
    GRASS_ACCEL_MULT = 0.5
    GRASS_DRAG = 420         # px/s^2 pulling speed down to the grass top speed
    GRASS_ROLLING = 90
    GRASS_GRIP_MULT = 0.3

    # tire walls: little bounce, and sliding along them scrubs speed
    WALL_RESTITUTION = 0.25
    WALL_SCRAPE = 0.85

    def __init__(self, track, width, height):
        self.track = track
        self.width, self.height = width, height
        self.reset()

    def reset(self):
        self.x, self.y = self.START_POS
        self.angle = self.START_ANGLE
        # forward_speed is what the engine/brakes push for, along the way the car
        # points. velocity is how the car really moves on screen; it only catches
        # up with forward_speed at the grip rate, which is what makes it slide.
        self.forward_speed = 0.0
        self.velocity = pygame.Vector2(0, 0)
        self.handbrake = False
        self.grass = 0.0         # 0 = all wheels on asphalt, 1 = all on grass
        self.last_impact = 0.0   # how hard the last wall hit was (for the AI reward later)

    # -- one physics tick ---------------------------------------------------
    def update(self, controls, dt):
        self.handbrake = controls.handbrake
        if controls.left and not controls.right:
            self._steer(+1, dt)
        elif controls.right and not controls.left:
            self._steer(-1, dt)

        if controls.gas:
            self._accelerate(dt)
        if controls.brake:
            self._brake(dt)
        if not controls.gas and not controls.brake:
            self._coast(dt)

        self._move(dt)

    def _steer(self, direction, dt):
        speed_ratio = min(abs(self.forward_speed) / self.MAX_SPEED, 1)
        # crisp at low speed, falls off sharply near top speed
        steer = 1 - (speed_ratio ** 2.2) * 0.35
        if self.handbrake:
            steer *= self.HANDBRAKE_TURN_BOOST
        self.angle += direction * self.TURN_SPEED * steer * dt

    def _accelerate(self, dt):
        speed_ratio = max(0, self.forward_speed) / self.MAX_SPEED
        torque = max(0, 1 - speed_ratio ** 3)   # strong push low down, tapers near top speed
        accel = self.ACCELERATION * (1 - self.grass * (1 - self.GRASS_ACCEL_MULT))
        self.forward_speed = min(self.forward_speed + accel * torque * dt, self.MAX_SPEED)

    def _brake(self, dt):
        if self.forward_speed > 0:
            self.forward_speed = max(self.forward_speed - self.BRAKE_POWER * dt, 0)
        else:
            reverse_max = self.MAX_SPEED / 2
            torque = 1 - (max(0, -self.forward_speed) / reverse_max) ** 3
            self.forward_speed = max(self.forward_speed - self.ACCELERATION * 0.6 * torque * dt,
                                     -reverse_max)

    def _coast(self, dt):
        # rolling resistance + drag that grows with speed; much stronger on grass
        drag = (self.FRICTION + abs(self.forward_speed) * 0.15) * (1 + self.grass * 1.5)
        self._slow_towards_zero(drag * dt)

    def _slow_towards_zero(self, amount):
        if self.forward_speed > 0:
            self.forward_speed = max(self.forward_speed - amount, 0)
        elif self.forward_speed < 0:
            self.forward_speed = min(self.forward_speed + amount, 0)

    def _move(self, dt):
        self._apply_grass(dt)
        if self.handbrake:
            self._slow_towards_zero(self.HANDBRAKE_DRAG * dt)

        target_velocity = self.forward_vector() * self.forward_speed
        if self.handbrake:
            grip = self.HANDBRAKE_GRIP
        else:
            speed_ratio = min(self.velocity.length() / self.MAX_SPEED, 1)
            grip = self.MAX_GRIP - (self.MAX_GRIP - self.MIN_GRIP) * speed_ratio
        grip *= 1 - self.grass * (1 - self.GRASS_GRIP_MULT)
        self.velocity = self.velocity.lerp(target_velocity, min(grip * dt, 1))

        # move in small sub-steps so a fast car can't jump through a tire wall
        steps = max(1, math.ceil(self.velocity.length() * dt / 4))
        for _ in range(steps):
            self.x += self.velocity.x * dt / steps
            self.y += self.velocity.y * dt / steps
            self._resolve_walls()

    def _apply_grass(self, dt):
        self.grass = self.track.grass_ratio(self.wheel_positions())
        if self.grass <= 0:
            return
        cap = self.MAX_SPEED * (1 - self.grass * (1 - self.GRASS_SPEED_MULT))
        if self.forward_speed > cap:
            self.forward_speed = max(self.forward_speed - self.GRASS_DRAG * self.grass * dt, cap)
        elif self.forward_speed < -cap / 2:
            self.forward_speed = min(self.forward_speed + self.GRASS_DRAG * self.grass * dt, -cap / 2)
        self._slow_towards_zero(self.GRASS_ROLLING * self.grass * dt)

    def _resolve_walls(self):
        for _ in range(3):  # a few passes settle corners where two walls meet
            moved = False
            for circle_center, radius in self.collision_circles():
                push, normal = self.track.push_out_circle(circle_center, radius)
                if push is None:
                    continue
                moved = True
                self.x += push.x
                self.y += push.y
                if normal is None:
                    continue
                into_wall = self.velocity.dot(normal)
                if into_wall < 0:
                    self.last_impact = -into_wall
                    along_wall = self.velocity - normal * into_wall
                    self.velocity = (along_wall * self.WALL_SCRAPE
                                     - normal * into_wall * self.WALL_RESTITUTION)
                    # the engine has to drop too, or grip would drive it straight back in
                    self.forward_speed = self.velocity.dot(self.forward_vector())
            if not moved:
                break

    # -- geometry (screen pixels) ------------------------------------------
    def center(self):
        return pygame.Vector2(self.x + self.width / 2, self.y + self.height / 2)

    def forward_vector(self):
        """Unit vector pointing where the car's nose points."""
        radians = math.radians(self.angle)
        return pygame.Vector2(math.sin(radians), math.cos(radians))

    def wheel_positions(self):
        """[front-left, front-right, rear-left, rear-right] (roughly)."""
        c, fwd = self.center(), self.forward_vector()
        side = pygame.Vector2(-fwd.y, fwd.x)
        half_len, half_w = self.height * 0.33, self.width * 0.38
        return [c + fwd * l + side * s for l in (half_len, -half_len) for s in (half_w, -half_w)]

    def collision_circles(self):
        """Three circles down the car's length approximate its body."""
        c, fwd = self.center(), self.forward_vector()
        r = self.width * 0.5
        offset = self.height / 2 - r
        return [(c + fwd * offset, r), (c, r), (c - fwd * offset, r)]

    def slip_angle(self):
        """Degrees between where the car points and where it is actually going."""
        if self.velocity.length() < 10:
            return 0.0
        angle = abs(self.velocity.angle_to(self.forward_vector()))
        return min(angle, 360 - angle)
