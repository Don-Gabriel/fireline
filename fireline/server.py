"""Local API over the simulator, and the server for the built interface.

    python -m uvicorn fireline.server:app --port 8000

Everything is computed on this machine from cached files; nothing is fetched at run time.
"""
from __future__ import annotations

import json
import time
from dataclasses import replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import copilot, risklink
from .briefing import compass, reference_briefing, situation, unsupported_numbers, prompt_text
from .env import FirelineEnv
from .forecast import burn_probability, ensemble_arrival
from .landscape import Weather
from .mincut import MinCutContainment
from .policies import NearestFlame, NoIntervention
from .realdata import COVER_NAMES, SITES, cover_summary, load_terrain
from .scenarios import IGNITIONS, REAL_CONDITIONS, STATIONS, _site, default_station, make_real_scenario, site_stations, turn_wind
from . import district, live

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


def first_order(env: FirelineEnv, pol) -> dict:
    """The first plan as an order sheet: what each unit is to do, where, and when it can start."""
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
            entry.update(first_cell=[int(first[0]), int(first[1])], travel_km=round(cells * g.cell_m / 1000.0, 1),
                         start_min=int((sim.step_index + steps) * g.dt_min),
                         bearing=compass(float(np.degrees(np.arctan2(first[1] - u.pos[1], -(first[0] - u.pos[0]))) % 360.0)))
        units.append(entry)
    info = pol.info
    return {"step": int(sim.step_index), "minute": int(sim.time_min), "line_cells": int(info.get("line", 0)),
            "attack_cells": int(info.get("attack", 0)), "standoff_min": info.get("standoff"),
            "feasible": bool(info.get("feasible", True)), "units": units, "situation": sit, "prompt": prompt,
            "text": text, "unsupported_numbers": unsupported_numbers(prompt, text)}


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


def run_strategy(sc, key: str) -> dict:
    env = FirelineEnv(sc)
    pol = STRATEGIES[key][1]()
    pol.reset(env)
    g = env.grid
    h, w = g.shape
    line_step = np.full((h, w), -1, dtype=int)
    plan_first = np.full((h, w), -1, dtype=int)             # first step at which a cell was in the plan
    burned_cells, at_risk = [int(env.sim.burned.sum())], [int(env.remaining)]
    kinds = {u.uid: ("heli" if u.spec.air else "crew") for u in env.units}
    track = [[[u.uid, u.pos[0], u.pos[1], u.load, u.cooldown] for u in env.units]]
    briefings, rng, order = {}, np.random.default_rng(0), None
    last_event = max([e[0] for e in sc.events], default=-1)
    t0 = time.perf_counter()
    while env.sim.step_index < sc.steps:
        if env.sim.step_index > last_event and env.remaining == 0:
            break
        before = env.sim.treated.copy()
        orders = pol.act(env)
        if (order is None and key == "mincut" and env.sim.step_index >= sc.dispatch_delay
                and any(getattr(pol, "queues", {}).values())):
            order = first_order(env, pol)                   # what each unit is told when the first plan is made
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
            "contained_step": env.contained_step, "briefings": briefings, "order": order, "run_seconds": round(seconds, 3),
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


@lru_cache(maxsize=64)
def _run_cached(payload: str, forecast_stamp: str = "") -> dict:
    q = RunRequest(**json.loads(payload))
    sc, notes = build_scenario(q)
    g = sc.land.grid
    n = len(sc.weather.wind_speed)
    where = {"site": q.site, "site_name": SITE_TEXT[q.site], "weather_start": sc.name.split("-")[3], "place_text": None,
             "weather_site_name": SITE_TEXT[q.site], "weather_km": 0.0, "lat": None, "lon": None}
    reported = list(q.ignition_cell) if q.ignition_cell else None
    weather_site_id = district.nearest_site(q.lat, q.lon) if anywhere(q) else q.site
    if anywhere(q):
        text, _ = place_text(q.lat, q.lon)
        sh = district.sheet(q.lat, q.lon)
        ws = sh.weather_site
        wr, wc = district.cell_of(SITES[ws]["lat"], SITES[ws]["lon"])
        fr, fc = district.cell_of(q.lat, q.lon)
        where = {"site": "district", "site_name": text[:1].upper() + text[1:], "weather_start": sc.name.rsplit("-", 1)[-1],
                 "place_text": text, "weather_site_name": SITE_TEXT[ws], "weather_km": round(float(np.hypot(wr - fr, wc - fc)) / 10.0, 1),
                 "lat": q.lat, "lon": q.lon}
        reported = reported or [int(v) for v in sh.cell(q.lat, q.lon)]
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
    return {**live.status(), "detections": {"have": False, "text": "Satellite fire detections are not connected."},
            "at": live.at(lat, lon)}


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
    if risklink.have_risk_map():
        out["risk_per_1000_days"] = [round(float(v) * 1000, 3) for v in risklink.site_risk(site, "all_years").ravel()]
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
    return json.loads(path.read_text(encoding="utf-8"))


if WEB.exists():                                             # the built interface, served from this machine
    app.mount("/", StaticFiles(directory=str(WEB), html=True), name="web")
