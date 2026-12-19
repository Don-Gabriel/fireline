"""The link between the fire-risk model and the simulator.

The risk model works on 1 km cells of the region; the simulator on 100 m cells of a 6.4 km site.
Three things cross over:

  site_risk        the regional risk map read onto a site's grid (each 100 m cell takes the value of
                   the 1 km cell it lies in; the model cannot say anything finer than that)
  risk_station     where to keep the units: the cell that minimises risk-weighted distance to fuel
  recorded_fires   satellite fire detections inside a site, as site cells, to start scenarios from
                   fires that really happened

Everything here reads cached files only.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from .realdata import DATA_DIR, UTM, load_terrain

MODEL_DIR = Path(__file__).resolve().parents[1] / "data" / "model"
MIN_FROM_STATION = 8        # cells: a scenario fire never starts within 800 m of where the units wait
EDGE = 5                    # cells: nor within 500 m of the edge of the site
BUILT_VALUE = 1.0 + 24.0 * 0.02     # land.value of a cell that is 2 % built-up: somewhere a crew can be housed


def have_risk_map() -> bool:
    return (MODEL_DIR / "risk_map.npz").exists()


@lru_cache(maxsize=None)
def load_risk_map(which: str = "held_out"):
    """The regional risk map and its grid. which: 'held_out' (model saw nothing after meta['held_out_until'])
    or 'all_years'."""
    with np.load(MODEL_DIR / "risk_map.npz") as z:
        return z[which].astype(float), json.loads(str(z["meta"]))


@lru_cache(maxsize=None)
def site_risk(site: str, which: str = "held_out") -> np.ndarray:
    """Risk on the site's own grid. Cells outside the regional map get the map's median."""
    risk, meta = load_risk_map(which)
    sm = load_terrain(site)["meta"]
    rows, cols = load_terrain(site)["elevation"].shape
    cc, rr = np.meshgrid(np.arange(cols), np.arange(rows))
    x = sm["origin_xy"][0] + (cc + 0.5) * sm["cell_m"]
    y = sm["origin_xy"][1] - (rr + 0.5) * sm["cell_m"]
    col = np.floor((x - meta["origin_xy"][0]) / meta["cell_m"]).astype(int)
    row = np.floor((meta["origin_xy"][1] - y) / meta["cell_m"]).astype(int)
    inside = (row >= 0) & (row < meta["rows"]) & (col >= 0) & (col < meta["cols"])
    out = np.full((rows, cols), float(np.median(risk)))
    out[inside] = risk[row[inside], col[inside]]
    return out


def can_start_here(land, stations=()) -> np.ndarray:
    """Cells where a scenario fire may start: real fuel, not a settlement, away from the edge and the stations."""
    ok = land.burnable & (land.density >= 0.5) & (land.value < 2.0)
    ok[:EDGE, :] = ok[-EDGE:, :] = False
    ok[:, :EDGE] = ok[:, -EDGE:] = False
    rr, cc = np.indices(ok.shape)
    for r, c in stations:
        ok &= np.maximum(np.abs(rr - r), np.abs(cc - c)) >= MIN_FROM_STATION
    return ok


def draw_ignition(rng, allowed: np.ndarray, weight: np.ndarray | None = None) -> tuple[int, int]:
    """One allowed cell, uniformly or in proportion to weight."""
    cells = np.flatnonzero(allowed)
    if len(cells) == 0:
        raise RuntimeError("no cell where a fire may start")
    p = None
    if weight is not None:
        w = np.asarray(weight, float).ravel()[cells]
        p = w / w.sum() if w.sum() > 0 else None
    k = int(rng.choice(cells, p=p))
    return (k // allowed.shape[1], k % allowed.shape[1])


def risk_station(land, risk: np.ndarray, lattice: int = 3) -> tuple[int, int]:
    """The cell that minimises risk-weighted straight-line distance to every cell that can burn.

    Candidates are cells with buildings (somewhere a crew can be housed); where a site has none,
    every passable cell on a coarse lattice.
    """
    from .risk import choose_bases                      # here, so that the simulator does not need pandas for this
    cols = land.grid.cols
    candidates = np.flatnonzero((land.value >= BUILT_VALUE) & land.passable)
    if len(candidates) == 0:
        keep = np.zeros_like(land.passable)
        keep[lattice // 2::lattice, lattice // 2::lattice] = True
        candidates = np.flatnonzero(keep & land.passable)
    weight = np.where(land.burnable, risk * land.density, 0.0)
    best = choose_bases(weight, candidates, 1, cols, km=land.grid.cell_m / 1000.0)[0]
    return (best // cols, best % cols)


@lru_cache(maxsize=None)
def recorded_fires(site: str, first_year: int = 2022, last_year: int = 2024) -> tuple[tuple[int, int, str], ...]:
    """(row, col, date) of each cleaned satellite detection that falls inside the site in those years."""
    import pandas as pd
    from pyproj import Transformer

    from .risk import clean_fires
    sm = load_terrain(site)["meta"]
    rows, cols = load_terrain(site)["elevation"].shape
    parts = [clean_fires(s)[0] for s in ("modis", "viirs") if (DATA_DIR / f"fires_{s}.csv").exists()]
    if not parts:
        return ()
    f = pd.concat(parts, ignore_index=True)
    f = f[(f["acq_date"].dt.year >= first_year) & (f["acq_date"].dt.year <= last_year)]
    x, y = Transformer.from_crs(4326, UTM, always_xy=True).transform(f["longitude"].to_numpy(), f["latitude"].to_numpy())
    c = np.floor((x - sm["origin_xy"][0]) / sm["cell_m"]).astype(int)
    r = np.floor((sm["origin_xy"][1] - y) / sm["cell_m"]).astype(int)
    inside = (r >= 0) & (r < rows) & (c >= 0) & (c < cols)
    out = sorted({(int(a), int(b), d.strftime("%Y-%m-%d")) for a, b, d in zip(r[inside], c[inside], f["acq_date"][inside])})
    return tuple(out)


def nearest_allowed(cell, allowed: np.ndarray, max_cells: int = 5):
    """The allowed cell closest to `cell`, or None if there is none within max_cells (a detection is only
    located to a few hundred metres, so a small move is within its error)."""
    rr, cc = np.nonzero(allowed)
    if len(rr) == 0:
        return None
    d = np.hypot(rr - cell[0], cc - cell[1])
    k = int(np.argmin(d))
    return (int(rr[k]), int(cc[k])) if d[k] <= max_cells else None
