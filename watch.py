"""Replay the AI's fastest lap (saved by train.py).

    python watch.py                          plays replays/best_lap.json
    python watch.py replays/other.json       plays another replay

SPACE = pause, R = restart, ESC = quit.
The sim is deterministic, so feeding it the same actions from the same start
drives exactly the same lap. Nothing is learned here, it's only a recording.
"""
import json
import sys

import pygame

from car_env import CarEnv
from sim import Sim, FIXED_DT, MAP_SCALE, ROOT

path = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "replays/best_lap.json")
files = sorted(path.glob("*.json")) if path.is_dir() else [path]
replays = [json.load(open(f)) for f in files]


pygame.init()
sims = [Sim() for run in replays]
sim = sims[0]
screen = pygame.display.set_mode((sim.track.width, sim.track.height))
pygame.display.set_caption(f"Replay: {len(replays)} laps")
track_img = sim.track_img.convert_alpha()
car_img = sim.car_img.convert_alpha()
border_img = pygame.transform.scale_by(pygame.image.load(ROOT / "public" / "track1_border.png"), MAP_SCALE).convert_alpha()
font = pygame.font.SysFont("arial", 28, bold=True)
small_font = pygame.font.SysFont("arial", 14, bold=True)
clock = pygame.time.Clock()

step = 0          # which sim step we're on; action number = step // action_repeat
paused = False
running = True
while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
            running = False
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
            paused = not paused
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_r:
            for s in sims:
                s.reset()
            step = 0

    """ # one sim step per frame at 60 FPS = real speed (FIXED_DT is 1/60 s)
    action_index = step // replay["action_repeat"]
    if not paused and not sim.finished and action_index < len(replay["actions"]):
        sim.step(CarEnv.ACTIONS[replay["actions"][action_index]], FIXED_DT)
        step += 1
    """
    for s, r in zip(sims, replays):
        action_index = step // r["action_repeat"]
        if not paused and not s.finished and action_index < len(r["actions"]):
            s.step(CarEnv.ACTIONS[r["actions"][action_index]], FIXED_DT)
        
    if not paused:
        step += 1

    # draw: grass, track, kerbs, tire walls, car, timer
    screen.fill((22, 222, 32))
    screen.blit(track_img, (0, 0))
    screen.blit(border_img, (0, 0))
    for a, b in sim.track.walls:
        pygame.draw.line(screen, (40, 40, 44), a, b, sim.track.tire_radius * 2)
    for poly in sim.track.blocks:
        pygame.draw.polygon(screen, (40, 40, 44), poly)


    for s, r in zip(sims, replays):
        rotated = pygame.transform.rotate(car_img, s.car.angle)
        screen.blit(rotated, rotated.get_rect(center=s.car.center()))
        tag = small_font.render(f"{r['lap_time']:.2f}", True, (255, 255, 255), (0, 0, 0))
        screen.blit(tag, s.car.center() + pygame.Vector2(12, -20))
        screen.blit(font.render(f"{step / 60:.2f}s", True, (255, 255, 255), (0, 0, 0)), (10, 10))
    
    pygame.display.flip()
    clock.tick(60)

pygame.quit()
