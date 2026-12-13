"""The human-playable game: window, keyboard, menus and all the drawing.
The world itself (car, track, lap timing) lives in sim.py."""
import json
import math

import pygame

from car_observations import CarObservations
from car import Controls
from sim import Sim, ROOT, MAP_SCALE, FIXED_DT as DT
 

pygame.init()

# -- the world (needs no window, so it can be built first) ----------------------
sim = Sim()
car, track = sim.car, sim.track
car_observations = CarObservations(sim)
# -- window --------------------------------------------------------------------
# The window is the track plus a HUD bar on top. The track is drawn on its own
# `world` surface so game coordinates stay the same as the track image.
HUD_HEIGHT = 48
FPS = 60
RECORD_CENTERLINE = False   # if True, saves the car's centerline to centerline.json (for AI training)

with open(ROOT / "centerline.json", "r", encoding="utf-8") as f:
    TRACKRUN = json.load(f)

screen = pygame.display.set_mode((track.width, track.height + HUD_HEIGHT))
pygame.display.set_caption("Car Game")
world = pygame.Surface((track.width, track.height))
clock = pygame.time.Clock()
accumulator = 0.0

# convert() / convert_alpha() make images much faster to draw (needs the window)
track_img = sim.track_img.convert_alpha()
car_img = sim.car_img.convert_alpha()
border_img = pygame.transform.scale_by(
    pygame.image.load(ROOT / "public" / "track1_border.png"), MAP_SCALE).convert_alpha()

font = pygame.font.Font(None, 30)
hud_font = pygame.font.Font(None, 34)
small_font = pygame.font.Font(None, 26)
big_font = pygame.font.Font(None, 150)
title_font = pygame.font.Font(None, 84)

GRASS_GREEN = (22, 222, 32)
HUD_BG = (28, 30, 34)
HUD_TEXT = (235, 235, 235)
HUD_DIM = (150, 155, 165)
ACCENT = (255, 205, 40)
GO_GREEN = (60, 230, 90)


# -- static pictures, built once -----------------------------------------------
def build_tire_layer(track):
    """Draw every tire wall onto one transparent picture."""
    r = track.tire_radius
    spacing = r * 1.75   # tires overlap a little, like a real stack

    def tires_along(a, b):
        count = max(1, int((b - a).length() // spacing))
        return [a + (b - a) * (i / count) for i in range(count + 1)]

    tires = []
    for a, b in track.walls:
        tires += tires_along(a, b)
    for poly in track.blocks:
        edge_tires = []
        for i in range(len(poly)):
            edge_tires += tires_along(poly[i], poly[(i + 1) % len(poly)])
        # fill the inside with staggered rows, skipping spots too close to the edge row
        shape = pygame.Surface((track.width, track.height), pygame.SRCALPHA)
        pygame.draw.polygon(shape, (255, 255, 255), poly)
        inside = pygame.mask.from_surface(shape)
        xs, ys = [p.x for p in poly], [p.y for p in poly]
        y, row = min(ys), 0
        while y <= max(ys):
            x = min(xs) + (spacing / 2 if row % 2 else 0)
            while x <= max(xs):
                p = pygame.Vector2(x, y)
                if (inside.get_at((int(x), int(y)))
                        and all(p.distance_to(t) > spacing * 0.7 for t in edge_tires)):
                    tires.append(p)
                x += spacing
            y += spacing * 0.87
            row += 1
        tires += edge_tires

    layer = pygame.Surface((track.width, track.height), pygame.SRCALPHA)
    shadow = pygame.Surface((track.width, track.height), pygame.SRCALPHA)
    for p in tires:
        pygame.draw.circle(shadow, (0, 0, 0, 70), (p.x + 2, p.y + 3), r + 1)
    layer.blit(shadow, (0, 0))
    for p in tires:
        c = (round(p.x), round(p.y))
        pygame.draw.circle(layer, (24, 24, 26), c, r)              # dark outline
        pygame.draw.circle(layer, (62, 62, 66), c, r - 1)          # rubber
        pygame.draw.circle(layer, (84, 84, 90), c, r - 2, 1)       # sidewall ring
        pygame.draw.circle(layer, (34, 34, 37), c, max(1, r - 4))  # hole
        pygame.draw.circle(layer, (118, 118, 124), (c[0] - r // 3, c[1] - r // 3), 1)  # shine
    return layer


def build_finish_line(track):
    """Checkered strip cut from finish.png, laid across the start straight's asphalt."""
    road_x = (29, 95)   # asphalt edges of the start straight, screen px
    height = 14
    tile = pygame.image.load(ROOT / "public" / "finish.png").convert()
    tile = pygame.transform.scale(tile, (tile.get_width() * 7 // 4, tile.get_height() * 7 // 4))
    img = tile.subsurface((0, 0, road_x[1] - road_x[0], height)).copy()
    pos = (road_x[0], round(track.finish_line[0].y - height / 2))
    return img, pos


tire_layer = build_tire_layer(track)
finish_img, finish_pos = build_finish_line(track)


# -- best time (saved between games; the AI never touches it) -------------------
BEST_TIME_FILE = ROOT / "best_time.txt"


def load_best():
    try:
        return float(BEST_TIME_FILE.read_text())
    except (OSError, ValueError):
        return None


def format_time(seconds):
    if seconds is None:
        return "--:--.---"
    minutes, secs = divmod(seconds, 60)
    return f"{int(minutes)}:{secs:06.3f}"


# -- input -----------------------------------------------------------------------
def read_controls():
    keys = pygame.key.get_pressed()
    return Controls(
        left=keys[pygame.K_LEFT] or keys[pygame.K_a],
        right=keys[pygame.K_RIGHT] or keys[pygame.K_d],
        gas=keys[pygame.K_UP] or keys[pygame.K_w],
        brake=keys[pygame.K_DOWN] or keys[pygame.K_s],
        handbrake=keys[pygame.K_SPACE],
    )


# -- skid marks --------------------------------------------------------------------
def update_skid_marks(marks, dt):
    for mark in marks:
        mark["life"] -= dt
    marks[:] = [m for m in marks if m["life"] > 0]

    slip = car.slip_angle()
    if slip > 5 and car.velocity.length() > 30:
        intensity = min(slip / 40, 1)
        # a handbrake slide leaves dark rubber; normal cornering only a faint scuff,
        # and grass shows less of it
        alpha = (90 + 120 * intensity) if car.handbrake else 40 * intensity
        alpha *= 1 - 0.6 * car.grass
        for wheel in car.wheel_positions()[2:]:   # the two rear wheels
            marks.append({"pos": wheel, "angle": car.angle, "life": 1.2, "alpha": alpha})

    del marks[:-400]   # keep at most 400


# -- drawing -----------------------------------------------------------------------
def draw_text(surf, f, text, pos, color=HUD_TEXT, anchor="center"):
    """Text with a small drop shadow, anchored at pos (e.g. "midleft")."""
    if not text:
        return
    img = f.render(text, True, color)
    rect = img.get_rect(**{anchor: pos})
    surf.blit(f.render(text, True, (0, 0, 0)), rect.move(2, 2))
    surf.blit(img, rect)


def draw_rotated(surf, img, top_left, angle):
    """Blit img rotated around its own centre (not its top-left corner)."""
    rotated = pygame.transform.rotate(img, angle)
    surf.blit(rotated, rotated.get_rect(center=img.get_rect(topleft=top_left).center))


def draw_world(surf, marks):
    surf.fill(GRASS_GREEN)
    surf.blit(track_img, (0, 0))
    surf.blit(border_img, (0, 0))
    surf.blit(finish_img, finish_pos)

    for mark in marks:
        fade = mark["life"] / 1.2
        mark_img = pygame.Surface((4, 10), pygame.SRCALPHA)
        mark_img.fill((25, 25, 25, min(int(mark["alpha"] * fade), 255)))
        draw_rotated(surf, mark_img, mark["pos"] - pygame.Vector2(2, 5), mark["angle"])

    draw_rotated(surf, car_img, (car.x, car.y), car.angle)
    
    if show_trackRun:
        pygame.draw.lines(surf, (0, 200, 255), True, TRACKRUN, 2)
        c = sim.car.center()
        angles = CarObservations.RAY_ANGLES
        values = [car_observations.ray(angle) for angle in angles]
        for angle, value in zip(angles, values):    # each angle with its own reading
            direction = sim.car.forward_vector().rotate(angle)
            hit = c + direction * (value * CarObservations.MAX_DISTANCE)   # 0..1 back to pixels
            pygame.draw.line(surf, (255, 0, 0), c, hit, 2)
            pygame.draw.circle(surf, (255, 255, 0), hit, 3)                # where the ray stopped
        print(f"forward speed: {car_observations.getForwardSpeed()}    sideways speed: {car_observations.getSidewaysSpeed()}    on grass: {car_observations.getOnGrassVal()}")
        
        #pygame.draw.circle(surf, (0, 0, 0), TRACKRUN, 3)
    # tires go on top so the car slides *under* their edge instead of clipping through
    surf.blit(tire_layer, (0, 0))


    if state == RACING and not sim.finished and car.handbrake and car.slip_angle() > 12:
        draw_text(surf, font, "DRIFTING", (surf.get_width() // 2, surf.get_height() // 2), (200, 200, 200))


def draw_hud(surf):
    surf.fill(HUD_BG, (0, 0, surf.get_width(), HUD_HEIGHT))
    pygame.draw.line(surf, (60, 63, 70), (0, HUD_HEIGHT - 1), (surf.get_width(), HUD_HEIGHT - 1), 2)
    mid_y = HUD_HEIGHT // 2
    draw_text(surf, small_font, f"BEST {format_time(best_time)}", (18, mid_y), HUD_DIM, anchor="midleft")
    draw_text(surf, hud_font, f"TIME {format_time(sim.time)}", (surf.get_width() // 2, mid_y),
              ACCENT if sim.finished else HUD_TEXT)
    speed = round(car.velocity.length() * 0.8)   # px/s shown as "km/h" (top speed = 180)
    draw_text(surf, small_font, f"{speed:3d} km/h", (surf.get_width() - 18, mid_y), anchor="midright")
    draw_text(surf, small_font, f"PROG {sim.progress:.0f} / {sim.centerline.length:.0f}", (surf.get_width() - 18, mid_y + 20), anchor="midright")

def draw_panel(surf, lines, width=460):
    """Dim the track and show a centred box. lines: (text, font, colour)."""
    dim = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    dim.fill((0, 0, 0, 120))
    surf.blit(dim, (0, 0))

    gap = 14
    heights = [f.get_height() for _, f, _ in lines]
    panel = pygame.Rect(0, 0, width, sum(heights) + gap * (len(lines) - 1) + 60)
    panel.center = (surf.get_width() // 2, surf.get_height() // 2)
    pygame.draw.rect(surf, (24, 26, 30), panel, border_radius=16)
    pygame.draw.rect(surf, ACCENT, panel, 3, border_radius=16)

    y = panel.top + 30
    for (text, f, colour), h in zip(lines, heights):
        draw_text(surf, f, text, (panel.centerx, y + h // 2), colour)
        y += h + gap


def draw_big_word(surf, text, color, scale=1.0, alpha=255):
    """Huge centred word with a shadow (countdown numbers, GO!)."""
    center = (surf.get_width() // 2, surf.get_height() // 2)
    for c, offset in (((0, 0, 0), (4, 5)), (color, (0, 0))):
        img = pygame.transform.rotozoom(big_font.render(text, True, c), 0, scale)
        img.set_alpha(alpha)
        surf.blit(img, img.get_rect(center=(center[0] + offset[0], center[1] + offset[1])))


def draw_overlay(surf):
    if state == MENU:
        draw_panel(surf, [
            ("CAR GAME", title_font, ACCENT),
            ("1 lap time attack", small_font, HUD_DIM),
            ("", small_font, HUD_TEXT),
            ("W / UP  -  throttle", small_font, HUD_TEXT),
            ("S / DOWN  -  brake / reverse", small_font, HUD_TEXT),
            ("A D / LEFT RIGHT  -  steer", small_font, HUD_TEXT),
            ("SPACE  -  handbrake", small_font, HUD_TEXT),
            ("R  -  restart      ESC  -  menu", small_font, HUD_TEXT),
            ("", small_font, HUD_TEXT),
            ("Press ENTER to start", hud_font, ACCENT),
        ])
    elif state == COUNTDOWN:
        # each number pops in big and shrinks over its second
        frac = countdown % 1 or 1.0
        draw_big_word(surf, str(max(1, math.ceil(countdown))), (255, 255, 255), scale=0.8 + 0.6 * frac)
    elif sim.finished:
        lines = [("FINISHED!", title_font, ACCENT),
                 (f"TIME  {format_time(sim.time)}", hud_font, HUD_TEXT)]
        if new_best:
            lines.append(("NEW BEST!", hud_font, GO_GREEN))
        else:
            lines.append((f"BEST  {format_time(best_time)}", hud_font, HUD_DIM))
        lines += [("", small_font, HUD_TEXT),
                  ("ENTER / R  -  race again      ESC  -  menu", small_font, HUD_TEXT)]
        draw_panel(surf, lines, width=500)
    elif sim.time < GO_SECONDS:
        draw_big_word(surf, "GO!", GO_GREEN, alpha=int(255 * min((GO_SECONDS - sim.time) / 0.3, 1)))


def draw(marks):
    draw_world(world, marks)
    draw_overlay(world)
    draw_hud(screen)
    screen.blit(world, (0, HUD_HEIGHT))
    pygame.display.update()


# -- game flow: menu -> countdown -> racing (the sim says when the lap is done) ----
MENU, COUNTDOWN, RACING = "menu", "countdown", "racing"
COUNTDOWN_SECONDS = 3.0
GO_SECONDS = 0.8          # how long "GO!" shows after the countdown

state = MENU
countdown = COUNTDOWN_SECONDS
best_time = load_best()
new_best = False
skid_marks = []
recorded_points = []
show_trackRun = False


def restart(to_menu=False):
    global state, countdown, new_best, accumulator
    sim.reset()
    skid_marks.clear()
    recorded_points.clear()
    c = sim.car.center()
    recorded_points.append([c.x, c.y])
    countdown = COUNTDOWN_SECONDS
    new_best = False
    state = MENU if to_menu else COUNTDOWN
    accumulator = 0.0
    show_trackRun = False



running = True
while running:
    dt = max(0.001, min(0.1, clock.tick(FPS) / 1000))   # real seconds since last frame

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        
        elif event.type == pygame.KEYDOWN:
            enter = event.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
            if (event.key == pygame.K_F1):
                if show_trackRun:
                    show_trackRun = False
                else:
                    show_trackRun = True
            if state == MENU:
                if enter:
                    restart()
            elif event.key == pygame.K_ESCAPE:
                restart(to_menu=True)
            elif event.key == pygame.K_r or (sim.finished and enter):
                restart()
            
    if state == COUNTDOWN:
        countdown -= dt
        if countdown <= 0:
            state = RACING
    elif state == RACING:
        accumulator += dt
        lap_done = False
        controls = read_controls()   # one keyboard snapshot per frame, used by every step
        while accumulator >= DT:
            if sim.step(controls, DT):
                lap_done = True
            accumulator -= DT
        if RECORD_CENTERLINE:
            if (math.dist(recorded_points[-1], sim.car.center()) >= 10):
                c = sim.car.center()
                recorded_points.append([c.x, c.y])

        if (RECORD_CENTERLINE and lap_done):
            totalDist = 0 
            for i in range(len(recorded_points) - 1):
                totalDist += math.dist(recorded_points[i], recorded_points[i+1])
            print(f"Number of points: {len(recorded_points)}")
            print(f"Total distance of centerline: {totalDist}")
            with open(ROOT / "centerline.json", "w", encoding="utf-8") as f:
                json.dump(recorded_points, f, indent=4)

        if lap_done and (best_time is None or sim.time < best_time):
            best_time, new_best = sim.time, True
            BEST_TIME_FILE.write_text(f"{best_time:.3f}\n")
            


    update_skid_marks(skid_marks, dt)
    draw(skid_marks)

pygame.quit()
