"""A fire-risk model that needs only inputs any wildfire dataset is likely to have.

The main risk model (fireline/risk.py) uses 29 inputs, many of them specific to our Nilgiris data:
how often each square burned before, distance to farmland, thirty-day rainfall. A dataset from somebody
else will not have those, and the organisers' dataset may not be used for training. So this module
holds a second, smaller family of models, trained on our own data from seven plain inputs, that can be
run on a foreign dataset as it is.

Which model of the family is used is decided by which inputs the dataset has, never by how the models
score on it: `choose` takes the first entry of VARIANTS whose inputs are all present.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

MODEL_DIR = Path(__file__).resolve().parents[1] / "data" / "model"

# name -> (unit, meaning, the column of fireline.risk.FEATURES it is trained from)
INPUTS = {
    "temperature_c": ("degrees Celsius", "highest air temperature of the day", "tmax"),
    "humidity_pct": ("per cent", "lowest relative humidity of the day", "rh_min"),
    "wind_ms": ("metres per second", "afternoon wind speed at 10 m", "wind_afternoon"),
    "rain_mm": ("millimetres", "rain on the day", "rain_today"),
    "fuel_moisture": ("fraction, 0 to 1", "lowest dead-fuel moisture of the day", "fuel_moisture_min"),
    "slope_deg": ("degrees", "slope of the ground", "slope"),
    "vegetation_density": ("fraction, 0 to 1", "how much burnable vegetation covers the cell", None),
}

# The direction each input may push the risk: +1 only up, -1 only down, 0 free. Fixed from physics before
# training, so that a quirk of our region (cool highland grassland burns more than warm lowland forest, so
# an unconstrained model learns "hotter is safer") is not carried to another place.
DIRECTION = {"temperature_c": 1, "humidity_pct": -1, "wind_ms": 1, "rain_mm": -1, "fuel_moisture": -1,
             "slope_deg": 0, "vegetation_density": 0}

# Tried in this order; the first whose inputs are all available is the one to use.
VARIANTS = {
    "all_seven": ["temperature_c", "humidity_pct", "wind_ms", "rain_mm", "fuel_moisture", "slope_deg", "vegetation_density"],
    "no_rain": ["temperature_c", "humidity_pct", "wind_ms", "fuel_moisture", "slope_deg", "vegetation_density"],
    "weather_four": ["temperature_c", "humidity_pct", "wind_ms", "rain_mm"],
    "weather_three": ["temperature_c", "humidity_pct", "wind_ms"],
    "land_three": ["fuel_moisture", "slope_deg", "vegetation_density"],
    "land_two": ["slope_deg", "vegetation_density"],
}


def choose(available) -> str | None:
    """The variant to use for a dataset that has these inputs, or None if none fits."""
    have = set(available)
    for name, inputs in VARIANTS.items():
        if set(inputs) <= have:
            return name
    return None


def applicable(available) -> list[str]:
    """Every variant the dataset can feed, in order. All of them are reported, not only the first."""
    have = set(available)
    return [name for name, inputs in VARIANTS.items() if set(inputs) <= have]


@lru_cache(maxsize=1)
def card() -> dict:
    """What was recorded when the models were trained: inputs, ranges seen in training, scores."""
    return json.loads((MODEL_DIR / "risk_portable.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _booster(variant: str):
    import lightgbm as lgb
    return lgb.Booster(model_file=str(MODEL_DIR / f"risk_portable_{variant}.txt"))


def predict(variant: str, inputs: dict) -> np.ndarray:
    """Chance of a fire for each row. `inputs` maps input name to an array; all arrays the same length.

    The probability is for our own setting (a 1 km square on one dry-season day in the Nilgiris). On
    another dataset trust the ranking, not the level.
    """
    cols = VARIANTS[variant]
    X = np.column_stack([np.asarray(inputs[c], dtype=float).ravel() for c in cols])
    p = _booster(variant).predict(X)
    kept = card()["variants"][variant]["negatives_kept_share"]
    return p * kept / (p * kept + (1.0 - p))


def outside_training_range(inputs: dict) -> dict:
    """Share of rows of each input that lie outside the 1st to 99th percentile seen in training."""
    seen = card()["inputs"]
    out = {}
    for name, values in inputs.items():
        if name in seen:
            v = np.asarray(values, dtype=float).ravel()
            v = v[np.isfinite(v)]
            lo, hi = seen[name]["p01"], seen[name]["p99"]
            out[name] = float(((v < lo) | (v > hi)).mean()) if len(v) else float("nan")
    return out
