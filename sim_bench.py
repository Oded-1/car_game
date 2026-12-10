import json
import time

from car import Controls
from sim import ROOT, Sim
import sim




def next_event(i):
    return Controls(
        left=(i // 60) % 4 == 0,
        right=(i // 60) % 4 == 1,
        gas=True,
        brake=i == 60,
        handbrake=False,
    ) 

def run(n_steps):

    sim = Sim()

    start = time.perf_counter()

    
    for i in range(n_steps):
        sim.step(next_event(i))

    end = time.perf_counter()

    elapsedTime = end - start
    carState = (sim.car.x, sim.car.y, sim.car.angle, sim.time, sim.finished)
    return elapsedTime, carState


timeA, a = run(10_000)
timeB, b = run(10_000)
print("steps per sec = ",10000/timeA,"  &   ", 10000/timeB)
print(a==b)
print(a)
print(b)
