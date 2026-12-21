"""Today's weather: the hourly forecast for the region.

Fetched when there is a connection, checked, and kept in one file. With no connection the last copy is
used and its age is reported. Nothing here is needed to plan a fire: wind and dryness can always be typed.

The forecast is never trusted blind. A response that is empty, short, out of order or outside physical
limits is refused and the copy already held stays in place.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np

from .landscape import Weather
from .realdata import SITES, fuel_moisture_1h, weather_window

ROOT = Path(__file__).resolve().parents[1]
# FIRELINE_LIVE_CACHE moves the stored copy; FIRELINE_OFFLINE=1 stops every attempt to go online.
CACHE = Path(os.environ.get("FIRELINE_LIVE_CACHE") or ROOT / "data" / "live" / "forecast.json")
URL = "https://api.open-meteo.com/v1/forecast"
SOURCE = "Open-Meteo forecast"
CLIENT = {"User-Agent": "wildfire-planning-research/0.1"}
IST = timezone(timedelta(hours=5, minutes=30))          # the region keeps one clock, with no summer time

# What is asked for, and the limits a value must sit inside to be believed.
LIMITS = {"temperature_2m": (-15.0, 50.0), "relative_humidity_2m": (0.0, 100.0), "wind_speed_10m": (0.0, 60.0),
          "wind_direction_10m": (0.0, 360.0), "wind_gusts_10m": (0.0, 90.0), "precipitation": (0.0, 300.0)}
PAST_DAYS = 30           # the bulletin needs three, seven and thirty complete prior days of rain
FORECAST_DAYS = 3
GRID = 4                 # forecast points across the region, each way (about 20 km apart)
STALE_HOURS = 6          # older than this, the screen says so
MIN_HOURS = 48
MAX_MISSING = 0.05


class BadForecast(ValueError):
    """The weather service answered with something that cannot be used."""


class NoForecast(LookupError):
    """There is no stored forecast for the hour asked for."""


def now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


def points() -> list[tuple[float, float]]:
    """Where the forecast is asked for: an even grid over the region, or the four sites if the region is not stored."""
    from . import district
    if not district.have():
        return [(round(v["lat"], 3), round(v["lon"], 3)) for v in SITES.values()]
    b = district.bounds()
    lats = [b["lat_min"] + (i + 0.5) * (b["lat_max"] - b["lat_min"]) / GRID for i in range(GRID)]
    lons = [b["lon_min"] + (i + 0.5) * (b["lon_max"] - b["lon_min"]) / GRID for i in range(GRID)]
    return [(round(la, 3), round(lo, 3)) for la in lats for lo in lons]


def fetch(pts: list[tuple[float, float]], timeout: float = 10.0):
    """Ask the weather service. Raises on any network failure; the caller decides what that means."""
    if os.environ.get("FIRELINE_OFFLINE"):
        raise ConnectionError("this machine is set to work offline")
    import requests
    params = {"latitude": ",".join(str(p[0]) for p in pts), "longitude": ",".join(str(p[1]) for p in pts),
              "hourly": ",".join(LIMITS), "wind_speed_unit": "ms", "timezone": "Asia/Kolkata",
              "past_days": PAST_DAYS, "forecast_days": FORECAST_DAYS}
    r = requests.get(URL, params=params, headers=CLIENT, timeout=timeout)
    r.raise_for_status()
    return r.json()


def check(raw, pts: list[tuple[float, float]]) -> dict:
    """Turn the service's answer into what is stored, or refuse it with the reason."""
    if isinstance(raw, dict):
        if raw.get("error"):
            raise BadForecast(f"the service reported an error: {str(raw.get('reason', 'no reason given'))[:120]}")
        raw = [raw]
    if not isinstance(raw, list) or len(raw) != len(pts):
        got = len(raw) if isinstance(raw, list) else type(raw).__name__
        raise BadForecast(f"asked for {len(pts)} points and got {got}")
    times = None
    out = []
    for k, (entry, (lat, lon)) in enumerate(zip(raw, pts)):
        hourly = entry.get("hourly") if isinstance(entry, dict) else None
        if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
            raise BadForecast(f"point {k + 1} has no hourly series")
        t = hourly["time"]
        if len(t) < MIN_HOURS:
            raise BadForecast(f"point {k + 1} has {len(t)} hours; at least {MIN_HOURS} are needed")
        try:
            stamps = [datetime.fromisoformat(s) for s in t]
        except (TypeError, ValueError):
            raise BadForecast(f"point {k + 1} has a time that cannot be read") from None
        if any((b - a) != timedelta(hours=1) for a, b in zip(stamps, stamps[1:])):
            raise BadForecast(f"point {k + 1}: the hours are not in order one hour apart")
        if times is None:
            times = t
        elif t != times:
            raise BadForecast(f"point {k + 1} covers different hours from point 1")
        point = {"lat": lat, "lon": lon, "elevation": entry.get("elevation")}
        for name, (lo, hi) in LIMITS.items():
            values = hourly.get(name)
            if not isinstance(values, list) or len(values) != len(t):
                raise BadForecast(f"point {k + 1} is missing {name}")
            try:
                a = np.array([np.nan if v is None else float(v) for v in values])
            except (TypeError, ValueError):
                raise BadForecast(f"point {k + 1}: {name} holds something that is not a number") from None
            missing = np.isnan(a)
            if name == "precipitation":
                a[missing] = 0.0
            elif missing.mean() > MAX_MISSING:
                raise BadForecast(f"point {k + 1}: {missing.mean():.0%} of {name} is missing")
            elif missing.any():                                 # a short gap: carry the nearest hour across it
                idx = np.arange(len(a))
                a[missing] = a[~missing][np.abs(idx[missing][:, None] - idx[~missing][None, :]).argmin(axis=1)]
            if a.min() < lo - 1e-6 or a.max() > hi + 1e-6:
                raise BadForecast(f"point {k + 1}: {name} runs from {a.min():g} to {a.max():g}, outside {lo:g} to {hi:g}")
            point[name] = [round(float(v), 2) for v in a]
        out.append(point)
    return {"source": SOURCE, "time": list(times), "points": out}


def save(data: dict, fetched_at: datetime | None = None) -> None:
    data = {**data, "fetched_at": (fetched_at or now()).isoformat(timespec="seconds")}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, CACHE)                                      # a half-written file never replaces a good one
    _load.cache_clear()


@lru_cache(maxsize=2)
def _load(path: str, mtime: float):
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        if datetime.fromisoformat(d["fetched_at"]).tzinfo is not None:
            return None
        n = len(d["time"])
        if n < MIN_HOURS or not d["points"]:
            return None
        first = datetime.fromisoformat(d["time"][0])
        if first.tzinfo or first.minute or first.second or first.microsecond:
            return None
        if any(datetime.fromisoformat(t) != first + timedelta(hours=i) for i, t in enumerate(d["time"])):
            return None
        for point in d["points"]:
            if not (-90 <= point["lat"] <= 90 and -180 <= point["lon"] <= 180):
                return None
            for name, (low, high) in LIMITS.items():
                values = np.asarray(point[name], dtype=float)
                if values.shape != (n,) or not ((low <= values) & (values <= high)).all():
                    return None
        return d
    except Exception:                                           # a damaged copy is the same as no copy
        return None


def load() -> dict | None:
    """The stored forecast, or None if there is none or it is damaged. Never raises."""
    try:
        return _load(str(CACHE), CACHE.stat().st_mtime)
    except OSError:
        return None


def status(when: datetime | None = None) -> dict:
    """What the screen says about the weather: is there a forecast, how old, and does it cover this hour."""
    d = load()
    if d is None:
        return {"have": False, "source": SOURCE, "fetched_at": None, "age_min": None, "stale": True, "usable": False,
                "covers_from": None, "covers_until": None, "points": 0}
    when = when or now()
    fetched = datetime.fromisoformat(d["fetched_at"])
    first, last = datetime.fromisoformat(d["time"][0]), datetime.fromisoformat(d["time"][-1])
    age = max(int((when - fetched).total_seconds() // 60), 0)
    return {"have": True, "source": d.get("source", SOURCE), "fetched_at": d["fetched_at"], "age_min": age,
            "stale": age > STALE_HOURS * 60, "usable": first <= when <= last, "covers_from": d["time"][0],
            "covers_until": d["time"][-1], "points": len(d["points"])}


def refresh(timeout: float = 10.0) -> dict:
    """Try to fetch a new forecast. Never raises: on any failure the stored copy stays and the reason is returned."""
    pts = points()
    try:
        data = check(fetch(pts, timeout), pts)
    except BadForecast as e:
        return {"ok": False, "reason": f"The weather service sent something we could not use: {e}."}
    except Exception as e:                                      # no network, a timeout, a server error, bad JSON
        kind = type(e).__name__
        if isinstance(e, (ConnectionError, TimeoutError)) or "Connection" in kind or "Timeout" in kind:
            return {"ok": False, "reason": "No connection to the weather service."}
        return {"ok": False, "reason": f"The weather service did not answer as expected ({kind})."}
    try:
        save(data)
    except OSError as e:
        return {"ok": False, "reason": f"The forecast could not be stored ({type(e).__name__})."}
    return {"ok": True, "reason": None}


def _nearest(d: dict, lat: float, lon: float) -> tuple[int, float]:
    """Index of the forecast point nearest to a place, and how far it is in km."""
    km = [float(np.hypot((p["lat"] - lat) * 110.6, (p["lon"] - lon) * 111.3 * np.cos(np.deg2rad(lat)))) for p in d["points"]]
    k = int(np.argmin(km))
    return k, km[k]


@lru_cache(maxsize=32)
def _table(fetched_at: str, k: int):
    """One point's hourly series as a table, with the fuel moisture the simulator uses."""
    import pandas as pd
    d = load()
    p = d["points"][k]
    df = pd.DataFrame({"time": pd.to_datetime(d["time"]), **{name: p[name] for name in LIMITS}})
    df["fuel_moisture"] = fuel_moisture_1h(df["relative_humidity_2m"], df["temperature_2m"], df["precipitation"])
    return df


def _row(d: dict, when: datetime) -> int:
    first = datetime.fromisoformat(d["time"][0])
    i = int((when - first).total_seconds() // 3600)
    if i < 0 or i >= len(d["time"]):
        raise NoForecast(f"The stored forecast runs from {d['time'][0].replace('T', ' ')} to "
                         f"{d['time'][-1].replace('T', ' ')} and does not cover {when:%Y-%m-%d %H:%M}.")
    return i


def at(lat: float, lon: float, when: datetime | None = None, hours: int = 16) -> dict | None:
    """The forecast at a place for the hour `when` falls in, and the hours after it. None if there is nothing usable."""
    d = load()
    if d is None:
        return None
    when = when or now()
    try:
        i = _row(d, when)
    except NoForecast:
        return None
    k, km = _nearest(d, lat, lon)
    df = _table(d["fetched_at"], k)

    def hour(j: int) -> dict:
        r = df.iloc[j]
        return {"time": d["time"][j], "wind_speed": round(float(r["wind_speed_10m"]), 1), "wind_from": round(float(r["wind_direction_10m"])),
                "gust": round(float(r["wind_gusts_10m"]), 1), "temperature": round(float(r["temperature_2m"]), 1),
                "humidity": round(float(r["relative_humidity_2m"])), "rain_mm": round(float(r["precipitation"]), 1),
                "fuel_moisture": round(float(r["fuel_moisture"]), 3)}

    rain_24h = float(df["precipitation"].iloc[max(i - 23, 0):i + 1].sum())
    return {"hour": d["time"][i], "point": {"lat": d["points"][k]["lat"], "lon": d["points"][k]["lon"], "km": round(km, 1)},
            "now": {**hour(i), "rain_24h_mm": round(rain_24h, 1)},
            "next": [hour(j) for j in range(i, min(i + hours + 1, len(df)))]}


def weather(lat: float, lon: float, start: datetime, steps: int, reference_moisture: float, dt_min: float = 10.0) -> Weather:
    """The forecast as the simulator takes it: wind and fuel-moisture shift for `steps` steps from the hour of `start`.

    Past the end of the forecast the last hour is held. Raises NoForecast if nothing stored covers `start`.
    """
    d = load()
    if d is None:
        raise NoForecast("No forecast is stored on this machine. Connect once and refresh, or type the wind and the dryness.")
    i = _row(d, start)
    k, _ = _nearest(d, lat, lon)
    return weather_window(_table(d["fetched_at"], k), i, steps, reference_moisture, dt_min)
