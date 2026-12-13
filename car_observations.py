import math

import numpy as np


from pygame import Vector2


class CarObservations:

    MAX_DISTANCE = 300
    RAY_ANGLES = [-90, -60, -35, -15, 0, 15, 35, 60, 90]   # more rays near the front
    LOOKAHEAD = [0, 5, 9, 18, 27]   # centerline points ahead (~11 px apart): now, ~50, 100, 200, 300 px
    OBS_SIZE = len(RAY_ANGLES) + 3 + 2 * len(LOOKAHEAD)    # rays + 3 car numbers + sin/cos per lookahead = 22

    
    def __init__(self, sim):
        self.sim = sim

    
    
    def ray(self, angle_offset):
        c = self.sim.car.center()
        fwd = self.sim.car.forward_vector().rotate(angle_offset)

        # walls: exact distance along the ray (fwd is a direction, not an angle)
        wall_dist = self.sim.track.ray_distance(c, fwd, max_dist=self.MAX_DISTANCE)

        # grass: walk along the ray in 5 px steps until we leave the asphalt
        grass_dist = self.MAX_DISTANCE
        for i in range(1, self.MAX_DISTANCE // 5 + 1):
            dist = i * 5
            point = c + fwd * dist          # fwd never changes; only the distance grows
            x, y = int(point.x), int(point.y)

            inside = 0 <= x < self.sim.track.width and 0 <= y < self.sim.track.height
            if not (inside and self.sim.track.road_mask.get_at((x, y))):
                grass_dist = dist
                break

        # whichever comes first, scaled to 0..1
        return min(grass_dist, wall_dist) / self.MAX_DISTANCE

    def getForwardSpeed(self):
        return self.sim.car.forward_speed / self.sim.car.MAX_SPEED

    def getSidewaysSpeed(self):
            fwd = self.sim.car.forward_vector()
            side = Vector2(-fwd.y, fwd.x)
            return self.sim.car.velocity.dot(side) / self.sim.car.MAX_SPEED

    def getOnGrassVal(self):
            return self.sim.car.grass

    # -- 2.4 track direction ------------------------------------------------
    def track_direction(self):
        """Where the road goes, before the rays can see it: for each LOOKAHEAD,
        sin and cos of the angle from the car's nose to the centerline there."""
        points = self.sim.centerline.points
        n = len(points)
        i = self.sim.progress_index
        fwd = self.sim.car.forward_vector()
        values = []
        for k in self.LOOKAHEAD:
            j = (i + k) % n
            track_dir = points[(j + 1) % n] - points[j]
            angle = fwd.angle_to(track_dir)               # degrees, can be outside -180..180
            angle = (angle + 180) % 360 - 180             # wrap into -180..180
            radians = math.radians(angle)
            values += [math.sin(radians), math.cos(radians)]
        return values

    def observe(self):

        return np.array([
            self.ray(angle) for angle in self.RAY_ANGLES
        ] + [
            self.getForwardSpeed(),
            self.getSidewaysSpeed(),
            self.getOnGrassVal()
        ] + self.track_direction(), dtype=np.float32)
            
            