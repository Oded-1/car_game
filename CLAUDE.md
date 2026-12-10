# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

A top-down 2D car racing game (1-lap time attack) built with `pygame-ce`. The car has drift physics; grass (transparent pixels of `track1.png`) slows it and cuts grip; tire walls block shortcuts. The next goal is training an RL agent to drive the fastest lap (see "Roadmap").

## Running the game

Venvs are per-machine and gitignored (`.venv*/`). On a new machine:

```bash
uv venv --python 3.12
source .venv/bin/activate
uv pip install pygame-ce
```

```bash
python main.py
```

Paths are resolved from `sim.ROOT` (the repo folder), so the working directory doesn't matter. No `requirements.txt`, lint config or test suite yet.

## Architecture

Two layers: a **simulation** with no window (`sim.py`, `car.py`, `track.py`) and the **human front-end** (`main.py`). The sim files must never use `pygame.display`/`font`/`key`/`event`, drawing, or `.convert()`, and never import `main` — the AI trains on them headlessly.

- **`track.py`** — track data in native 900x900 image coords (`WALLS` segments, `BLOCKS` filled polygons, `FINISH` line), scaled at load. `Track` holds the road mask (`grass_ratio`), `segments` (walls + block outlines + invisible window edges), `push_out_circle` (collision, walls are capsules of `TIRE_RADIUS`), `finish_crossing` (+1 forward / -1 backward) and `ray_distance` (for future AI sensors).
- **`car.py`** — `Controls` dataclass (left/right/gas/brake/handbrake) and `Car`. All tuning numbers are class constants. `Car.update(controls, dt)` steers, accelerates/brakes/coasts, then `_move`: grass effects, grip-based slide (`velocity` lerps toward `forward_vector() * forward_speed`), sub-stepped movement with `_resolve_walls` (3 circles vs wall capsules). `velocity` is in screen space. `last_impact` = last wall hit speed.
- **`sim.py`** — `Sim` loads the track/car images (unconverted), builds `Track` + `Car`; `reset()`; `step(controls, dt=FIXED_DT)` advances physics + lap timer and returns True on the step the lap completes (`finished`, `time`, net `crossings`). Starts racing immediately — no menu/countdown.
- **`main.py`** — window, `convert_alpha` copies of the images, tire-wall and finish-line pictures, keyboard → `Controls`, skid marks, HUD/menu/countdown/results drawing, game flow (`menu` → `countdown` → `racing`), best time in `best_time.txt` (gitignored). The world surface sits under a `HUD_HEIGHT` bar so game coords match the track image.

Assets in `public/`: `track1.png`, `track1_border.png` (drawn on top of the track), `car_red.png` (nose points down at angle 0), `finish.png`. `ariel.jpeg` is unused.

## Known gaps

No checkpoints (a lap = net +1 finish crossing; reversing over the line counts -1). Main still steps physics with the real frame `dt`, not `FIXED_DT`, so human physics can vary slightly with frame rate. To add/move a tire barrier, edit `WALLS`/`BLOCKS` in `track.py`, down the measured centre of a kerb island or grass channel (off the asphalt).

## Roadmap: AI player

Train an agent with RL (Gymnasium env around `Sim`, PPO via Stable-Baselines3) to beat the human best lap. The user wants to be taught and to write the AI code themselves — explain and review rather than implementing, unless asked. Observations will come from the car state + ray sensors; reward from progress along a track centerline (still to be recorded), wall hits (`last_impact`) and lap completion.
