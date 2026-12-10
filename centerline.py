


import json
import math

import pygame


from track import closest_point


class CenterLine:
    def __init__(self, ROOT, path):
        self.path = path
        with open(ROOT / self.path, "r", encoding="utf-8") as f:
            raw_data = json.load(f)

        self.points = [pygame.Vector2(point) for point in raw_data]
        self.cumulative = [] 
        for i in range(0, len(self.points)):
            if i == 0:
                self.cumulative.append(0)
            else:
                self.cumulative.append(self.cumulative[i - 1] + math.dist(self.points[i - 1], self.points[i]))

        self.length = self.cumulative[-1] + math.dist(self.points[-1], self.points[0])
        
    def progress(self, pos, hint=None):
        n = len(self.points)

        # 1. Start with "nothing found yet"
        best_dist = float("inf")
        best_i = None
        best_closest = None

        # 2. Pick which segments to check: all of them with no hint (start of a
        #    race), else only the 21 around last step's segment. The car can't
        #    move far in one step, and a local search can't jump through a
        #    wall to a parallel part of the track.
        if hint is None:
            candidates = range(n)
        else:
            candidates = [(hint + offset) % n for offset in range(-10, 11)]

        for i in candidates:

            a = self.points[i]
            b = self.points[(i + 1) % n]

            closest = closest_point(pos, a, b)

            
            dist = (pos - closest).length()

            
            if dist < best_dist:
                best_dist = dist
                best_i = i
                best_closest = closest

        
        along =  (best_closest - self.points[best_i]).length()
        return self.cumulative[best_i] + along, best_i
        

        
        
        