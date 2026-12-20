"""Scenario generator for testing strategies on stand-in terrain.

Each (seed, condition) pair always gives the same scenario, so every strategy is compared
under identical initial conditions.
"""
from __future__ import annotations

from dataclasses import replace
from functools import lru_cache

import numpy as np
from scipy.ndimage import uniform_filter

from . import risklink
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
REAL_CONDITIONS = ("dry_day", "worst_days", "two_fires", "wind_turn", "crew_lost")
ON_WORST_DAYS = ("worst_days", "wind_turn", "crew_lost")      # conditions that use the worst-days weather
SURPRISE_STEP = 12                                            # two hours in: one hour after the units set out


def turn_wind(weather: Weather, step: int, degrees: float) -> Weather:
    """The same weather with the wind direction turned by `degrees` (clockwise positive) from `step` on."""
    wf = weather.wind_from.copy()
    wf[step:] = (wf[step:] + degrees) % 360.0
    return replace(weather, wind_from=wf)


@lru_cache(maxsize=None)
def _site(site: str):
    """Landscape, weather table, typical afternoon fuel moisture and candidate start hours for a site."""
    land = real_landscape(site)
    from . import district                                    # roads come from the region store, which has the same footprint
    if district.have():
        from .realdata import SITES
        land.road = district.sheet(SITES[site]["lat"], SITES[site]["lon"]).road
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
    return land, df, reference, dry, worst, default_station(land)


def default_station(land) -> tuple[int, int]:
    """Where units wait: the most built-up 300 m block, or the middle of the south edge where there is no settlement."""
    built = uniform_filter(land.value, size=3, mode="nearest")
    if built.max() > 2.0:
        return tuple(int(v) for v in np.unravel_index(int(np.argmax(built)), built.shape))
    rr, cc = np.nonzero(land.passable)
    k = int(np.argmin(np.hypot(rr - (land.grid.rows - 6), cc - land.grid.cols // 2)))
    return (int(rr[k]), int(cc[k]))


STATIONS = ("built", "risk", "even")
IGNITIONS = ("uniform", "risk")


@lru_cache(maxsize=None)
def site_stations(site: str, risk_map: str = "all_years") -> dict:
    """Where the units could wait on a site.

    built  the most built-up block (the original rule)
    risk   the cell with the least risk-weighted distance to fuel, from the fire-risk model
    even   the same rule with the risk taken out: least distance to fuel. It separates what the risk map
           adds from what merely being central adds.
    """
    land, base = _site(site)[0], _site(site)[5]
    return {"built": base, "risk": risklink.risk_station(land, risklink.site_risk(site, risk_map)),
            "even": risklink.risk_station(land, np.ones(land.density.shape))}


def make_real_scenario(site: str, seed: int, condition: str = "dry_day", n_crews: int = 4, n_helis: int = 1,
                       steps: int = 96, dispatch_delay: int = 6, spotting: bool = True, ignition: str = "uniform",
                       station: str = "built", risk_map: str = "all_years", ignition_cell=None) -> Scenario:
    """A fire on real terrain under a recorded stretch of dry-season weather.

    dry_day     starts on an afternoon drier than typical for the site
    worst_days  starts on one of the 5 % most dangerous afternoons on record (wind x dryness)
    two_fires   dry_day plus a second ignition four hours in
    wind_turn   worst_days, and the wind turns 90 degrees clockwise two hours in (not in the planner's forecast)
    crew_lost   worst_days, and one ground crew is withdrawn two hours in

    wind_turn and crew_lost use the same fire and the same weather as worst_days for the same seed, so the
    cost of the surprise can be read off as a paired difference.

    ignition       'uniform': anywhere with fuel. 'risk': in proportion to the fire-risk model's map.
    ignition_cell  start the fire at this cell instead (for example a recorded detection).
    station        where the units wait: see site_stations.
    risk_map       which map of data/model/risk_map.npz to use for 'risk' choices.

    With the defaults the scenario is exactly what it was before the risk model existed. With any other
    choice the fire is kept at least 800 m from all three possible stations, so that the same seed gives
    the same fire whichever station is chosen and stations can be compared like for like.
    """
    land, df, reference, dry, worst, base = _site(site)
    rng = np.random.default_rng(20_000 + seed)
    start = int(rng.choice(worst if condition in ON_WORST_DAYS else dry))
    weather = weather_window(df, start, steps, reference)
    if condition == "wind_turn":
        weather = turn_wind(weather, SURPRISE_STEP, 90.0)
    surprise = [(SURPRISE_STEP, "lose_unit", 0)] if condition == "crew_lost" and n_crews > 0 else []
    edge = 5
    linked = ignition != "uniform" or station != "built" or ignition_cell is not None

    def random_cell():
        for _ in range(10_000):
            r, c = int(rng.integers(edge, land.grid.rows - edge)), int(rng.integers(edge, land.grid.cols - edge))
            if (land.burnable[r, c] and land.density[r, c] >= 0.5 and land.value[r, c] < 2.0
                    and max(abs(r - base[0]), abs(c - base[1])) >= 8):
                return (r, c)
        raise RuntimeError(f"no ignition cell found on {site}")

    if linked:
        stations = site_stations(site, risk_map)
        base = stations[station]
        allowed = risklink.can_start_here(land, tuple(stations.values()))
        weight = risklink.site_risk(site, risk_map) if ignition == "risk" else None
        if ignition_cell is not None:
            first = risklink.nearest_allowed(ignition_cell, allowed)
            if first is None:
                raise ValueError(f"{ignition_cell} on {site} is not near any cell where a fire may start")
        else:
            first = risklink.draw_ignition(rng, allowed, weight)
        events = [(steps // 4, "ignite", risklink.draw_ignition(rng, allowed, weight))] if condition == "two_fires" else []
        events += surprise
        tag = f"-{'at%d_%d' % first if ignition_cell is not None else ignition}-{station}"
    else:
        first = random_cell()
        events = [(steps // 4, "ignite", random_cell())] if condition == "two_fires" else []
        events += surprise
        tag = ""
    units = [(CREW, base)] * n_crews + [(HELI, base)] * n_helis
    when = df["time"].iloc[start]
    return Scenario(name=f"{site}-{condition}-{seed}-{when:%Y%m%d%H}{tag}", land=land, weather=weather,
                    ignitions=[first], units=units, steps=steps, dispatch_delay=dispatch_delay, events=events,
                    spotting=Spotting() if spotting else None, seed=seed)
