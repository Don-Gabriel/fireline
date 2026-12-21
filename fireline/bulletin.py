"""Relative regional risk on the saved forecast, or a clearly dated offline replay.

The frozen classifier estimates satellite detections. Live detections are not
assumed complete, so both recent-count inputs are set to zero as a scenario.
Only ranks are displayed. No score feeds the incident planner.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from . import district, live, risk
from .realdata import DATA_DIR, SITES, fuel_moisture_1h, load_weather
from .region import YEARS, cell_centres


def weather_features(point: dict, offset: int, day: date) -> np.ndarray:
    """The training aggregates for one complete IST day, including across New Year.

    Short legacy caches cannot supply every rolling window. Let the trees use
    their missing-value branches for those windows, never infer zero rainfall.
    """
    end = offset + 24
    first = offset % 24  # discard any partial day at the start of the file
    temp, rh, wind, gust, rain = (
        np.asarray(point[k][first:end], float).reshape(-1, 24)
        for k in ("temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_gusts_10m", "precipitation"))
    moisture = fuel_moisture_1h(rh.ravel(), temp.ravel(), rain.ravel())
    before = rain[:-1].sum(axis=1)
    wet = np.flatnonzero(before > 1.)
    since = min(len(before) - 1 - wet[-1], 60) if len(wet) else min(len(before), 60)
    features = dict(tmax=temp[-1].max(), rh_min=rh[-1].min(), wind_afternoon=wind[-1, 12:17].mean(),
                    gust_max=gust[-1].max(), fuel_moisture_min=moisture[-24:].min(), rain_today=rain[-1].sum(),
                    days_since_rain=since if len(before) else np.nan, day_of_year=day.timetuple().tm_yday,
                    rh_min_3d=rh[-3:].min(axis=1).mean() if len(rh) >= 3 else np.nan,
                    tmax_3d=temp[-3:].max(axis=1).mean() if len(temp) >= 3 else np.nan)
    for n in (3, 7, 30):
        features[f"rain_{n}d"] = before[-n:].sum() if len(before) >= n else np.nan
    return np.array([features[name] for name in risk.WEATHER_FEATURES])


@lru_cache(maxsize=1)
def _region():
    from lightgbm import Booster
    path = DATA_DIR.parent / "model/risk_lgbm.txt"
    if not path.is_file():
        raise FileNotFoundError(path)
    layers, _ = risk.clean_layers()
    static = risk.static_features(layers)[risk.STATIC_FEATURES].to_numpy()
    fires = pd.concat([risk.clean_fires(s)[0] for s in ("modis", "viirs")], ignore_index=True)
    fd = risk.fire_days(fires, layers)
    lat, lon = cell_centres(layers["meta"])
    return Booster(model_file=str(path)), layers, static, fd, lat, lon


@lru_cache(maxsize=1)
def _replay():
    points = []
    for site, loc in SITES.items():
        frame = load_weather(site)
        frame = frame[frame.time.dt.year == YEARS[1]]
        points.append({**loc, **{name: frame[name].to_numpy() for name in live.LIMITS}})
    return points


def _reasons(values, contributions, years):
    """Show the largest positive TreeSHAP contributions, with the actual input values."""
    v = dict(zip(risk.FEATURES, values))
    descriptions = {
        "tmax": f"high of {v['tmax']:.1f} °C", "rh_min": f"humidity down to {v['rh_min']:.0f}%",
        "wind_afternoon": f"afternoon wind {v['wind_afternoon']:.1f} m/s",
        "gust_max": f"gusts to {v['gust_max']:.1f} m/s",
        "fuel_moisture_min": f"modelled fuel moisture down to {v['fuel_moisture_min']:.0%}",
        "rain_today": f"{v['rain_today']:.1f} mm rain that day",
        "days_since_rain": f"at least {v['days_since_rain']:.0f} prior days without rain above 1 mm",
        "rh_min_3d": f"three-day average humidity low of {v['rh_min_3d']:.0f}%",
        "tmax_3d": f"three-day average high of {v['tmax_3d']:.1f} °C",
        "elevation": f"elevation {v['elevation']:.0f} m", "relief": f"local relief {v['relief']:.0f} m",
        "slope": f"slope {v['slope']:.1f}°",
        "km_to_settlement": f"{v['km_to_settlement']:.1f} km to built-up land",
        "km_to_farmland": f"{v['km_to_farmland']:.1f} km to farmland",
        "fires_per_year_before": f"{v['fires_per_year_before'] * years:.0f} prior fire-days in this square",
        "fires_nearby_per_year_before": f"{v['fires_nearby_per_year_before'] * years:.0f} prior fire cell-days within 3 × 3 km",
    }
    for n in (3, 7, 30):
        descriptions[f"rain_{n}d"] = f"{v[f'rain_{n}d']:.1f} mm rain over the previous {n} days"
    for name in ("tree", "grass", "crop", "shrub", "built", "water"):
        descriptions[name] = f"{v[name]:.0%} {name} cover"
    ordered = [risk.FEATURES[i] for i in np.argsort(-contributions)
               if contributions[i] > 0 and np.isfinite(values[i])]
    return [descriptions[k] for k in ordered if k in descriptions][:2]


def _blocks(scores, x, lat, lon, model, years):
    # A block is ranked by its highest-scoring square. Keep just that square
    # so a single dense patch cannot take every slot on the watch list.
    chosen, seen = [], set()
    for i in np.argsort(-scores, kind="stable"):
        row, col = divmod(int(i), lat.shape[1])
        key = (row // 5, col // 5)
        if key not in seen:
            seen.add(key)
            chosen.append(int(i))
            if len(chosen) == 10:
                break
    shap = model.predict(x[chosen], pred_contrib=True, num_threads=1)
    blocks = []
    for i, contributions in zip(chosen, shap):
        row, col = divmod(i, lat.shape[1])
        la, lo = float(lat.flat[i]), float(lon.flat[i])
        near = district.nearest_place(la, lo) if district.have() else None
        place = f"Square {row + 1}, {col + 1}"
        if near:
            direction = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[round(near["bearing_deg"] / 45) % 8]
            place = f"{near['km']:.1f} km {direction} of {near['name']}"
        blocks.append(dict(row=row, col=col, lat=round(la, 4), lon=round(lo, 4), place=place,
                           reasons=_reasons(x[i], contributions[:-1], years)))
    return blocks


def bulletin(when: datetime | None = None) -> dict:
    """Use complete forecast days only. Do not splice a replay onto an expiring forecast."""
    when = when or live.now()
    today = when.date()
    stored = live.load()
    midnight = datetime.combine(today, datetime.min.time())
    offset = int((midnight - datetime.fromisoformat(stored["time"][0])).total_seconds() // 3600) if stored else -1
    if stored and offset >= 0 and offset + 24 <= len(stored["time"]):
        points = stored["points"]
        count = min(2, (len(stored["time"]) - offset) // 24)
        stamp = stored["fetched_at"]
        stale = when - datetime.fromisoformat(stamp) > timedelta(hours=live.STALE_HOURS)
    else:
        today = date(YEARS[1], 4, 29)
        points = _replay()
        offset = (today.timetuple().tm_yday - 1) * 24
        count, stamp, stale = 2, None, True

    model, layers, static, fd, lat, lon = _region()
    distances = [np.hypot((lat - p["lat"]) * 110.6, (lon - p["lon"]) * 111.3 * np.cos(np.deg2rad(lat))) for p in points]
    nearest = np.argmin(distances, axis=0).ravel()
    days, all_scores = [], []
    for i in range(count):
        day = today + timedelta(days=i)
        start = offset + 24 * i
        weather = np.stack([weather_features(p, start, day) for p in points])
        # Do not count unobserved years since the public record ended as fire-free.
        cutoff = min(day.year, YEARS[1] + 1)
        history = risk.history_features(fd, layers, cutoff)
        recent = np.zeros((len(static), len(risk.RECENT_FEATURES)))
        x = np.column_stack((weather[nearest], static, history, recent)).astype(np.float32)
        scores = model.predict(x, num_threads=1)
        all_scores.append(scores)
        days.append(dict(date=day.isoformat(), in_season=(1, 31) <= (day.month, day.day) <= (4, 30),
                         history_days=start // 24, history_until=cutoff - 1,
                         blocks=_blocks(scores, x, lat, lon, model, cutoff - YEARS[0])))
    # A common scale makes changes between the two days visible. No percentages of ignition.
    ranks = rankdata(all_scores).reshape(count, -1)
    for data, row in zip(days, ranks):
        data["percentiles"] = np.rint(100 * row / ranks.size).astype(int).tolist()
    return dict(mode="forecast" if stamp else "replay", fetched_at=stamp, stale=stale, points=len(points),
                rows=lat.shape[0], cols=lat.shape[1], days=days)
