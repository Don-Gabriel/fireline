"""Scenario generator for testing strategies on stand-in terrain.

Each (seed, condition) pair always gives the same scenario, so every strategy is compared
under identical initial conditions.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.ndimage import uniform_filter

from .config import Spotting
from .env import CREW, HELI, Scenario
from .landscape import Weather, synthetic_landscape
from .realdata import real_landscape, weather_table, weather_window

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


# ---- real Nilgiris terrain and recorded weather ----------------------------------------------------
REAL_CONDITIONS = ("dry_day", "worst_days", "two_fires")


@lru_cache(maxsize=None)
def _site(site: str):
    """Landscape, weather table, typical afternoon fuel moisture and candidate start hours for a site."""
    land = real_landscape(site)
    df = weather_table(site)
    hour = df["time"].dt.hour.to_numpy()
    afternoon = (hour >= 11) & (hour <= 15)
    reference = float(np.median(df["fuel_moisture"].to_numpy()[afternoon]))
    # A window is usable if it starts in the afternoon and no rain falls in its first six hours.
    rain = df["precipitation"].to_numpy() > 0.1
    dry_ahead = ~np.array([rain[i : i + 6].any() for i in range(len(df))])
    fm, ws = df["fuel_moisture"].to_numpy(), df["wind_speed_10m"].to_numpy()
    danger = ws * np.clip(0.30 - fm, 0.0, None)                 # windier and drier = higher
    # The table holds January to April of each year back to back, so a window must not run off the
    # end of April into the next January: the row 18 hours later has to be 18 hours later.
    t = df["time"].to_numpy()
    unbroken = np.zeros(len(df), dtype=bool)
    unbroken[:-18] = (t[18:] - t[:-18]) == np.timedelta64(18, "h")
    usable = np.flatnonzero(afternoon & dry_ahead & unbroken)
    dry = usable[fm[usable] < reference]                        # drier than a typical afternoon
    worst = usable[danger[usable] >= np.quantile(danger[usable], 0.95)]
    # The station: the most built-up 300 m block, or the middle of the south edge where there is no settlement.
    built = uniform_filter(land.value, size=3, mode="nearest")
    if built.max() > 2.0:
        base = tuple(int(v) for v in np.unravel_index(int(np.argmax(built)), built.shape))
    else:
        rr, cc = np.nonzero(land.passable)
        k = int(np.argmin(np.hypot(rr - (land.grid.rows - 6), cc - land.grid.cols // 2)))
        base = (int(rr[k]), int(cc[k]))
    return land, df, reference, dry, worst, base


def make_real_scenario(site: str, seed: int, condition: str = "dry_day", n_crews: int = 4, n_helis: int = 1,
                       steps: int = 96, dispatch_delay: int = 6, spotting: bool = True) -> Scenario:
    """A fire on real terrain under a recorded stretch of dry-season weather.

    dry_day     starts on an afternoon drier than typical for the site
    worst_days  starts on one of the 5 % most dangerous afternoons on record (wind x dryness)
    two_fires   dry_day plus a second ignition four hours in
    """
    land, df, reference, dry, worst, base = _site(site)
    rng = np.random.default_rng(20_000 + seed)
    start = int(rng.choice(worst if condition == "worst_days" else dry))
    weather = weather_window(df, start, steps, reference)
    edge = 5

    def random_cell():
        for _ in range(10_000):
            r, c = int(rng.integers(edge, land.grid.rows - edge)), int(rng.integers(edge, land.grid.cols - edge))
            if (land.burnable[r, c] and land.density[r, c] >= 0.5 and land.value[r, c] < 2.0
                    and max(abs(r - base[0]), abs(c - base[1])) >= 8):
                return (r, c)
        raise RuntimeError(f"no ignition cell found on {site}")

    ignition = random_cell()
    events = [(steps // 4, "ignite", random_cell())] if condition == "two_fires" else []
    units = [(CREW, base)] * n_crews + [(HELI, base)] * n_helis
    when = df["time"].iloc[start]
    return Scenario(name=f"{site}-{condition}-{seed}-{when:%Y%m%d%H}", land=land, weather=weather,
                    ignitions=[ignition], units=units, steps=steps, dispatch_delay=dispatch_delay, events=events,
                    spotting=Spotting() if spotting else None, seed=seed)
