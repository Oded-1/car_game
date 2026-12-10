"""Track geometry: where the grass is, the tire walls, the finish line.
No drawing here (main.py draws the tires)."""
import math

import pygame

# Everything below is in the native track1.png pixels (900x900) and gets scaled
# with the image. Each wall runs down the middle of the kerb island or grass
# channel it sits in, so keep new ones off the asphalt.
WALLS = [
    ((254, 0), (254, 400)),          # top: down the island between the two humps
    ((131.5, 154), (131.5, 470)),    # left: island beside the start straight...
    ((131.5, 470), (202, 544)),      # ...and a link into the infield block
    ((380, 187.5), (380, 522)),      # grass channel left of the S bend
    ((380, 522), (363, 544)),
    ((380, 187.5), (720, 187.5)),    # grass strip under the long top straight
    ((507, 347.5), (900, 347.5)),    # S bend's centre island, out to the right edge
    ((380, 470), (743, 470)),        # grass strip under the S bend...
    ((743, 470), (743, 735)),        # ...then down the right-hand channel
    ((559.5, 600), (559.5, 900)),    # bottom hairpin island
    ((0, 709), (191, 900)),          # bottom-left corner
]

# Solid tire blocks (filled polygons): the infield triangle.
BLOCKS = [
    [(202, 544), (363, 544), (363, 705)],
]

# Start/finish line across the start straight. Point order sets the race
# direction: crossing it going up the straight counts +1, going down counts -1.
FINISH = ((131.5, 407), (0, 407))

TIRE_RADIUS = 7   # screen pixels


class Track:
    def __init__(self, track_img, scale):
        self.width, self.height = track_img.get_size()
        # opaque pixels are asphalt + kerbs; transparent pixels are grass
        self.road_mask = pygame.mask.from_surface(track_img, 127)
        self.tire_radius = TIRE_RADIUS

        def scaled(points):
            return [pygame.Vector2(p) * scale for p in points]

        self.walls = [tuple(scaled(wall)) for wall in WALLS]
        self.blocks = [scaled(poly) for poly in BLOCKS]
        self.finish_line = tuple(scaled(FINISH))

        # a block collides through its outline (the inside can't be reached)
        block_edges = [(poly[i], poly[(i + 1) % len(poly)])
                       for poly in self.blocks for i in range(len(poly))]
        # invisible walls just outside the window edges
        w, h, r = self.width, self.height, -TIRE_RADIUS
        corners = [pygame.Vector2(r, r), pygame.Vector2(w - r, r),
                   pygame.Vector2(w - r, h - r), pygame.Vector2(r, h - r)]
        window_edges = [(corners[i], corners[(i + 1) % 4]) for i in range(4)]
        # every line segment the car can hit
        self.segments = self.walls + block_edges + window_edges

    def grass_ratio(self, points):
        """Fraction (0..1) of the points (the 4 wheels) that are on grass."""
        on_grass = 0
        for p in points:
            x, y = int(p[0]), int(p[1])
            inside = 0 <= x < self.width and 0 <= y < self.height
            if not (inside and self.road_mask.get_at((x, y))):
                on_grass += 1
        return on_grass / len(points)

    def finish_crossing(self, prev, cur):
        """+1 if moving prev -> cur crosses the finish line in the race
        direction, -1 if it crosses it backwards, 0 if it doesn't cross."""
        a, b = self.finish_line
        ab = b - a

        def side(p):   # >0 on one side of the line, <0 on the other
            return ab.x * (p[1] - a.y) - ab.y * (p[0] - a.x)

        s_prev, s_cur = side(prev), side(cur)
        if (s_prev < 0) == (s_cur < 0):
            return 0   # same side before and after
        # where did it cross the infinite line? has to be within the segment
        t = s_prev / (s_prev - s_cur)
        hit = pygame.Vector2(prev) + (pygame.Vector2(cur) - pygame.Vector2(prev)) * t
        u = (hit - a).dot(ab) / ab.length_squared()
        if not 0 <= u <= 1:
            return 0
        return 1 if s_cur >= 0 else -1

    def push_out_circle(self, center, radius):
        """Push a circle out of every wall it overlaps. Returns (push, normal),
        or (None, None) if it touches nothing. Walls count as a line with
        thickness = tire radius (a "capsule")."""
        total_push = pygame.Vector2(0, 0)
        for a, b in self.segments:
            p = closest_point(center + total_push, a, b)
            delta = center + total_push - p
            min_dist = radius + self.tire_radius
            dist_sq = delta.length_squared()
            if dist_sq >= min_dist * min_dist:
                continue
            dist = math.sqrt(dist_sq)
            if dist < 1e-6:   # centre exactly on the line: push straight out sideways
                ab = b - a
                normal = pygame.Vector2(-ab.y, ab.x).normalize()
            else:
                normal = delta / dist
            total_push += normal * (min_dist - dist)
        if total_push == (0, 0):
            return None, None
        return total_push, total_push.normalize()

    def ray_distance(self, origin, direction, max_dist=400):
        """How far you can look from origin along direction before hitting a
        tire wall (max_dist if nothing). Kept for the AI's sensors."""
        best = max_dist
        d = pygame.Vector2(direction).normalize()
        for a, b in self.segments:
            e = b - a
            denom = d.x * e.y - d.y * e.x
            if abs(denom) < 1e-9:
                continue   # parallel
            ao = a - origin
            t = (ao.x * e.y - ao.y * e.x) / denom
            u = (ao.x * d.y - ao.y * d.x) / denom
            if 0 <= u <= 1 and 0 <= t < best:
                best = t
        return best


def closest_point(p, a, b):
    """The point on segment a-b nearest to p."""
    ab = b - a
    length_sq = ab.length_squared()
    if length_sq == 0:
        return pygame.Vector2(a)
    t = max(0.0, min(1.0, (p - a).dot(ab) / length_sq))
    return a + ab * t
