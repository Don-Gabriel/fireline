"""Real Nilgiris terrain and weather, read from the files cached by scripts/fetch_real_data.py.

FACT (measured data): elevation (Copernicus DEM GLO-30), land-cover class per 10 m pixel
(ESA WorldCover 2021), hourly weather (ERA5 reanalysis through Open-Meteo).

ASSUMPTION (our mapping, to be replaced or fitted when the organisers' layers arrive): how a
land-cover mix becomes a vegetation density, a fuel moisture and a value. The tables below are
that mapping, kept in one place so they are easy to change and to defend.

Everything here works offline.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .config import GridSpec
from .landscape import Landscape, Weather

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "real"
UTM = 32643                                   # WGS 84 / UTM zone 43N

# 6.4 km x 6.4 km sites (64 x 64 cells of 100 m). Coordinates are the centre of each site.
SITES = {
    "masinagudi": {"lat": 11.570, "lon": 76.640, "note": "dry forest and scrub north of the plateau, village"},
    "ooty": {"lat": 11.405, "lon": 76.725, "note": "Ooty town edge and the slopes toward Doddabetta"},
    "coonoor": {"lat": 11.345, "lon": 76.795, "note": "Coonoor town, tea and steep forested slopes"},
    "mukurthi": {"lat": 11.380, "lon": 76.530, "note": "high grassland and shola forest, few settlements"},
}

# ESA WorldCover class codes, in the order the fractions are stored.
COVER_CLASSES = (10, 20, 30, 40, 50, 60, 80, 90)
COVER_NAMES = ("tree cover", "shrubland", "grassland", "cropland", "built-up", "bare or sparse", "water", "wetland")

# ASSUMPTION: vegetation density (how much fuel carries fire) per land-cover class, 0..1.
DENSITY = dict(zip(COVER_CLASSES, (0.85, 0.75, 0.60, 0.35, 0.10, 0.05, 0.0, 0.20)))
# ASSUMPTION: fine fuel moisture in a typical dry-season afternoon per class (fraction of dry weight).
MOISTURE = dict(zip(COVER_CLASSES, (0.12, 0.09, 0.07, 0.15, 0.15, 0.06, 0.30, 0.25)))
SETTLEMENT_VALUE = 25.0      # ASSUMPTION: a fully built-up cell is worth 25 ordinary cells
SUN_DRYING = 0.02            # ASSUMPTION: steep south- and west-facing slopes are up to this much drier


def have(site: str) -> bool:
    return (DATA_DIR / f"{site}_terrain.npz").exists()


def load_terrain(site: str) -> dict:
    with np.load(DATA_DIR / f"{site}_terrain.npz") as z:
        return {"elevation": z["elevation"].astype(float), "cover": z["cover"].astype(float),
                "meta": json.loads(str(z["meta"]))}


def real_landscape(site: str) -> Landscape:
    t = load_terrain(site)
    return landscape_from_layers(t["elevation"], t["cover"], GridSpec(), f"real:{site}")


def landscape_from_layers(elevation: np.ndarray, cover: np.ndarray, grid: GridSpec, source: str) -> Landscape:
    """A landscape from an elevation grid and the land-cover fractions per cell (classes in COVER_CLASSES order)."""
    frac = dict(zip(COVER_CLASSES, cover))
    density = sum(frac[c] * DENSITY[c] for c in COVER_CLASSES)
    moisture = sum(frac[c] * MOISTURE[c] for c in COVER_CLASSES)
    other = 1.0 - cover.sum(axis=0)                    # classes we do not store (rare here): treat as bare
    moisture = moisture + other * MOISTURE[60]
    density = density + other * DENSITY[60]
    # Slopes that face the afternoon sun (south and west at this latitude in the dry season) dry out more.
    dz_east = np.gradient(elevation, grid.cell_m, axis=1)
    dz_north = -np.gradient(elevation, grid.cell_m, axis=0)
    facing_sun = np.clip((dz_north + dz_east) / np.sqrt(2.0), 0.0, 1.0)      # downhill toward south-west
    moisture = np.clip(moisture - SUN_DRYING * facing_sun, 0.03, 0.30)
    water = frac[80] >= 0.5
    burnable = ~water & (density >= 0.12)
    value = 1.0 + (SETTLEMENT_VALUE - 1.0) * frac[50]
    return Landscape(elevation=elevation, density=np.clip(density, 0.0, 1.0), moisture=moisture, burnable=burnable,
                     value=value, passable=~water, grid=grid, source=source,
                     shelter=np.clip(frac[10], 0.0, 1.0))      # tree-cover share: wind is weaker under canopy


def cover_summary(site: str) -> dict:
    cover = load_terrain(site)["cover"]
    return {name: round(float(c.mean()) * 100, 1) for name, c in zip(COVER_NAMES, cover)}


# ---- weather -------------------------------------------------------------------------------------
def load_weather(site: str):
    import pandas as pd
    return pd.read_csv(DATA_DIR / f"{site}_weather.csv", parse_dates=["time"])


def fuel_moisture_1h(rh_percent, temp_c, rain_mm, start: float = 0.10) -> np.ndarray:
    """One-hour dead fuel moisture from an hourly weather series.

    Form taken from the level-set solver documentation: dM/dt = (Me - M) / tau, with the
    Nelson (2000) equilibrium moisture polynomials (one for wetting, one for drying) and a
    one-hour time lag that shortens when it is hot. ASSUMPTION: an hour with measurable rain
    lifts the fuel to at least 0.25.

    NOT VERIFIED against the original paper: these polynomials give about 0.15 at 30 % humidity
    and more than 0.5 near saturation, which is wetter than we expected. We therefore use the
    series only as a difference from the site's typical afternoon (see weather_window), not as
    an absolute level.
    """
    h = np.clip(np.asarray(rh_percent, float) / 100.0, 0.0, 1.0)
    wetting = 0.03229 + 0.2810 * h + 0.4093 * h ** 2 - 1.3560 * h ** 3 + 1.6596 * h ** 4
    drying = 0.05800 + 0.1985 * h + 0.6250 * h ** 2 - 1.1830 * h ** 3 + 1.0570 * h ** 4
    tau = 1.0 * np.exp(-0.015 * (np.asarray(temp_c, float) - 20.0))
    rain = np.asarray(rain_mm, float)
    out = np.empty(len(h))
    m = start
    for i in range(len(h)):
        target = drying[i] if m > drying[i] else min(wetting[i], drying[i]) if m < wetting[i] else m
        m = target + (m - target) * np.exp(-1.0 / tau[i])
        if rain[i] > 0.1:
            m = max(m, 0.25)
        out[i] = m
    return out


def weather_table(site: str):
    """Hourly weather with the derived one-hour fuel moisture and a simple dryness-and-wind rank."""
    df = load_weather(site).copy()
    df = df.dropna(subset=["wind_speed_10m", "wind_direction_10m", "relative_humidity_2m", "temperature_2m"])
    df["precipitation"] = df["precipitation"].fillna(0.0)
    df["fuel_moisture"] = fuel_moisture_1h(df["relative_humidity_2m"], df["temperature_2m"], df["precipitation"])
    return df.reset_index(drop=True)


def weather_window(df, start: int, steps: int, reference_moisture: float, dt_min: float = 10.0) -> Weather:
    """A Weather object for `steps` 10-minute steps beginning at hourly row `start`.

    Wind speed and fuel moisture are interpolated between the hourly values; wind direction is
    interpolated the short way round the compass. The moisture shift is the difference between
    the hour's fuel moisture and the reference the landscape moisture was written for.
    """
    hours = np.arange(steps) * dt_min / 60.0
    idx = np.clip(start + np.arange(int(np.ceil(hours[-1])) + 2), 0, len(df) - 1)
    x = np.arange(len(idx), dtype=float)
    speed = np.interp(hours, x, df["wind_speed_10m"].to_numpy()[idx])
    rad = np.deg2rad(df["wind_direction_10m"].to_numpy()[idx])
    direction = np.rad2deg(np.arctan2(np.interp(hours, x, np.sin(rad)), np.interp(hours, x, np.cos(rad)))) % 360.0
    shift = np.interp(hours, x, df["fuel_moisture"].to_numpy()[idx]) - reference_moisture
    return Weather(speed, direction, shift)
