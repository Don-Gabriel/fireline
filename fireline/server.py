"""Local API over the simulator, and the server for the built interface.

    python -m uvicorn fireline.server:app --port 8000

All simulation and planning run locally. Set FIRELINE_OFFLINE=1 to disable external services.
"""
from __future__ import annotations

import json
import os
import re
import socket
from tempfile import TemporaryDirectory
from threading import Lock
import time
import zipfile
from dataclasses import replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, StrictInt

from . import copilot, exports, fieldpage, incidents, risklink
from .briefing import compass, reference_briefing, situation, unsupported_numbers, prompt_text
from .env import CREW, HELI, FirelineEnv
from .forecast import burn_probability, ensemble_arrival
from .landscape import Weather
from .mincut import MinCutContainment
from .policies import NearestFlame, NoIntervention
from .realdata import COVER_NAMES, SITES, cover_summary, load_terrain
from .scenarios import IGNITIONS, REAL_CONDITIONS, STATIONS, _site, default_station, make_real_scenario, site_stations, turn_wind
from . import detections, district, live

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "out"
STRATEGIES = {"none": ("No response", NoIntervention), "nearest": ("Nearest flame", NearestFlame),
              "mincut": ("Minimum cut", MinCutContainment)}
CONDITION_TEXT = {"dry_day": "A dry afternoon", "worst_days": "One of the worst days on record",
                  "two_fires": "A dry afternoon, second fire after four hours",
                  "wind_turn": "A worst day, wind turns 90° after two hours",
                  "crew_lost": "A worst day, a crew is withdrawn after two hours"}
SITE_TEXT = {"masinagudi": "Masinagudi", "ooty": "Ooty", "coonoor": "Coonoor", "mukurthi": "Mukurthi"}
STATION_TEXT = {"built": "Most built-up block", "risk": "Placed from the risk map", "even": "Centre of the fuel"}
IGNITION_TEXT = {"uniform": "Anywhere with fuel", "risk": "Where the risk model expects fire"}
DRYNESS = {"typical": ("Typical", 0.50, "typical for an afternoon here"),
           "dry": ("Dry (driest 10 %)", 0.10, "dry, as on the driest 10 % of recorded afternoons here"),
           "very_dry": ("Very dry (driest 1 %)", 0.01, "very dry, as on the driest 1 % of recorded afternoons here")}
FORECAST_HOURS = (1, 2, 4, 8)
FORECAST_MEMBERS = 24


@lru_cache(maxsize=None)
def dryness_shift(site: str, level: str) -> float:
    """Fuel-moisture shift for a named dryness level: that quantile of the site's recorded afternoon fuel moisture,
    less the typical afternoon the landscape moisture was written for."""
    _, df, reference, *_ = _site(site)
    hour = df["time"].dt.hour.to_numpy()
    fm = df["fuel_moisture"].to_numpy()[(hour >= 11) & (hour <= 15)]
    return float(np.quantile(fm, DRYNESS[level][1]) - reference)

app = FastAPI(title="Fireline", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?", allow_methods=["*"],
                   allow_headers=["*"])


class RunRequest(BaseModel):
    site: str = "masinagudi"
    condition: str = "worst_days"
    seed: int = Field(4, ge=0, le=9999)      # default: the Masinagudi worst-day fire closest to the average scorecard result
    crews: int = Field(4, ge=0, le=8)
    helis: int = Field(1, ge=0, le=3)
    ignition: str = "uniform"
    station: str = "built"
    # What-if: things thrown at the response while it is under way (hours after ignition; 0 = off).
    wind_shift_hour: float = Field(0, ge=0, le=15)
    wind_shift_deg: float = Field(90, ge=-180, le=180)
    lose_crew_hour: float = Field(0, ge=0, le=15)
    second_fire_hour: float = Field(0, ge=0, le=15)
    second_fire_cell: tuple[int, int] | None = None
    # A reported incident: where the fire is, and the weather as observed (None = use the recorded day).
    ignition_cell: tuple[int, int] | None = None
    wind_speed: float | None = Field(None, ge=0, le=25)       # m/s at 10 m
    wind_from: float | None = Field(None, ge=0, le=360)       # degrees the wind blows from
    dryness: str = "dry"                                      # used only with an observed wind
    dispatch_min: int = Field(60, ge=0, le=180)               # minutes before the units set out
    # Anywhere in the region: with both set, the sheet is cut around this point and `site` is not used.
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    # Today's forecast: the hour the fire is reported in (local time, "2026-12-20T14:00"). Set, it is used in place
    # of a typed wind or a recorded day, and changes hour by hour through the run.
    forecast_start: str | None = Field(None, max_length=19)


def anywhere(q: "RunRequest") -> bool:
    return q.lat is not None and q.lon is not None


COMPASS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")


def place_text(lat: float, lon: float) -> tuple[str, dict | None]:
    """Where a point is, in words a duty officer would use: distance and direction from the nearest named place."""
    p = district.nearest_place(lat, lon)
    if p is None:
        return f"{lat:.4f}° N, {lon:.4f}° E", None
    if p["km"] < 0.5:
        return f"at {p['name']}", p
    return f"{p['km']:.1f} km {COMPASS[int(round(p['bearing_deg'] / 45.0)) % 8]} of {p['name']}", p


def _ints(a) -> list:
    return np.asarray(a).astype(int).ravel().tolist()


def build_scenario(q: RunRequest):
    if q.site not in SITES or q.condition not in REAL_CONDITIONS or q.ignition not in IGNITIONS or q.station not in STATIONS:
        raise HTTPException(422, "unknown site, condition, ignition or station")
    if q.dryness not in DRYNESS:
        raise HTTPException(422, "unknown dryness")
    weather_site = q.site
    if anywhere(q):
        if not district.have():
            raise HTTPException(404, "The region is not stored on this machine. Run scripts/fetch_district_data.py once.")
        if not district.inside(q.lat, q.lon):
            b = district.bounds()
            raise HTTPException(422, f"That point is outside the region we hold: latitude {b['lat_min']:.2f} to {b['lat_max']:.2f}, "
                                     f"longitude {b['lon_min']:.2f} to {b['lon_max']:.2f}.")
        weather_site = district.nearest_site(q.lat, q.lon)
        try:
            sc = district.district_scenario(q.lat, q.lon, q.seed, q.condition, n_crews=q.crews, n_helis=q.helis,
                                            dispatch_delay=int(round(q.dispatch_min / 10)),
                                            ignition_cell=tuple(q.ignition_cell) if q.ignition_cell else None)
        except ValueError:
            raise HTTPException(422, "Nothing within 3 km of that point can carry a fire. Mark the fire somewhere else.") from None
    else:
        try:
            sc = make_real_scenario(q.site, q.seed, q.condition, n_crews=q.crews, n_helis=q.helis, ignition=q.ignition,
                                    station=q.station, dispatch_delay=int(round(q.dispatch_min / 10)),
                                    ignition_cell=tuple(q.ignition_cell) if q.ignition_cell else None)
        except ValueError:
            raise HTTPException(422, "No fuel within 500 m of that point, or it is within 800 m of a station. "
                                     "Mark the fire somewhere else.") from None
    events, weather, notes = list(sc.events), sc.weather, []
    if q.forecast_start is not None:                                       # today's forecast, hour by hour
        try:
            start = datetime.fromisoformat(q.forecast_start)
        except ValueError:
            raise HTTPException(422, "The forecast hour could not be read.") from None
        lat, lon = (q.lat, q.lon) if anywhere(q) else (SITES[q.site]["lat"], SITES[q.site]["lon"])
        try:
            weather = live.weather(lat, lon, start, len(weather.wind_speed), _site(weather_site)[2])
        except live.NoForecast as e:
            raise HTTPException(422, f"{e} Type the wind and the dryness instead.") from None
    elif q.wind_speed is not None:                                         # the weather as observed, held constant
        n = len(weather.wind_speed)
        weather = Weather.constant(n, q.wind_speed, q.wind_from or 0.0, dryness_shift(weather_site, q.dryness))
    for step, kind, payload in sc.events:                                  # surprises that are part of the condition
        if kind == "lose_unit":
            notes.append({"step": step, "kind": "unit", "text": f"Crew {payload + 1} is withdrawn"})
    if q.condition == "wind_turn" and q.wind_speed is None and q.forecast_start is None:
        notes.append({"step": 12, "kind": "wind", "text": "Wind turns 90° clockwise"})
    if q.wind_shift_hour > 0:
        step = int(round(q.wind_shift_hour * 6))
        new_from = (float(weather.wind_from[min(step, len(weather.wind_from) - 1)]) + q.wind_shift_deg) % 360.0
        weather = turn_wind(weather, step, q.wind_shift_deg)               # the wind, turned from then on
        notes.append({"step": step, "kind": "wind", "text": f"Wind turns {abs(q.wind_shift_deg):.0f}° "
                      f"{'clockwise' if q.wind_shift_deg > 0 else 'anticlockwise'}, now from {new_from:.0f}°"})
    if q.lose_crew_hour > 0 and q.crews > 0:
        step = int(round(q.lose_crew_hour * 6))
        events.append((step, "lose_unit", 0))
        notes.append({"step": step, "kind": "unit", "text": "Crew 1 is withdrawn"})
    if q.second_fire_hour > 0:
        step = int(round(q.second_fire_hour * 6))
        land = sc.land
        allowed = risklink.can_start_here(land, (sc.units[0][1],) if sc.units else ())
        cell = risklink.nearest_allowed(q.second_fire_cell, allowed, max_cells=64) if q.second_fire_cell else None
        if cell is None:
            cell = risklink.draw_ignition(np.random.default_rng(77_000 + q.seed), allowed)
        events.append((step, "ignite", cell))
        notes.append({"step": step, "kind": "fire", "text": "A second fire starts", "cell": list(cell)})
    for step, kind, payload in sc.events:
        if kind == "ignite":
            notes.append({"step": step, "kind": "fire", "text": "A second fire starts", "cell": list(payload)})
    return replace(sc, events=events, weather=weather), sorted(notes, key=lambda n: n["step"])


def first_order(env: FirelineEnv, pol, *, check_spread: bool = True) -> dict:
    """The first plan as an order sheet: what each unit is to do, where, and when it can start."""
    from .robust import check_order

    g = env.grid
    sim = env.sim
    sit = situation(env, pol)
    prompt = prompt_text(sit)
    text = reference_briefing(sit, np.random.default_rng(0))
    attack = getattr(pol, "attack_cells", set())
    units = []
    for u in env.units:
        jobs = list(pol.queues.get(u.uid, []))
        entry = {"uid": u.uid, "name": f"{'Helicopter' if u.spec.air else 'Crew'} {u.uid + 1}",
                 "kind": "heli" if u.spec.air else "crew", "jobs": [[int(r), int(c), "attack" if (r, c) in attack else "line"]
                                                                    for r, c in jobs]}
        if jobs:
            first = jobs[0]
            cells = float(env.approach(u.uid)[first])
            steps = max(int(np.ceil(cells / u.spec.speed - 1e-9)) - 1, 0) + max(u.cooldown, 0)
            way = env.route_cells(u.uid, first)                 # along the roads where that is quicker
            entry.update(first_cell=[int(first[0]), int(first[1])], travel_km=round((way if np.isfinite(way) else cells) * g.cell_m / 1000.0, 1),
                         start_min=int((sim.step_index + steps) * g.dt_min),
                         bearing=compass(float(np.degrees(np.arctan2(first[1] - u.pos[1], -(first[0] - u.pos[0]))) % 360.0)))
            if not u.spec.air:
                # The way in, which is also the way out: each cell with the minutes needed to get back to it from the line.
                entry["way"] = [[int(r), int(c), round(left / u.spec.speed * g.dt_min, 1)] for r, c, left in env.route(u.uid, first)]
        units.append(entry)
    info = pol.info
    return {"step": int(sim.step_index), "minute": int(sim.time_min), "line_cells": int(info.get("line", 0)),
            "attack_cells": int(info.get("attack", 0)), "standoff_min": info.get("standoff"),
            "feasible": bool(info.get("feasible", True)), "units": units, "situation": sit, "prompt": prompt,
            "text": text, "unsupported_numbers": unsupported_numbers(prompt, text),
            "spread_check": check_order(env, pol) if check_spread else None}


LEAVE_MARGIN_MIN = 10          # kept in hand: one step of the simulation. ASSUMPTION.


def add_leave(order: dict | None, burn_step, dt_min: float, shape=(64, 64)) -> None:
    """Give every ground unit in an order its pull-back time: the last minute at which it can leave its line and
    still get out the way it came in, ahead of the fire.

    `burn_step` is when each cell burns in the run in which this order is carried out (-1 for never). The fire with
    nobody acting is the wrong yardstick here: the planner builds line at the fire's edge, so against that fire
    almost every unit would have to leave at once, which says nothing. The question answered is the useful one:
    with the order carried out, does the fire still cross this unit's way, and by when must it be through?

    Each cell of the way is one of three things. Burned before the order was given: behind the fire, not counted.
    Burning before the unit would pass it going in: the fire is across the way in first (flame stops a ground unit,
    burned ground does not, so it goes round or waits). Burning after the unit has passed: the way out is cut behind
    it, and the unit has to be back past that cell before then.

      back_min    minutes to get from the line back to where the unit set out
      leave_min   LEAVE_MARGIN_MIN before the last minute it could leave the line and still pass every cell that
                  burns behind it; None when there is no such cell
      cross_min   when the fire is first across the way in ahead of the unit; absent when it is not
      leave_why   "way" when there is a time to leave by, else "crossed" when the fire is across the way in before
                  the unit gets there, else "clear" """
    if not order:
        return
    burn = np.asarray(burn_step, dtype=float).reshape(shape)
    when = np.where(burn >= 0, burn * dt_min, np.inf)                    # minutes after the fire started
    now = float(order["minute"])
    for u in order["units"]:
        way = u.get("way")
        if u["kind"] != "crew" or not u.get("first_cell") or not way:
            continue
        total = way[0][2]
        cut, crossed = np.inf, np.inf
        for r, c, back in way:
            t = when[r, c]
            if t <= now or not np.isfinite(t):
                continue
            if t <= now + (total - back):                                # burning before the unit gets to it
                crossed = min(crossed, t)
            else:
                cut = min(cut, t - back)
        u["back_min"] = int(np.ceil(total))
        if np.isfinite(crossed):
            u["cross_min"] = int(crossed)
        if np.isfinite(cut):
            u.update(leave_min=int(np.floor(cut - LEAVE_MARGIN_MIN)), leave_why="way")
        else:
            u.update(leave_min=None, leave_why="crossed" if np.isfinite(crossed) else "clear")

def forecast_block(sc) -> dict:
    """If nobody acts and the weather holds: chance that each cell burns within 1, 2, 4 and 8 hours.

    The chance is the share of wind-perturbed forecasts (direction sd 15 degrees, speed sd 20 %) in which
    fire reaches the cell in that time. Travel-time forecasts ignore ember spotting.
    """
    env = FirelineEnv(sc)
    fields = ensemble_arrival(env.sim, FORECAST_MEMBERS, np.random.default_rng(0))
    asset = sc.land.value > 1
    eta = np.where(asset, fields, np.inf).reshape(len(fields), -1).min(axis=1) if asset.any() else np.array([np.inf])
    hit = np.isfinite(eta)
    return {"members": FORECAST_MEMBERS, "hours": list(FORECAST_HOURS),
            "burn_chance_pct": [_ints(np.round(100 * burn_probability(fields, h * 60.0))) for h in FORECAST_HOURS],
            "settlement": {"reached_in_members": int(hit.sum()),
                           "earliest_min": int(eta[hit].min()) if hit.any() else None,
                           "median_min": int(np.median(eta[hit])) if hit.any() else None,
                           "chance_within_pct": [int(round(100 * float((eta <= h * 60.0).mean()))) for h in FORECAST_HOURS]}
            if asset.any() else None}


def run_strategy(sc, key: str, updates=(), order_steps=()) -> dict:
    """One response to one fire, step by step, in the form the interface draws.

    `updates` are things reported from outside, [(step, kind, payload)], applied before the response decides at that
    step, and the planner then plans afresh. `order_steps` asks for the order as it stands at those steps.
    """
    env = FirelineEnv(sc)
    pol = STRATEGIES[key][1]()
    pol.reset(env)
    g = env.grid
    h, w = g.shape
    line_step = np.full((h, w), -1, dtype=int)
    plan_first = np.full((h, w), -1, dtype=int)             # first step at which a cell was in the plan
    burned_cells, at_risk = [int(env.sim.burned.sum())], [int(env.remaining)]
    kinds = {u.uid: ("heli" if u.spec.air else "crew") for u in env.units}
    # Initialise each travel model once, but make reinforcements invisible until their report.
    joining = {payload[0] for _, kind, payload in updates if kind == "join_unit"}
    pending = {u.uid: u for u in env.units if u.uid in joining}
    if pending:
        env.units = [u for u in env.units if u.uid not in pending]
        env.refresh()
    track = [[[u.uid, u.pos[0], u.pos[1], u.load, u.cooldown] for u in env.units]]
    briefings, rng, order = {}, np.random.default_rng(0), None
    last_event = max([e[0] for e in sc.events] + [u[0] for u in updates] + list(order_steps), default=-1)
    wanted, issued = sorted(order_steps), []
    t0 = time.perf_counter()
    while env.sim.step_index < sc.steps:
        if env.sim.step_index > last_event and env.remaining == 0:
            break
        due = [u for u in updates if u[0] == env.sim.step_index]
        if due:
            for _, kind, payload in due:
                if kind == "join_unit":
                    slot, delay = payload
                    u = pending.pop(slot)
                    env.units.append(u)
                    env.hold(slot, delay)
                    track[-1].append([u.uid, u.pos[0], u.pos[1], u.load, u.cooldown])
                elif kind == "line_finished":
                    for point in payload:
                        cell = tuple(point)
                        # A comparison run may already have burned here. Never turn a line into an attack.
                        if not env.sim.burned[cell] and env.sim.treat(cell) == "line":
                            line_step[cell] = env.sim.step_index
                else:
                    env.apply(kind, payload)
            env.refresh()
            if hasattr(pol, "last_plan"):
                pol.last_plan = None                         # plan afresh from the situation as now reported
        before = env.sim.treated.copy()
        if key == "mincut" and order_steps and not env.units:
            # Every unit may have been withdrawn before the next one joins.
            pol.queues, pol.planned, pol.attack_cells = {}, set(), set()
            pol.info = {"line": 0, "attack": 0, "feasible": not env.spreading}
            orders = {}
        else:
            orders = pol.act(env)
        while wanted and key == "mincut" and env.sim.step_index >= max(wanted[0], sc.dispatch_delay):
            issued.append({"for_step": wanted.pop(0), **first_order(env, pol, check_spread=False)})
        if (order is None and key == "mincut" and env.sim.step_index >= sc.dispatch_delay
                and any(getattr(pol, "queues", {}).values())):
            order = first_order(env, pol, check_spread=not order_steps)  # stress-test the desktop preview only
        env.step(orders)
        s = env.sim.step_index
        line_step[env.sim.treated & ~before] = s
        for cell in getattr(pol, "planned", ()) or ():
            if plan_first[cell] < 0:
                plan_first[cell] = s
        burned_cells.append(int(env.sim.burned.sum()))
        at_risk.append(int(env.remaining))
        track.append([[u.uid, u.pos[0], u.pos[1], u.load, u.cooldown] for u in env.units])
        if key != "none" and s % 6 == 0 and env.sim.burned.any():
            sit = situation(env, pol)
            text = reference_briefing(sit, rng)
            prompt = prompt_text(sit)
            briefings[s] = {"text": text, "prompt": prompt, "unsupported_numbers": unsupported_numbers(prompt, text)}
    seconds = time.perf_counter() - t0
    while wanted and key == "mincut":                       # the fire was over before these: the order as it then stood
        issued.append({"for_step": wanted.pop(0), **first_order(env, pol, check_spread=False)})
    m = env.metrics()
    sim = env.sim
    dt = g.dt_min
    burn_step = np.where(np.isfinite(sim.ign), np.floor(np.where(np.isfinite(sim.ign), sim.ign, 0) / dt), -1)
    out_step = np.where(np.isfinite(sim.extinguished_at),
                        np.ceil(np.where(np.isfinite(sim.extinguished_at), sim.extinguished_at, 0) / dt), -1)
    plan_ms = getattr(pol, "plan_ms", []) or []
    for k, v in list(m.items()):
        if isinstance(v, float) and not np.isfinite(v):
            m[k] = None
    return {"key": key, "name": STRATEGIES[key][0], "burn_step": _ints(burn_step), "out_step": _ints(out_step),
            "line_step": _ints(line_step), "plan_step": _ints(plan_first), "burned_ha": [c * g.cell_ha for c in burned_cells],
            "at_risk_ha": [c * g.cell_ha for c in at_risk], "track": track, "unit_kinds": kinds, "metrics": m,
            "contained_step": env.contained_step, "briefings": briefings, "order": order, "orders": issued,
            "run_seconds": round(seconds, 3),
            "plan_ms_mean": round(float(np.mean(plan_ms)), 2) if plan_ms else None,
            "plan_ms_max": round(float(np.max(plan_ms)), 2) if plan_ms else None, "replans": len(plan_ms)}


def dryness_rank(site: str, fuel_moisture: float) -> str:
    """A fuel moisture in words: where it sits among the afternoons on record at the site."""
    _, df, *_ = _site(site)
    hour = df["time"].dt.hour.to_numpy()
    fm = df["fuel_moisture"].to_numpy()[(hour >= 11) & (hour <= 15)]
    drier = int(round(100 * float((fm < fuel_moisture).mean())))       # share of recorded afternoons that were drier
    if drier >= 50:
        return f"wetter than on {min(drier, 99)} % of recorded afternoons here"
    return f"drier than on {min(100 - drier, 99)} % of recorded afternoons here"


def _where(q: RunRequest, sc) -> dict:
    """Where a fire is, for the heading: the named sheet, or the nearest place to a point marked anywhere."""
    if not anywhere(q):
        return {"site": q.site, "site_name": SITE_TEXT[q.site], "weather_start": sc.name.split("-")[3], "place_text": None,
                "weather_site_name": SITE_TEXT[q.site], "weather_km": 0.0, "lat": None, "lon": None}
    text, _ = place_text(q.lat, q.lon)
    ws = district.nearest_site(q.lat, q.lon)
    wr, wc = district.cell_of(SITES[ws]["lat"], SITES[ws]["lon"])
    fr, fc = district.cell_of(q.lat, q.lon)
    return {"site": "district", "site_name": text[:1].upper() + text[1:], "weather_start": sc.name.rsplit("-", 1)[-1],
            "place_text": text, "weather_site_name": SITE_TEXT[ws], "weather_km": round(float(np.hypot(wr - fr, wc - fc)) / 10.0, 1),
            "lat": q.lat, "lon": q.lon}


@lru_cache(maxsize=64)
def _run_cached(payload: str, forecast_stamp: str = "") -> dict:
    q = RunRequest(**json.loads(payload))
    sc, notes = build_scenario(q)
    g = sc.land.grid
    n = len(sc.weather.wind_speed)
    where = _where(q, sc)
    reported = list(q.ignition_cell) if q.ignition_cell else None
    weather_site_id = district.nearest_site(q.lat, q.lon) if anywhere(q) else q.site
    if anywhere(q):
        reported = reported or [int(v) for v in district.sheet(q.lat, q.lon).cell(q.lat, q.lon)]
    out = {"scenario": {"name": sc.name, **where, "condition": q.condition,
                        "condition_text": CONDITION_TEXT[q.condition],
                        "steps": sc.steps, "dt_min": g.dt_min, "cell_m": g.cell_m, "cell_ha": g.cell_ha,
                        "dispatch_delay": sc.dispatch_delay, "ignition": list(sc.ignitions[0]),
                        "station": list(sc.units[0][1]) if sc.units else None, "notes": notes,
                        "residence_steps": 3, "crews": q.crews, "helis": q.helis,
                        "wind_speed": [round(float(v), 2) for v in sc.weather.wind_speed[:sc.steps + 1]],
                        "wind_from": [round(float(v), 1) for v in sc.weather.wind_from[:sc.steps + 1]],
                        "moisture_shift": [round(float(v), 4) for v in sc.weather.moisture_shift[:sc.steps + 1]],
                        "weather_len": n, "observed_weather": q.wind_speed is not None and q.forecast_start is None,
                        "weather_source": "forecast" if q.forecast_start else "observed" if q.wind_speed is not None else "recorded",
                        "forecast": forecast_note(q, weather_site_id) if q.forecast_start else None,
                        "dryness_text": DRYNESS[q.dryness][2] if q.wind_speed is not None and q.forecast_start is None else None,
                        "reported_cell": reported},
           "forecast": forecast_block(sc),
           "runs": [run_strategy(sc, key) for key in STRATEGIES]}
    for r in out["runs"]:                                    # pull-back times, against the fire as it runs with that order
        add_leave(r["order"], r["burn_step"], g.dt_min, g.shape)
    return out


def forecast_note(q: RunRequest, site: str) -> dict:
    """What the screen says about the forecast a run used: when it was fetched, for which point, and how dry."""
    lat, lon = (q.lat, q.lon) if anywhere(q) else (SITES[q.site]["lat"], SITES[q.site]["lon"])
    a = live.at(lat, lon, datetime.fromisoformat(q.forecast_start))
    d = live.load()
    return {"start": a["hour"], "fetched_at": d["fetched_at"], "source": d.get("source", live.SOURCE), "point_km": a["point"]["km"],
            "now": a["now"], "dryness_text": dryness_rank(site, a["now"]["fuel_moisture"]),
            "rain_in_run_mm": round(sum(h["rain_mm"] for h in a["next"]), 1)}


@app.post("/api/run")
def run(q: RunRequest) -> dict:
    d = live.load() if q.forecast_start else None
    return _run_cached(q.model_dump_json(), d["fetched_at"] if d else "")


def _live(lat: float | None, lon: float | None) -> dict:
    if lat is None or lon is None:
        first = next(iter(SITES.values()))
        lat, lon = first["lat"], first["lon"]
    reports = detections.status()
    return {**live.status(), "detections": {"have": reports["have"], "text": reports["text"]},
            "at": live.at(lat, lon)}


@app.get("/api/detections")
def detection_status() -> dict:
    return detections.status()


@app.post("/api/detections/refresh")
def detection_refresh() -> dict:
    return detections.refresh()


@app.get("/api/live")
def live_status(lat: float | None = None, lon: float | None = None) -> dict:
    """Is there a forecast, how old is it, and what does it say for this hour at a place. Never goes online."""
    return _live(lat, lon)


@app.post("/api/live/refresh")
def live_refresh(lat: float | None = None, lon: float | None = None) -> dict:
    """Try to fetch a new forecast. On any failure the stored copy stays and the reason comes back."""
    result = live.refresh()
    return {**_live(lat, lon), "refreshed": result["ok"], "reason": result["reason"]}


@app.get("/api/meta")
def meta() -> dict:
    return {"sites": [{"id": s, "name": SITE_TEXT[s], "lat": v["lat"], "lon": v["lon"], "cover": cover_summary(s)}
                      for s, v in SITES.items()],
            "conditions": [{"id": c, "name": CONDITION_TEXT[c]} for c in REAL_CONDITIONS],
            "stations": [{"id": s, "name": STATION_TEXT[s]} for s in STATIONS],
            "ignitions": [{"id": s, "name": IGNITION_TEXT[s]} for s in IGNITIONS],
            "strategies": [{"id": k, "name": v[0]} for k, v in STRATEGIES.items()],
            "cover_names": list(COVER_NAMES), "risk_map": risklink.have_risk_map(),
            "dryness": [{"id": k, "name": v[0]} for k, v in DRYNESS.items()], "copilot": copilot.configured(),
            "district": district.have(),
            "copilot_model": copilot.MODEL,
            "defaults": RunRequest().model_dump()}


@lru_cache(maxsize=None)
def _site_layers(site: str) -> dict:
    land = _site(site)[0]
    cover = load_terrain(site)["cover"]
    out = {"site": site, "name": SITE_TEXT[site], "rows": land.grid.rows, "cols": land.grid.cols,
           "elevation": _ints(np.round(land.elevation)), "cover": _ints(np.argmax(cover, axis=0)),
           "density": [round(float(v), 2) for v in land.density.ravel()],
           "built": [round(float(v), 2) for v in cover[4].ravel()], "burnable": _ints(land.burnable),
           "water": _ints(~land.passable), "stations": {k: list(v) for k, v in site_stations(site, "all_years").items()}
           if risklink.have_risk_map() else {"built": list(_site(site)[5])}}
    if land.road is not None:
        out["road"] = _ints(land.road)                          # drawn on the map; ground crews are faster along it
    if risklink.have_risk_map():
        out["risk_per_1000_days"] =[round(float(v) * 1000, 3) for v in risklink.site_risk(site, "all_years").ravel()]
        out["recorded_fires"] = [list(f) for f in risklink.recorded_fires(site, 2017, 2024)]
    return out


@app.get("/api/site/{site}")
def site_layers(site: str) -> dict:
    if site not in SITES:
        raise HTTPException(404, "unknown site")
    return _site_layers(site)


@lru_cache(maxsize=32)
def _sheet_layers(r0: int, c0: int, lat: float, lon: float) -> dict:
    sh = district.sheet(lat, lon)
    land, d = sh.land, district.load()
    cover = d["cover_pct"][:, sh.r0:sh.r0 + land.grid.rows, sh.c0:sh.c0 + land.grid.cols]
    text, _ = place_text(*sh.latlon(land.grid.rows / 2 - 0.5, land.grid.cols / 2 - 0.5))
    return {"site": "district", "name": text[:1].upper() + text[1:], "rows": land.grid.rows, "cols": land.grid.cols,
            "elevation": _ints(np.round(land.elevation)), "cover": _ints(np.argmax(cover, axis=0)),
            "density": [round(float(v), 2) for v in land.density.ravel()],
            "built": [round(float(v) / 100.0, 2) for v in cover[4].ravel()], "burnable": _ints(land.burnable),
            "water": _ints(~land.passable), "stations": {"built": list(default_station(land))},
            "road": _ints(sh.road), "places": [{"name": p["name"], "kind": p["kind"], "row": p["row"], "col": p["col"]}
                                               for p in sh.places if p["name"]],
            "r0": sh.r0, "c0": sh.c0, "weather_site": sh.weather_site}


@app.get("/api/sheet")
def sheet_layers(lat: float, lon: float) -> dict:
    """The working sheet around a point anywhere in the region, in the same form as /api/site."""
    if not district.have():
        raise HTTPException(404, "The region is not stored on this machine. Run scripts/fetch_district_data.py once.")
    if not district.inside(lat, lon):
        raise HTTPException(422, "That point is outside the region we hold.")
    r0, c0 = district.sheet_origin(lat, lon)
    return _sheet_layers(r0, c0, *district.latlon_of(r0 + 31.5, c0 + 31.5))


OVERVIEW = 5            # district cells per overview cell: 500 m
TOWN_SHORT = {"Udhagamandalam": "Ooty"}      # on the small map only: the name most people use, and it fits


@lru_cache(maxsize=1)
def _district() -> dict:
    d = district.load()
    rows, cols = district.shape()
    k = OVERVIEW
    R, C = rows // k, cols // k

    def blocks(a):
        return a[:R * k, :C * k].reshape(R, k, C, k)

    cover = np.stack([blocks(layer.astype(float)).mean(axis=(1, 3)) for layer in d["cover_pct"]])
    road = blocks(d["road"]).max(axis=(1, 3)) if "road" in d else np.zeros((R, C), int)
    boxes = {}
    for s in SITES:
        r0, c0 = district.sheet_origin(SITES[s]["lat"], SITES[s]["lon"])
        boxes[s] = {"name": SITE_TEXT[s], "row": r0 / k, "col": c0 / k, "size": 64 / k}
    corner = {"nw": district.latlon_of(-0.5, -0.5), "ne": district.latlon_of(-0.5, cols - 0.5),
              "sw": district.latlon_of(rows - 0.5, -0.5), "se": district.latlon_of(rows - 0.5, cols - 0.5)}
    return {"rows": R, "cols": C, "cell_km": k / 10.0, "sheet_cells": 64 / k, "bounds": district.bounds(),
            "corners": {name: [round(v, 6) for v in ll] for name, ll in corner.items()},
            "elevation": _ints(np.round(blocks(d["elevation"].astype(float)).mean(axis=(1, 3)))),
            "cover": _ints(np.argmax(cover, axis=0)), "built": [round(float(v) / 100.0, 2) for v in cover[4].ravel()],
            "main_road": _ints(road == 3),
            "towns": [{"name": TOWN_SHORT.get(p["name"], p["name"]), "row": p["row"] / k, "col": p["col"] / k}
                      for p in d["places"] if p["kind"] in ("city", "town")],
            "sites": boxes, "places": len(d["places"])}


@app.get("/api/district")
def district_overview() -> dict:
    """The whole region at 500 m, for the map a fire is first marked on."""
    if not district.have():
        raise HTTPException(404, "The region is not stored on this machine. Run scripts/fetch_district_data.py once.")
    return _district()


@lru_cache(maxsize=None)
def _region() -> dict:
    from .region import load_layers
    from .risk import clean_fires, fire_days
    import pandas as pd
    L = load_layers()
    risk, meta_ = risklink.load_risk_map("all_years")
    rows, cols = meta_["rows"], meta_["cols"]
    parts = [clean_fires(s)[0] for s in ("modis", "viirs") if (ROOT / "data" / "real" / f"fires_{s}.csv").exists()]
    fd = fire_days(pd.concat(parts, ignore_index=True), L)
    count = np.bincount(fd["cell"].to_numpy(), minlength=rows * cols)
    boxes = {}
    for s in SITES:
        sm = load_terrain(s)["meta"]
        c0 = (sm["origin_xy"][0] - meta_["origin_xy"][0]) / meta_["cell_m"]
        r0 = (meta_["origin_xy"][1] - sm["origin_xy"][1]) / meta_["cell_m"]
        boxes[s] = {"name": SITE_TEXT[s], "row": round(r0, 2), "col": round(c0, 2), "size": 6.4}
    return {"rows": rows, "cols": cols, "cell_km": meta_["cell_m"] / 1000.0, "sensors": meta_.get("sensors", []),
            "risk_per_1000_days": [round(float(v) * 1000, 3) for v in risk.ravel()],
            "elevation": _ints(np.round(L["elevation"])), "fire_days": _ints(count), "sites": boxes}


@app.get("/api/region")
def region() -> dict:
    if not risklink.have_risk_map():
        raise HTTPException(404, "run scripts/build_risk_model.py first")
    return _region()


def _blackout_dir() -> Path:
    return Path(os.getenv("FIRELINE_BLACKOUT_DIR") or ROOT / "outputs" / "blackout")


_blackout_lock = Lock()
_blackout_result: dict[str, bytes] = {}
_trial_calibration = None
_trial_lock = Lock()


class TrialRequest(BaseModel):
    model_config = {"extra": "forbid"}
    site: Literal["masinagudi", "ooty", "coonoor", "mukurthi", "hills"] = "masinagudi"
    seed: StrictInt = Field(3107, ge=0, le=9999)
    turn: Literal[0, 90, 180] = 90
    outage: Literal["none", "partial", "thermal", "total"] = "partial"
    factor: Literal[1, 2, 4] = 1
    method: Literal["edge", "terrain"] = "edge"


@app.get("/api/trial/evidence")
def trial_evidence() -> dict:
    """Fixed CAL01 comparisons. The active practice run never changes these figures."""
    base = ROOT / "data" / "results"
    return {key: json.loads((base / f"{name}.json").read_text(encoding="utf-8"))["primary"]
            for key, name in (("edge", "trials"), ("terrain", "terrain_trials"))}


@app.post("/api/trial")
def live_trial(req: TrialRequest):
    from .trials import run_trial
    if not _trial_lock.acquire(blocking=False):
        raise HTTPException(409, "A trial is running. Wait for it to finish before starting another.")
    try:
        return run_trial(**req.model_dump(), calibration=_trial_calibration)
    finally:
        _trial_lock.release()


def _blackout_file(name: str) -> bytes:
    # Never expose an incomplete run or mix checkpoint files from two experiments.
    snapshot = _blackout_result
    return snapshot[name] if snapshot else (_blackout_dir() / name).read_bytes()


def _process_blackout(body: bytes):
    from .blackout_run import run
    from .trials import Calibration
    calibration = None

    def keep_fit(models, resources, sources):
        nonlocal calibration
        calibration = Calibration(models, resources, sources)

    with TemporaryDirectory(prefix="fireline-bonus-") as folder:
        path = Path(folder)
        archive = path / "release.zip"
        archive.write_bytes(body)
        output = path / "results"
        try:
            run(archive, output, on_fit=keep_fit)
        except (zipfile.BadZipFile, ValueError, KeyError, TypeError, IndexError,
                RuntimeError, AttributeError, OverflowError, EOFError) as exc:
            raise HTTPException(422, "Use the original Blackout wind-shift ZIP with all participant tables.") from exc
        return {f.name: f.read_bytes() for f in output.iterdir() if f.is_file()}, calibration


@app.post("/api/blackout/run")
async def run_blackout(request: Request):
    """Run locally. A completed replay is held in memory until replaced or the desk exits."""
    global _blackout_result, _trial_calibration
    if request.headers.get("content-type") != "application/zip":
        raise HTTPException(415, "Choose the Blackout ZIP.")
    if not _blackout_lock.acquire(blocking=False):
        raise HTTPException(409, "Another replay is running. Refresh when it finishes.")
    try:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 8_000_000:
                raise HTTPException(413, "The participant ZIP must be under 8 MB.")
            data.extend(chunk)
        _blackout_result, _trial_calibration = await run_in_threadpool(_process_blackout, bytes(data))
        return blackout_index()
    finally:
        _blackout_lock.release()


@app.get("/api/blackout/export")
def download_blackout() -> Response:
    try:
        body = _blackout_file("Fireline-Blackout.zip")
    except (KeyError, OSError) as exc:
        raise HTTPException(404, "Run the challenge to generate an export.") from exc
    return Response(body, media_type="application/zip", headers={"Cache-Control": "no-store",
                    "Content-Disposition": 'attachment; filename="Fireline-Blackout.zip"'})


@app.get("/api/blackout")
def blackout_index() -> dict:
    """Expose only the local derived replay. The input ZIP and truth are never served."""
    try:
        result = json.loads(_blackout_file("index.json"))
        result["exportable"] = bool(_blackout_result) or (_blackout_dir() / "Fireline-Blackout.zip").is_file()
    except (OSError, ValueError):
        result = {"ready": False, "scenarios": [], "cutoffs": []}
    # A cached replay or export alone cannot run a fitted trial.
    result["trial_mode"] = "CAL01" if _trial_calibration is not None else "practice"
    return result


@app.get("/api/blackout/{scenario}/{step}")
def blackout_checkpoint(scenario: str, step: int) -> Response:
    if scenario not in ("CAL01", "BLIND01", "BLIND02") or step not in (18, 30, 42, 54, 66):
        raise HTTPException(404, "Unknown checkpoint.")
    try:
        body = _blackout_file(f"{scenario}-{step}.json")
    except OSError as exc:
        raise HTTPException(404, "Replay unavailable. Run the Blackout script locally.") from exc
    return Response(body, media_type="application/json", headers={"Cache-Control": "no-store"})


@app.get("/api/bulletin")
def daily_bulletin() -> dict:
    """Read a local two-day risk ranking. Never fetches weather or changes a plan."""
    from .bulletin import bulletin
    try:
        return bulletin()
    except FileNotFoundError as exc:
        raise HTTPException(503, "The local risk model or its regional data is missing.") from exc


class CopilotRequest(BaseModel):
    prompt: str = Field(..., min_length=20, max_length=4000)
    language: str = "en"


@app.post("/api/copilot")
def copilot_rewrite(q: CopilotRequest) -> dict:
    """Online extra. Sends the incident state (simulator output only) to a hosted model and checks the answer."""
    return copilot.rewrite(q.prompt, q.language)


@app.get("/api/evidence")
def evidence() -> dict:
    path = ROOT / "data" / "results" / "evidence.json"
    if not path.exists():
        raise HTTPException(404, "run scripts/build_evidence.py first")
    result = json.loads(path.read_text(encoding="utf-8"))
    for name in ("coordination", "gap", "district", "calibration", "robust", "bulletin_timing"):
        extra = path.with_name(name + ".json")
        if extra.is_file():
            result[name] = json.loads(extra.read_text(encoding="utf-8"))
    return result


# ---- incidents: the record, and the plan re-made from it ---------------------------------------------------
# ASSUMPTIONS for a unit whose home is off the working sheet: a crew drives 1.4 times the straight distance
# at 30 km/h on hill roads; a helicopter flies straight at 150 km/h. Both then enter at the nearest edge.
CREW_ROAD_KMH, ROAD_DETOUR, HELI_KMH = 30.0, 1.4, 150.0
SITUATION_KINDS = ("wind", "unit_delayed", "unit_lost", "fire_seen", *incidents.FIELD_REPORTS)
_STORE: incidents.Store | None = None
_VIEWS: dict = {}


def store() -> incidents.Store:
    global _STORE
    if _STORE is None:
        _STORE = incidents.Store()
        _STORE.seed_example_roster()
    return _STORE


def _refuse(e: incidents.Refused):
    return HTTPException(404 if "no such" in str(e) else 422, str(e))


def _sheet_origin(q: RunRequest) -> tuple[int, int] | None:
    if not district.have():
        return None
    lat, lon = (q.lat, q.lon) if anywhere(q) else (SITES[q.site]["lat"], SITES[q.site]["lon"])
    return district.sheet_origin(lat, lon)


def unit_start(land, origin, kind: str, lat: float, lon: float) -> tuple[tuple[int, int], float]:
    """Where a unit comes onto the sheet, and how many minutes it needs to get that far from its home."""
    g = land.grid
    if origin is None:
        return default_station(land), 0.0
    R, C = district.cell_of(lat, lon)
    r, c = R - origin[0], C - origin[1]
    rr, cc = min(max(r, 0), g.rows - 1), min(max(c, 0), g.cols - 1)
    km = float(np.hypot(r - rr, c - cc)) * g.cell_m / 1000.0
    ok = np.argwhere(land.passable)
    k = ok[np.abs(ok - np.array([rr, cc])).max(axis=1).argmin()] if len(ok) else (rr, cc)
    minutes = km * ROAD_DETOUR / CREW_ROAD_KMH * 60.0 if kind == "crew" else km / HELI_KMH * 60.0
    return (int(k[0]), int(k[1])), minutes


def incident_scenario(inc: dict):
    """The fire as the record describes it: the facts fixed when the incident was opened, then every report since."""
    opened = inc["events"][0]["payload"]
    q = RunRequest(**{**inc["request"], "forecast_start": None, "wind_speed": None, "wind_from": None,
                      "ignition_cell": opened["ignition"]})
    sc, _ = build_scenario(q)
    land, steps = sc.land, sc.steps
    weather = Weather(np.array(opened["wind_speed"], float), np.array(opened["wind_from"], float),
                      np.array(opened["moisture_shift"], float))
    origin = _sheet_origin(q)
    units, updates, notes, arrive = [], [], [], {}

    def report_step(event):
        return min(int(round(event["at_min"] / land.grid.dt_min)), steps - 1)

    joined = {e["payload"]["slot"]: report_step(e) for e in inc["events"] if e["kind"] == "unit_joined"}
    holds = {}
    for u in inc["units"]:
        cell, minutes = unit_start(land, origin, u["kind"], u["lat"], u["lon"])
        units.append((HELI if u["kind"] == "heli" else CREW, cell))
        travel = int(np.ceil(minutes / land.grid.dt_min - 1e-9))
        slot = u["slot"]
        start = joined.get(slot, 0)
        arrival = max(sc.dispatch_delay, start) + travel
        arrive[slot] = arrival * land.grid.dt_min if travel else None
        holds[slot] = arrival - start if travel else 0
        if travel and slot not in joined:
            updates.append((0, "hold_unit", (slot, holds[slot])))
    names = {u["slot"]: u["name"] for u in inc["units"]}
    order_steps = [0]
    for ev in inc["events"][1:]:
        step = report_step(ev)
        p, text = ev["payload"], ev["payload"].get("text", "")
        if ev["kind"] == "wind":
            weather = weather.with_change(step, speed=p["speed"], from_deg=p["from"])
            notes.append({"step": step, "kind": "wind", "text": f"Wind reported {p['speed']:.1f} m/s from the {compass(p['from'])}"})
        elif ev["kind"] == "unit_joined":
            updates.append((step, "join_unit", (p["slot"], holds[p["slot"]])))
            notes.append({"step": step, "kind": "unit", "text": f"{names[p['slot']]} joined"})
        elif ev["kind"] == "line_finished":
            updates.append((step, "line_finished", p["cells"]))
            notes.append({"step": step, "kind": "note", "text": f"{len(p['cells']) * land.grid.cell_m:g} m of line finished"})
        elif ev["kind"] == "unit_delayed":
            updates.append((step, "hold_unit", (p["slot"], int(np.ceil(p["minutes"] / land.grid.dt_min)))))
            notes.append({"step": step, "kind": "unit", "text": f"{names[p['slot']]} is delayed by {p['minutes']} minutes"})
        elif ev["kind"] == "unit_lost":
            updates.append((step, "lose_unit", p["slot"]))
            notes.append({"step": step, "kind": "unit", "text": f"{names[p['slot']]} is withdrawn"})
        elif ev["kind"] == "fire_seen":
            updates.append((step, "ignite", tuple(p["cell"])))
            notes.append({"step": step, "kind": "fire", "text": "Fire reported here", "cell": list(p["cell"])})
        elif ev["kind"] == "closed":
            notes.append({"step": step, "kind": "note", "text": "Incident closed"})
        else:
            notes.append({"step": step, "kind": "note", "text": text if len(text) <= 40 else text[:38].rstrip() + "…"})
        if ev["kind"] in SITUATION_KINDS:
            order_steps.append(step)
    sc = replace(sc, name=f"incident-{inc['id']}", weather=weather, units=units, events=[],
                 ignitions=[tuple(opened["ignition"])])
    return sc, updates, notes, order_steps, names, arrive


NAMED = re.compile(r"\b(Crew|Helicopter) (\d+)\b")


def _clock(minutes: float) -> str:
    """Minutes after the first report, as the screen writes them: "50 min", "3 h 10 min"."""
    m = int(round(minutes))
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"


def _named(text: str, names: dict) -> str:
    """Put the roster's names where the planner wrote "Crew 3"."""
    return NAMED.sub(lambda m: names.get(int(m.group(2)) - 1, m.group(0)), text)


def _task(unit: dict) -> str:
    line = sum(1 for j in unit["jobs"] if j[2] == "line")
    attack = len(unit["jobs"]) - line
    parts = ([f"build {line} {'cell' if line == 1 else 'cells'} of line"] if line else []) + \
            ([f"put out {attack} burning {'edge' if attack == 1 else 'edges'}"] if attack else [])
    return " and ".join(parts) if parts else "stand by"


def order_changes(before: dict | None, after: dict) -> dict:
    """What an officer needs to hear when the order is re-made: who does something different, and what it costs."""
    if before is None:
        return {"lines": [], "first": True}
    old, lines = {u["name"]: u for u in before["units"]}, []
    for u in after["units"]:
        was = old.pop(u["name"], None)
        now, start = _task(u), u.get("start_min")
        if was is None:
            lines.append(f"{u['name']} joins: {now}.")
            continue
        then = _task(was)
        moved = (max(abs(u["first_cell"][0] - was["first_cell"][0]), abs(u["first_cell"][1] - was["first_cell"][1])) * 100
                 if u.get("first_cell") and was.get("first_cell") else 0)
        if now != then or moved >= 300:
            where = f", {moved} m from where it was sent before" if moved >= 300 else ""
            when = f", on task at {_clock(start)}" if start is not None else ""
            lines.append(f"{u['name']}: {now}{where}{when} (was: {then}).")
        elif start is not None and was.get("start_min") is not None and start - was["start_min"] >= 20:
            lines.append(f"{u['name']}: same task, {start - was['start_min']} min later, on task at {_clock(start)}.")
        leave, left_before = u.get("leave_min"), was.get("leave_min")
        if leave is not None and left_before is None and was.get("leave_why") == "clear":
            lines.append(f"{u['name']}: the fire is now expected across its way out. It must leave its line by {_clock(leave)}.")
        elif leave is not None and left_before is not None and left_before - leave >= 20:
            lines.append(f"{u['name']}: must now leave its line by {_clock(leave)}, {left_before - leave} min sooner than ordered before.")
    for name in old:
        lines.append(f"{name} is no longer on this incident.")
    a, b = before["expect"], after["expect"]
    if abs(b["final_ha"] - a["final_ha"]) >= 1:
        lines.append(f"Expected area burned is now {b['final_ha']:.0f} ha (was {a['final_ha']:.0f} ha).")
    if a["contained"] != b["contained"]:
        lines.append("The fire is now expected to be contained." if b["contained"] else
                     "The fire is no longer expected to be contained within 16 hours.")
    elif b["contained"] and abs((b["containment_min"] or 0) - (a["containment_min"] or 0)) >= 30:
        lines.append(f"Containment is now expected at {_clock(b['containment_min'])} (was {_clock(a['containment_min'])}).")
    if not lines:
        lines.append("The order stands. Nothing a unit is doing changes.")
    return {"lines": lines, "first": False, "line_cells": [before["line_cells"], after["line_cells"]],
            "final_ha": [a["final_ha"], b["final_ha"]]}


def _plan(inc: dict) -> dict:
    """Run the record forward: the three responses on the fire as reported, and the order at every report."""
    key = (str(store().path), inc["id"], len(inc["events"]))
    if key in _VIEWS:
        return _VIEWS[key]
    sc, updates, notes, order_steps, names, arrive = incident_scenario(inc)
    g = sc.land.grid
    runs = [run_strategy(sc, k, updates, order_steps if k == "mincut" else ()) for k in STRATEGIES]
    expect = {"final_ha": runs[2]["metrics"]["final_ha"], "contained": bool(runs[2]["metrics"]["contained"]),
              "containment_min": runs[2]["metrics"]["containment_min"], "nobody_acts_ha": runs[0]["metrics"]["final_ha"]}
    orders = []
    for o in runs[2]["orders"]:
        add_leave(o, runs[2]["burn_step"], g.dt_min, g.shape)
        for u in o["units"]:
            u["name"] = names.get(u["uid"], u["name"])
        orders.append({k: (_named(v, names) if k == "text" else v) for k, v in o.items() if k not in ("situation", "prompt")}
                      | {"prompt": o["prompt"], "expect": expect})
    opened = inc["events"][0]["payload"]
    now_step = min(int(round(inc["at_min"] / g.dt_min)), sc.steps)
    lost = {e["payload"]["slot"] for e in inc["events"] if e["kind"] == "unit_lost"}
    track = runs[2]["track"][min(now_step, len(runs[2]["track"]) - 1)]
    current = orders[-1] if orders else None
    roster = []
    for u in inc["units"]:
        slot = u["slot"]
        here = next((t for t in track if t[0] == slot), None)
        delayed = max([0] + [e["at_min"] + e["payload"]["minutes"] for e in inc["events"]
                             if e["kind"] == "unit_delayed" and e["payload"]["slot"] == slot])
        held_until = max(arrive[slot] or 0, delayed)
        job = next((x for x in (current["units"] if current else []) if x["uid"] == slot), None)
        status = ("withdrawn" if slot in lost
                  else f"delayed, free at {_clock(delayed)}" if delayed > inc["at_min"] and delayed >= (arrive[slot] or 0)
                  else f"on its way, arrives at {_clock(held_until)}" if held_until > inc["at_min"]
                  else _task(job) if job and job["jobs"] else "standing by")
        roster.append({"slot": slot, "unit_id": u["unit_id"], "name": u["name"], "kind": u["kind"], "home_name": u["home_name"],
                       "cell": [int(here[1]), int(here[2])] if here else None, "status": status,
                       "free_at_min": None if slot in lost else max(held_until, 0) if held_until > inc["at_min"] else inc["at_min"]})
    scenario = {"name": sc.name, **opened["place"], "condition": inc["request"]["condition"],
                "condition_text": CONDITION_TEXT[inc["request"]["condition"]],
                "steps": sc.steps, "dt_min": g.dt_min, "cell_m": g.cell_m, "cell_ha": g.cell_ha,
                "dispatch_delay": sc.dispatch_delay, "ignition": list(sc.ignitions[0]), "station": None, "notes": notes,
                "residence_steps": 3, "crews": sum(u["kind"] == "crew" for u in inc["units"]),
                "helis": sum(u["kind"] == "heli" for u in inc["units"]),
                "wind_speed": [round(float(v), 2) for v in sc.weather.wind_speed[:sc.steps + 1]],
                "wind_from": [round(float(v), 1) for v in sc.weather.wind_from[:sc.steps + 1]],
                "moisture_shift": [round(float(v), 4) for v in sc.weather.moisture_shift[:sc.steps + 1]],
                "weather_len": len(sc.weather.wind_speed), "observed_weather": opened["weather_source"] == "observed",
                "weather_source": opened["weather_source"], "forecast": opened.get("forecast"),
                "dryness_text": opened.get("dryness_text"), "reported_cell": opened["ignition"],
                "unit_names": {str(k): v for k, v in names.items()}}
    for r in runs:
        r.pop("orders", None)
    out = {"scenario": scenario, "forecast": forecast_block(sc), "runs": runs, "orders": orders, "roster": roster,
           "now_step": now_step, "expect": expect}
    if len(_VIEWS) > 16:
        _VIEWS.clear()
    _VIEWS[key] = out
    return out


def _view(incident_id: int) -> dict:
    try:
        inc = store().incident(incident_id)
    except incidents.Refused as e:
        raise _refuse(e) from None
    plan = _plan(inc)
    return {"incident": {k: inc[k] for k in ("id", "name", "opened_at", "closed", "closed_at_min", "at_min", "events", "orders", "units")},
            "request": inc["request"], "plan": {k: plan[k] for k in ("scenario", "forecast", "runs", "roster", "now_step", "expect")}}


def _issue(incident_id: int, event_id: int) -> None:
    """Re-plan from the record as it now stands, and write the order and what changed into the record."""
    inc = store().incident(incident_id)
    order = _plan(inc)["orders"][-1]
    before = inc["orders"][-1]["body"] if inc["orders"] else None
    store().add_order(incident_id, event_id, inc["at_min"], order, order_changes(before, order))


class NewUnit(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    kind: str = "crew"
    home_name: str = Field("", max_length=60)
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)


def _roster() -> dict:
    units = store().roster()
    return {"units": units, "example": any(u["example"] for u in units),
            "assumptions": f"A crew whose home is off the map sheet drives {ROAD_DETOUR:g} times the straight distance at "
                           f"{CREW_ROAD_KMH:g} km/h; a helicopter flies straight at {HELI_KMH:g} km/h."}


@app.get("/api/roster")
def roster() -> dict:
    """Every unit, and the open incident it is committed to."""
    return _roster()


@app.post("/api/roster")
def roster_add(u: NewUnit) -> dict:
    if district.have() and not district.inside(u.lat, u.lon):
        raise HTTPException(422, "That home position is outside the region we hold.")
    home = u.home_name or (place_text(u.lat, u.lon)[0] if district.have() else "")
    try:
        store().add_unit(u.name, u.kind, home, u.lat, u.lon)
    except incidents.Refused as e:
        raise _refuse(e) from None
    return _roster()


@app.post("/api/roster/{unit_id}/retire")
def roster_retire(unit_id: int) -> dict:
    try:
        store().retire_unit(unit_id)
    except incidents.Refused as e:
        raise _refuse(e) from None
    return _roster()


class OpenIncident(BaseModel):
    name: str = Field("", max_length=120)
    request: RunRequest
    unit_ids: list[int] = Field(default_factory=list, max_length=12)


@app.get("/api/incidents")
def incident_list() -> dict:
    return {"incidents": store().incidents()}


@app.post("/api/incidents")
def incident_open(body: OpenIncident) -> dict:
    """Open an incident: fix where the fire is and the weather as known now, commit the units, issue the first order."""
    q = body.request.model_copy(update={"wind_shift_hour": 0, "lose_crew_hour": 0, "second_fire_hour": 0, "second_fire_cell": None})
    sc, _ = build_scenario(q)
    where = _where(q, sc)
    source = "forecast" if q.forecast_start else "observed" if q.wind_speed is not None else "recorded"
    site = district.nearest_site(q.lat, q.lon) if anywhere(q) else q.site
    opened = {"ignition": [int(v) for v in sc.ignitions[0]], "place": where, "weather_source": source,
              "wind_speed": [round(float(v), 3) for v in sc.weather.wind_speed],
              "wind_from": [round(float(v), 2) for v in sc.weather.wind_from],
              "moisture_shift": [round(float(v), 5) for v in sc.weather.moisture_shift],
              "forecast": forecast_note(q, site) if q.forecast_start else None,
              "dryness_text": DRYNESS[q.dryness][2] if source == "observed" else None}
    name = body.name.strip() or (f"Fire {where['place_text']}" if where["place_text"] else f"{where['site_name']} fire")
    try:
        iid = store().open_incident(name, q.model_dump(), body.unit_ids, opened)
    except incidents.Refused as e:
        raise _refuse(e) from None
    _issue(iid, store().incident(iid)["events"][0]["id"])
    return _view(iid)


@app.get("/api/incidents/{incident_id}")
def incident_get(incident_id: int) -> dict:
    return _view(incident_id)


class Report(BaseModel):
    kind: str
    at_min: int = Field(..., ge=0, le=960)
    slot: int | None = None
    unit_id: StrictInt | None = None
    cells: list[tuple[StrictInt, StrictInt]] | None = Field(None, max_length=4096)
    minutes: int | None = None
    speed: float | None = None
    wind_from: float | None = None
    cell: tuple[int, int] | None = None
    text: str = Field("", max_length=500)


@app.post("/api/incidents/{incident_id}/reports")
def incident_report(incident_id: int, r: Report) -> dict:
    """Enter what the field reports. A report that changes the situation re-makes the order and records what changed."""
    if r.kind == "closed":
        raise HTTPException(422, "Close the incident with the close action.")
    payload = {"text": r.text, "slot": r.slot, "minutes": r.minutes, "speed": r.speed, "from": r.wind_from,
               "cell": list(r.cell) if r.cell else None, "cells": r.cells, "unit_id": r.unit_id}
    try:
        inc = store().incident(incident_id)
        if r.kind == "line_finished":
            cells = incidents.line_cells(r.cells)
            sc = incident_scenario(inc)[0]
            burned = _plan(inc)["runs"][2]["burn_step"]
            step = min(int(round(r.at_min / sc.land.grid.dt_min)), sc.steps - 1)
            fires = {tuple(e["payload"]["cell"]) for e in inc["events"] if e["kind"] == "fire_seen"}
            fires.update(sc.ignitions)
            for row, col in cells:
                if not sc.land.burnable[row, col]:
                    raise incidents.Refused("Mark the finished line on burnable ground.")
                if (row, col) in fires or 0 <= burned[row * sc.land.grid.cols + col] < step:
                    raise incidents.Refused("The line crosses ground already marked as burned. Check the time and map.")
        if r.kind == "fire_seen" and r.cell:
            land = incident_scenario(inc)[0].land
            if not (0 <= r.cell[0] < land.grid.rows and 0 <= r.cell[1] < land.grid.cols) or not land.burnable[tuple(r.cell)]:
                raise incidents.Refused("Nothing at that point can burn. Mark the fire on ground that can.")
        event_id = store().add_event(incident_id, r.kind, r.at_min, {k: v for k, v in payload.items() if v is not None})
    except incidents.Refused as e:
        raise _refuse(e) from None
    if r.kind in SITUATION_KINDS:
        _issue(incident_id, event_id)
    return _view(incident_id)


class Close(BaseModel):
    at_min: int = Field(..., ge=0, le=960)
    text: str = Field("", max_length=500)


@app.post("/api/incidents/{incident_id}/close")
def incident_close(incident_id: int, c: Close) -> dict:
    """Close the incident. Its units are free again; the record stays."""
    try:
        store().add_event(incident_id, "closed", c.at_min, {"text": c.text})
    except incidents.Refused as e:
        raise _refuse(e) from None
    return _view(incident_id)


def _for_export(incident_id: int, n: int | None):
    """The record, the plan re-made from it, the ground, and which order is meant (default: the latest)."""
    try:
        inc = store().incident(incident_id)
    except incidents.Refused as e:
        raise _refuse(e) from None
    n = len(inc["orders"]) if n is None else n
    if not 1 <= n <= len(inc["orders"]):
        raise HTTPException(404, f"This incident has {len(inc['orders'])} orders.")
    q = RunRequest(**inc["request"])
    origin = _sheet_origin(q)
    if anywhere(q):
        layers = _sheet_layers(*origin, *district.latlon_of(origin[0] + 31.5, origin[1] + 31.5))
    else:
        layers = _site_layers(q.site)
    return inc, n, _plan(inc), layers, origin


def _file(body, media: str, name: str, inline: bool = False) -> Response:
    return Response(body, media_type=media, headers={"Content-Disposition": f"{'inline' if inline else 'attachment'}; filename=\"{name}\""})


@app.get("/api/incidents/{incident_id}/order.txt")
def incident_order_text(incident_id: int, n: int | None = None) -> Response:
    """An order as plain text, to read out or paste into a message."""
    inc, n, *_ = _for_export(incident_id, n)
    return _file(exports.order_text(inc, n), "text/plain; charset=utf-8", f"incident-{incident_id}-order-{n}.txt", inline=True)


@app.get("/api/incidents/{incident_id}/order.pdf")
def incident_order_pdf(incident_id: int, n: int | None = None) -> Response:
    """An order on one A4 page with its map."""
    inc, n, plan, layers, _ = _for_export(incident_id, n)
    pdf = exports.order_pdf(inc, n, layers, plan["runs"][2], plan["scenario"]["ignition"])
    return _file(pdf, "application/pdf", f"incident-{incident_id}-order-{n}.pdf", inline=True)


def _lines(incident_id: int, n: int | None, make):
    inc, n, plan, _, origin = _for_export(incident_id, n)
    if origin is None:
        raise HTTPException(404, "Positions need the region store. Run scripts/fetch_district_data.py once.")
    to_latlon = lambda row, col: district.latlon_of(origin[0] + row - 0.5, origin[1] + col - 0.5)   # noqa: E731
    return n, make(inc, n, plan["runs"][2], plan["scenario"]["ignition"], to_latlon)


@app.get("/api/incidents/{incident_id}/lines.geojson")
def incident_geojson(incident_id: int, n: int | None = None) -> Response:
    """The fire edge when the order was given and the line each unit is to build, for any map tool."""
    n, body = _lines(incident_id, n, exports.geojson)
    return _file(body, "application/geo+json", f"incident-{incident_id}-order-{n}.geojson")


@app.get("/api/incidents/{incident_id}/lines.kml")
def incident_kml(incident_id: int, n: int | None = None) -> Response:
    n, body = _lines(incident_id, n, exports.kml)
    return _file(body, "application/vnd.google-earth.kml+xml", f"incident-{incident_id}-order-{n}.kml")


def simulated_summary(inc: dict, plan: dict) -> str:
    """Send only simulated measurements and event categories, never free text or identifiers."""
    none, _, ours = plan["runs"]
    m = ours["metrics"]
    events = ", ".join(f"{e['kind']} at {e['at_min']} min" for e in inc["events"]
                       if e["kind"] in SITUATION_KINDS)
    return (f"Simulated exercise closed after {inc['closed_at_min']} min. "
            f"{len(inc['orders'])} orders. Changes reported: {events or 'none'}. "
            f"Simulated final burned area with no response {none['metrics']['final_ha']:g} ha, "
            f"with the plan {m['final_ha']:g} ha. {m['actions']} actions. "
            f"Unit travel {m['travel_km']:.1f} km.")


@app.post("/api/incidents/{incident_id}/summary")
def incident_summary(incident_id: int, language: str = "en") -> dict:
    try:
        inc = store().incident(incident_id)
    except incidents.Refused as e:
        raise _refuse(e) from None
    if not inc["closed"]:
        raise HTTPException(409, "Close this exercise before requesting a summary.")
    return copilot.rewrite(simulated_summary(inc, _plan(inc)), language, report=True)


@app.get("/api/incidents/{incident_id}/report")
def incident_report_page(incident_id: int) -> Response:
    """The after-action report: one page to print."""
    try:
        inc = store().incident(incident_id)
    except incidents.Refused as e:
        raise _refuse(e) from None
    return Response(exports.report_html(inc, _plan(inc)), media_type="text/html; charset=utf-8")


# ---- the order on a crew leader's phone -------------------------------------------------------------------
LOOPBACK = ("127.", "::1", "localhost", "testclient", "::ffff:127.")


@app.middleware("http")
async def other_devices_get_order_pages_only(request: Request, call_next):
    """A phone on the same network may read an order page and nothing else: not the desk, not the record.

    FIRELINE_SHARE_DESK=1 lifts this, for a container or a hosted copy where every browser is another device.
    """
    client = request.client.host if request.client else "127.0.0.1"
    shared = os.environ.get("FIRELINE_SHARE_DESK") == "1"
    if not shared and not client.startswith(LOOPBACK) and not (request.method == "GET" and request.url.path.startswith("/order/")):
        return PlainTextResponse("This desk shows other devices their order page only.", status_code=403)
    return await call_next(request)


def lan_address() -> str | None:
    """This machine's address on the local network, if it is on one. Nothing is sent to find it."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))
        address = probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()
    return None if address.startswith("127.") else address


_LAN: dict = {}


def lan(port: int) -> dict:
    """Where phones find this desk, and whether the server is listening there (checked by connecting to itself).

    FIRELINE_PUBLIC_URL names the address outright, for a desk behind a hotspot or a name of its own.
    """
    named = os.environ.get("FIRELINE_PUBLIC_URL", "").rstrip("/")
    if named:
        return {"address": named, "phones": True}
    if _LAN.get("port") == port and time.time() - _LAN.get("at", 0) < 20:
        return _LAN["value"]
    address, listening = lan_address(), False
    if address:
        try:
            socket.create_connection((address, port), timeout=0.4).close()
            listening = True
        except OSError:
            pass
    value = {"address": f"http://{address}:{port}" if address else None, "phones": listening}
    _LAN.update(port=port, at=time.time(), value=value)
    return value


@app.get("/api/lan")
def lan_status(request: Request) -> dict:
    """Can a phone on the same Wi-Fi or hotspot open an order page from this desk as it is running now?"""
    return lan(request.url.port or 80)


def _slot(inc: dict, unit: int) -> int:
    if not any(u["slot"] == unit - 1 for u in inc["units"]):
        raise HTTPException(404, f"This incident has {len(inc['units'])} units, numbered from 1.")
    return unit - 1


@app.get("/order/{incident_id}/{unit}")
def order_page(incident_id: int, unit: int, lang: str = "en") -> Response:
    """The latest order for one unit as a page for a phone, in English or Tamil (lang=ta)."""
    inc, _, plan, layers, origin = _for_export(incident_id, None)
    slot = _slot(inc, unit)
    to_latlon = None if origin is None else (lambda row, col: district.latlon_of(origin[0] + row - 0.5, origin[1] + col - 0.5))
    page, used = fieldpage.unit_page(inc, plan, slot, lang, layers, to_latlon, f"/order/{incident_id}/{unit}")
    return Response(page, media_type="text/html; charset=utf-8", headers={"Content-Language": used})


@app.get("/order/{incident_id}/{unit}/version")
def order_version(incident_id: int, unit: int) -> dict:
    """Which order is the latest: an open page asks this once a minute and says when it has been replaced."""
    try:
        inc = store().incident(incident_id)
    except incidents.Refused as e:
        raise _refuse(e) from None
    _slot(inc, unit)
    return {"order": len(inc["orders"]), "closed": bool(inc["closed"])}


@app.get("/api/incidents/{incident_id}/qr/{unit}.svg")
def order_qr(incident_id: int, unit: int, request: Request, lang: str = "en") -> Response:
    """A QR code that opens one unit's order page on a phone on the same network."""
    try:
        inc = store().incident(incident_id)
    except incidents.Refused as e:
        raise _refuse(e) from None
    _slot(inc, unit)
    where = lan(request.url.port or 80)
    if not where["phones"]:
        raise HTTPException(409, "Phones cannot reach this desk as it is running now. Start it with --host 0.0.0.0 "
                                 "and put the phones on the same Wi-Fi or hotspot.")
    url = f"{where['address']}/order/{incident_id}/{unit}" + ("?lang=ta" if lang == "ta" else "")
    return Response(fieldpage.qr_svg(url), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


if WEB.exists():                                             # the built interface, served from this machine
    app.mount("/", StaticFiles(directory=str(WEB), html=True), name="web")
