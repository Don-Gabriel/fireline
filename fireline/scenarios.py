"""Scenario generator for testing strategies on stand-in terrain.

Each (seed, condition) pair always gives the same scenario, so every strategy is compared
under identical initial conditions.
"""
from __future__ import annotations

import numpy as np

from .config import Spotting
from .env import CREW, HELI, Scenario
from .landscape import Weather, synthetic_landscape

CONDITIONS = ("steady", "windshift", "second_ignition", "severe")


def make_scenario(seed: int, condition: str = "steady", n_crews: int = 4, n_helis: int = 1,
                  steps: int = 96, dispatch_delay: int = 6, spotting: bool = True) -> Scenario:
    rng = np.random.default_rng(10_000 + seed)
    land = synthetic_landscape(seed)
    speed, frm = float(rng.uniform(4.0, 9.0)), float(rng.uniform(0.0, 360.0))
    if condition == "severe":                       # strong wind and a late call-out: the fire has escaped
        speed, dispatch_delay = float(rng.uniform(9.0, 13.0)), 12
    weather = Weather.constant(steps, speed, frm)
    if condition == "windshift":
        weather = weather.with_change(steps // 4, from_deg=frm + float(rng.choice([-90.0, 90.0])))

    base = np.unravel_index(int(np.argmax(land.value)), land.value.shape)
    base = (int(base[0]) + 1, int(base[1]) + 1)                 # centre of the settlement

    def random_cell():
        while True:
            r, c = int(rng.integers(18, 46)), int(rng.integers(12, 40))
            # a fire never starts on top of the station where the units wait (at least 600 m away)
            if land.burnable[r, c] and land.moisture[r, c] < 0.2 and max(abs(r - base[0]), abs(c - base[1])) >= 6:
                return (r, c)

    ignition = random_cell()
    events = []
    if condition == "second_ignition":
        events.append((steps // 4, "ignite", random_cell()))
    units = [(CREW, base)] * n_crews + [(HELI, base)] * n_helis
    return Scenario(name=f"{condition}-{seed}", land=land, weather=weather, ignitions=[ignition],
                    units=units, steps=steps, dispatch_delay=dispatch_delay, events=events,
                    spotting=Spotting() if spotting else None, seed=seed)
