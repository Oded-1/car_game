import numpy as np


from pygame import Vector2


class CarObservations:

    MAX_DISTANCE = 300
    

    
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

  # -- 2.4 track direction (TODO, skeleton only) ---------------------------
    # Tells the AI where the road goes, before the rays can see it.
    # Returns 8 numbers: sin/cos of the angle between the car's nose and the
    # centerline direction, now and about 50/100/200 px ahead.
    #
    # LOOKAHEAD = [0, 5, 9, 18]     # index steps ahead (points are ~11 px apart)
    #
    # def track_direction(self):
    #     points = self.sim.centerline.points
    #     n = len(points)
    #     i = self.sim.progress_index
    #     fwd = self.sim.car.forward_vector()
    #     values = []
    #     for k in self.LOOKAHEAD:
    #         j = (i + k) % n
    #         track_dir = points[(j + 1) % n] - points[j]
    #         angle = fwd.angle_to(track_dir)            # degrees, can be outside -180..180
    #         # wrap angle into -180..180, convert to radians,
    #         # then values += [math.sin(...), math.cos(...)]
    #     return values

    def observe(self):

        return np.array([
            self.ray(-90),
            self.ray(-45),
            self.ray(0),
            self.ray(45),
            self.ray(90),
            self.getForwardSpeed(),
            self.getSidewaysSpeed(),
            self.getOnGrassVal()
                     
        ], dtype=np.float32)
            