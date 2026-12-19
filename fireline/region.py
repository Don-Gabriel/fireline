"""The wider Nilgiris region used for the fire-risk model: its grid, layers and fire records.

The simulator works on 6.4 km sites at 100 m. Fire history is far too sparse at that scale, so
the risk model works on the surrounding region at 1 km, one row per cell per day.
"""
from __future__ import annotations

import json

import numpy as np
from pyproj import Transformer

from .realdata import COVER_CLASSES, COVER_NAMES, DATA_DIR, UTM

# Mudumalai, Bandipur's southern edge, the Nilgiri plateau and its eastern slopes.
REGION = {"lat_min": 11.20, "lat_max": 11.90, "lon_min": 76.30, "lon_max": 76.95, "cell_m": 1000.0}
YEARS = (2017, 2024)            # the years for which weather is cached


def load_layers() -> dict:
    with np.load(DATA_DIR / "region_layers.npz") as z:
        out = {k: z[k].astype(float) for k in ("elevation", "relief", "slope", "sunward", "cover")}
        out["meta"] = json.loads(str(z["meta"]))
    return out


def cell_index(lat, lon, meta: dict):
    """Row and column of the region grid for each latitude/longitude; -1 where outside."""
    x, y = Transformer.from_crs(4326, UTM, always_xy=True).transform(np.asarray(lon, float), np.asarray(lat, float))
    col = np.floor((x - meta["origin_xy"][0]) / meta["cell_m"]).astype(int)
    row = np.floor((meta["origin_xy"][1] - y) / meta["cell_m"]).astype(int)
    inside = (row >= 0) & (row < meta["rows"]) & (col >= 0) & (col < meta["cols"])
    return np.where(inside, row, -1), np.where(inside, col, -1)


def cell_centres(meta: dict):
    """Latitude and longitude of every cell centre, as two (rows, cols) arrays."""
    cc, rr = np.meshgrid(np.arange(meta["cols"]), np.arange(meta["rows"]))
    x = meta["origin_xy"][0] + (cc + 0.5) * meta["cell_m"]
    y = meta["origin_xy"][1] - (rr + 0.5) * meta["cell_m"]
    lon, lat = Transformer.from_crs(UTM, 4326, always_xy=True).transform(x, y)
    return lat, lon


__all__ = ["REGION", "YEARS", "COVER_CLASSES", "COVER_NAMES", "load_layers", "cell_index", "cell_centres"]
