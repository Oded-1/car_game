"""Track logic: what surface the car is on (asphalt vs grass) and the tire
barriers that block shortcuts.

Everything here except `Track.draw_walls` / `build_wall_surface` is pure
geometry, so an RL environment can step the car against the track headlessly
(no window or display needed for the collision math).
"""
import math
import pygame


# Tire barriers, as straight segments in the *native* track1.png pixel
# coordinates (900x900). They are scaled with the track image at load time.
# Each one runs down the measured centre line of the kerb island / grass
# channel it sits in.
TRACK1_WALLS = [
    # top: through the notch and down the kerb island between the two humps
    ((254, 0), (254, 400)),
    # left: down the long kerb island beside the start straight, then a short
    # link into the infield tire block
    ((131.5, 154), (131.5, 470)),
    ((131.5, 470), (202, 544)),
    # grass channel left of the S bend, from the top strip down to the block
    ((380, 187.5), (380, 522)),
    ((380, 522), (363, 544)),
    # grass strip under the long top straight
    ((380, 187.5), (720, 187.5)),
    # the S bend's centre island, out to the right edge
    ((507, 347.5), (900, 347.5)),
    # grass strip under the S bend, then down the right-hand channel
    ((380, 470), (743, 470)),
    ((743, 470), (743, 735)),
    # bottom hairpin island down to the bottom edge
    ((559.5, 600), (559.5, 900)),
    # bottom-left corner, midway between the diagonal straight and the corner
    ((0, 709), (191, 900)),
]

# Solid tire blocks (filled polygons), same coordinate space. The infield's
# grass is a right-angled triangle (about (144,520) (387,520) (387,763)); the
# block is that triangle inset 24px from every edge, so it sits centred with an
# even grass margin all round.
TRACK1_BLOCKS = [
    [(202, 544), (363, 544), (363, 705)],
]

# Start/finish line across the start straight (left column), native coords.
# Driving *up* the straight (the race direction) across it counts as +1, see
# Track.finish_crossing (the point order sets the direction). It sits just
# behind the car's starting spot.
TRACK1_FINISH = ((131.5, 407), (0, 407))

TIRE_RADIUS = 7          # radius of one tire in the barrier, screen pixels
GRASS = 0
ROAD = 1


class Track:
    def __init__(self, track_img, walls, scale=1.0, tire_radius=TIRE_RADIUS, blocks=(),
                 finish_line=None):
        self.width, self.height = track_img.get_size()
        # opaque pixels are asphalt + kerbs; transparent pixels show the grass
        self.road_mask = pygame.mask.from_surface(track_img, 127)
        self.tire_radius = tire_radius
        self.walls = [(pygame.Vector2(a) * scale, pygame.Vector2(b) * scale)
                      for a, b in walls]
        self.blocks = [[pygame.Vector2(p) * scale for p in poly] for poly in blocks]
        self.finish_line = (tuple(pygame.Vector2(p) * scale for p in finish_line)
                            if finish_line else None)
        # a block collides through its outline (the inside is unreachable)
        self.block_edges = [(poly[i], poly[(i + 1) % len(poly)])
                            for poly in self.blocks for i in range(len(poly))]
        # invisible walls along the window edges so the car can't leave it
        w, h = self.width, self.height
        r = -tire_radius  # put the edge line just outside the window
        self.bounds = [
            (pygame.Vector2(r, r), pygame.Vector2(w - r, r)),
            (pygame.Vector2(w - r, r), pygame.Vector2(w - r, h - r)),
            (pygame.Vector2(w - r, h - r), pygame.Vector2(r, h - r)),
            (pygame.Vector2(r, h - r), pygame.Vector2(r, r)),
        ]

    # -- surfaces ----------------------------------------------------------
    def surface_at(self, x, y):
        x, y = int(x), int(y)
        if 0 <= x < self.width and 0 <= y < self.height and self.road_mask.get_at((x, y)):
            return ROAD
        return GRASS

    def grass_ratio(self, points):
        """Fraction (0..1) of the given points (e.g. the 4 wheels) on grass."""
        on_grass = sum(1 for p in points if self.surface_at(p[0], p[1]) == GRASS)
        return on_grass / len(points)

    # -- finish line -----------------------------------------------------------
    def finish_crossing(self, prev, cur):
        """+1 if moving prev->cur crosses the finish line in the race
        direction, -1 if crossing it backwards, 0 otherwise. The race
        direction is from the line's left side to its right side (looking from
        its first point to its second; screen y points down)."""
        if self.finish_line is None:
            return 0
        a, b = self.finish_line
        ab = b - a

        def side(p):
            return ab.x * (p[1] - a.y) - ab.y * (p[0] - a.x)

        s_prev, s_cur = side(prev), side(cur)
        if (s_prev < 0) == (s_cur < 0):
            return 0
        # where along the line did the crossing happen? must be within it
        t = s_prev / (s_prev - s_cur)
        hit = pygame.Vector2(prev) + (pygame.Vector2(cur) - pygame.Vector2(prev)) * t
        u = (hit - a).dot(ab) / ab.length_squared()
        if not 0 <= u <= 1:
            return 0
        return 1 if s_cur >= 0 else -1

    # -- walls -------------------------------------------------------------
    def all_segments(self):
        return self.walls + self.block_edges + self.bounds

    @staticmethod
    def closest_point(p, a, b):
        ab = b - a
        length_sq = ab.length_squared()
        if length_sq == 0:
            return pygame.Vector2(a)
        t = max(0.0, min(1.0, (p - a).dot(ab) / length_sq))
        return a + ab * t

    def push_out_circle(self, center, radius):
        """Returns (push_vector, normal) moving a circle out of every wall it
        overlaps, or (None, None) if it touches nothing. Walls are treated as
        capsules whose thickness is the tire radius."""
        total_push = pygame.Vector2(0, 0)
        hit = False
        for a, b in self.all_segments():
            p = self.closest_point(center + total_push, a, b)
            delta = center + total_push - p
            min_dist = radius + self.tire_radius
            dist_sq = delta.length_squared()
            if dist_sq >= min_dist * min_dist:
                continue
            dist = math.sqrt(dist_sq)
            if dist < 1e-6:
                # centre exactly on the wall line: push perpendicular to it
                ab = b - a
                normal = pygame.Vector2(-ab.y, ab.x).normalize()
            else:
                normal = delta / dist
            total_push += normal * (min_dist - dist)
            hit = True
        if not hit:
            return None, None
        normal = total_push.normalize() if total_push.length_squared() > 1e-12 else None
        return total_push, normal

    def ray_distance(self, origin, direction, max_dist=400):
        """Distance from origin along direction to the nearest tire wall (for
        future AI sensors). Returns max_dist if nothing is hit."""
        best = max_dist
        d = pygame.Vector2(direction).normalize()
        for a, b in self.all_segments():
            e = b - a
            denom = d.x * e.y - d.y * e.x
            if abs(denom) < 1e-9:
                continue
            ao = a - origin
            t = (ao.x * e.y - ao.y * e.x) / denom
            u = (ao.x * d.y - ao.y * d.x) / denom
            if 0 <= u <= 1 and 0 <= t < best:
                best = t
        return best

    # -- rendering -----------------------------------------------------------
    def build_wall_surface(self):
        """Pre-render the tire barriers once onto a transparent surface."""
        surf = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        r = self.tire_radius
        spacing = r * 1.75  # tires overlap a little, like a real stack

        tire_positions = []
        for a, b in self.walls:
            tire_positions += self._tires_along(a, b, spacing)
        for poly in self.blocks:
            tire_positions += self._tires_in_polygon(poly, r)

        # soft drop shadow first so it sits under every tire
        shadow = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        for p in tire_positions:
            pygame.draw.circle(shadow, (0, 0, 0, 70), (p.x + 2, p.y + 3), r + 1)
        surf.blit(shadow, (0, 0))

        for p in tire_positions:
            c = (round(p.x), round(p.y))
            pygame.draw.circle(surf, (24, 24, 26), c, r)             # dark outline
            pygame.draw.circle(surf, (62, 62, 66), c, r - 1)         # rubber
            pygame.draw.circle(surf, (84, 84, 90), c, r - 2, 1)      # sidewall ring
            pygame.draw.circle(surf, (34, 34, 37), c, max(1, r - 4)) # hole
            # small highlight to give the rubber some volume
            pygame.draw.circle(surf, (118, 118, 124), (c[0] - r // 3, c[1] - r // 3), 1)
        return surf

    @staticmethod
    def _tires_along(a, b, spacing):
        seg = b - a
        count = max(1, int(seg.length() // spacing))
        return [a + seg * (i / count) for i in range(count + 1)]

    def _tires_in_polygon(self, poly, r):
        """Tires stacked in staggered rows inside the polygon, with a clean row
        of tires running along every edge."""
        spacing = r * 1.75
        tires = []
        for i in range(len(poly)):
            tires += self._tires_along(poly[i], poly[(i + 1) % len(poly)], spacing)[:-1]
        edge_tires = list(tires)

        def inside(p, margin):
            for i in range(len(poly)):
                a, b = poly[i], poly[(i + 1) % len(poly)]
                e = b - a
                # signed distance to the edge, positive on the polygon's inside
                side = (e.x * (p.y - a.y) - e.y * (p.x - a.x)) / e.length()
                if side * self._winding(poly) < margin:
                    return False
            return True

        xs = [p.x for p in poly]
        ys = [p.y for p in poly]
        row_gap = spacing * 0.87
        y, row = min(ys), 0
        while y <= max(ys):
            x = min(xs) + (spacing / 2 if row % 2 else 0)
            while x <= max(xs):
                p = pygame.Vector2(x, y)
                if inside(p, r * 0.6) and all(p.distance_to(t) > spacing * 0.7 for t in edge_tires):
                    tires.append(p)
                x += spacing
            y += row_gap
            row += 1
        return tires

    @staticmethod
    def _winding(poly):
        area = sum(poly[i].x * poly[(i + 1) % len(poly)].y - poly[(i + 1) % len(poly)].x * poly[i].y
                   for i in range(len(poly)))
        return 1 if area > 0 else -1
