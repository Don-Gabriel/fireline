"""Does the simulated fire move as far as real fires here did?

The VIIRS instrument (375 m pixels) passes about every 12 hours. Where a fire seen on one pass is seen
again on the next, the distance of the later detections from the earlier ones says how far it moved in
between. The same fires are then run in the simulator, started from the earlier detections under the
recorded weather, and measured the same way.

FACT: the detections (NASA FIRMS), the weather (ERA5), elevation and land cover.
ASSUMPTIONS, all of them weaknesses of this check:
  * A later detection within 3 km belongs to the same fire. Unrelated fires nearby are estimated from
    passes 5 to 9 days later and subtracted, ring by ring.
  * The real fires may have been fought. The simulated ones burn freely. So the real distances are, if
    anything, too short for a free-burning fire.
  * Terrain away from the four cached sites comes from the 1 km regional layers, interpolated to 100 m.
    Local slopes are smoothed away; `terrain_check` in scripts/validate_growth.py measures what that costs.
  * A satellite pixel is "active" in the simulation if a cell in it ignited in the last 30 minutes (the
    simulator's flaming time). Real pixels can stay hot for longer, which makes real distances shorter.
  * Weather is taken from the nearest of four reanalysis points.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.ndimage import map_coordinates
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .config import FuelBed, GridSpec, Spotting
from .landscape import Landscape
from .realdata import DATA_DIR, SITES, UTM, landscape_from_layers, weather_window
from .region import load_layers
from .sim import FireSim

PIXEL_M = 375.0                                               # VIIRS I-band pixel at nadir
RINGS_M = np.array([0.0, 250.0, 500.0, 750.0, 1000.0, 1500.0, 2000.0, 3000.0])
OVERFLOW_M = 6000.0                                           # simulated pixels beyond the last ring go here
IST = pd.Timedelta(hours=5, minutes=30)                       # the weather tables are in local time
GRID = GridSpec(rows=96, cols=96)                             # 9.6 km: room for 3 km of travel either way


def load_detections(path=None) -> pd.DataFrame:
    """VIIRS vegetation-fire detections, low confidence dropped, with UTM coordinates and an overpass number."""
    d = pd.read_csv(path or DATA_DIR / "fires_viirs.csv", dtype={"acq_time": str})
    d = d[(d["type"] == 0) & (d["confidence"] != "l")].copy()
    d["t"] = pd.to_datetime(d["acq_date"] + " " + d["acq_time"].str.zfill(4), format="%Y-%m-%d %H%M")   # UTC
    x, y = Transformer.from_crs(4326, UTM, always_xy=True).transform(d["longitude"].to_numpy(), d["latitude"].to_numpy())
    d["x"], d["y"] = x, y
    return with_passes(d[["t", "x", "y"]])


def with_passes(d: pd.DataFrame, gap_min: float = 20.0) -> pd.DataFrame:
    """Sorted by time, with detections less than `gap_min` apart numbered as one overpass."""
    d = d.sort_values("t").reset_index(drop=True)
    d["pass"] = (d["t"].diff().dt.total_seconds().fillna(np.inf) > gap_min * 60.0).cumsum()
    return d


def _clusters(xy: np.ndarray, link_m: float) -> np.ndarray:
    if len(xy) == 1:
        return np.zeros(1, dtype=int)
    pairs = cKDTree(xy).query_pairs(link_m, output_type="ndarray")
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(xy), len(xy)))
    return connected_components(graph, directed=False)[1]


@dataclass
class Pair:
    """One fire on one pass (`a`), and what the next pass saw within the search radius (`b`)."""
    t1: pd.Timestamp          # UTC
    dt_h: float
    a: np.ndarray             # (n, 2) UTM metres
    b: np.ndarray
    dist: np.ndarray          # distance of each later detection from the nearest earlier one


def growth_pairs(d: pd.DataFrame, min_h: float = 6.0, max_h: float = 30.0, link_m: float = 800.0,
                 rings: np.ndarray = RINGS_M) -> tuple[list[Pair], int]:
    """Fires seen again on the first later pass that has a detection inside the last ring.

    Also returns how many (fire, later pass) combinations were looked at, which is what the count of
    unrelated fires has to be scaled by.
    """
    groups = [(g["t"].iloc[0], g[["x", "y"]].to_numpy()) for _, g in d.groupby("pass")]
    out, looked = [], 0
    for i, (t1, xy) in enumerate(groups):
        labels = _clusters(xy, link_m)
        for c in np.unique(labels):
            a = xy[labels == c]
            tree = cKDTree(a)
            for t2, later in groups[i + 1:]:
                dt = (t2 - t1).total_seconds() / 3600.0
                if dt < min_h:
                    continue
                if dt > max_h:
                    break
                looked += 1
                dist = tree.query(later)[0]
                near = dist < rings[-1]
                if near.any():
                    out.append(Pair(t1, dt, a, later[near], dist[near]))
                    break
    return out, looked


def background_per_km2(d: pd.DataFrame, lo_h: float = 120.0, hi_h: float = 216.0, link_m: float = 800.0,
                       rings: np.ndarray = RINGS_M) -> np.ndarray:
    """Detections per fire per later pass per km2, ring by ring, on passes 5 to 9 days later.

    A fire does not burn for a week here, so these are other fires that happen to be near: the chance rate.
    """
    groups = [(g["t"].iloc[0], g[["x", "y"]].to_numpy()) for _, g in d.groupby("pass")]
    counts, looked = np.zeros(len(rings) - 1), 0
    for i, (t1, xy) in enumerate(groups):
        labels = _clusters(xy, link_m)
        trees = [cKDTree(xy[labels == c]) for c in np.unique(labels)]
        for t2, later in groups[i + 1:]:
            dt = (t2 - t1).total_seconds() / 3600.0
            if dt < lo_h:
                continue
            if dt > hi_h:
                break
            for tree in trees:
                counts += np.histogram(tree.query(later)[0], rings)[0]
                looked += 1
    return counts / max(looked, 1) / ring_area_km2(rings)


def ring_area_km2(rings: np.ndarray = RINGS_M) -> np.ndarray:
    return np.pi * (rings[1:] ** 2 - rings[:-1] ** 2) / 1e6


def observed_rings(pairs: list[Pair], looked: int, background: np.ndarray, rings: np.ndarray = RINGS_M) -> dict:
    """Later detections per ring, the number expected from unrelated fires, and what is left."""
    seen = sum((np.histogram(p.dist, rings)[0] for p in pairs), np.zeros(len(rings) - 1))
    chance = background * ring_area_km2(rings) * looked
    return {"seen": seen, "chance": chance, "excess": np.clip(seen - chance, 0.0, None)}


def ring_quantile(counts: np.ndarray, q: float, edges: np.ndarray) -> float:
    """Quantile of a ring histogram, spreading each ring's count evenly across the ring."""
    counts = np.asarray(counts, dtype=float)
    total = counts.sum()
    if total <= 0:
        return float("nan")
    cum = np.concatenate([[0.0], np.cumsum(counts)]) / total
    k = min(int(np.searchsorted(cum, q, side="right")) - 1, len(counts) - 1)
    share = 0.0 if counts[k] == 0 else (q - cum[k]) / (cum[k + 1] - cum[k])
    return float(edges[k] + share * (edges[k + 1] - edges[k]))


# ---- the simulator's side ------------------------------------------------------------------------
def landscape_at(cx: float, cy: float, grid: GridSpec = GRID, layers: dict | None = None) -> Landscape:
    """Terrain centred on a UTM point, from the 1 km regional layers interpolated to the grid's cells."""
    layers = layers or load_layers()
    meta = layers["meta"]
    x = cx + (np.arange(grid.cols) - (grid.cols - 1) / 2.0) * grid.cell_m
    y = cy - (np.arange(grid.rows) - (grid.rows - 1) / 2.0) * grid.cell_m          # row 0 is the north edge
    cf = (x - meta["origin_xy"][0]) / meta["cell_m"] - 0.5
    rf = (meta["origin_xy"][1] - y) / meta["cell_m"] - 0.5
    at = np.meshgrid(rf, cf, indexing="ij")
    elevation = map_coordinates(np.nan_to_num(layers["elevation"]), at, order=1, mode="nearest")
    cover = np.stack([map_coordinates(np.nan_to_num(c), at, order=1, mode="nearest") for c in layers["cover"]])
    return landscape_from_layers(elevation, cover, grid, f"region:{cx:.0f},{cy:.0f}")


def cells_of(xy: np.ndarray, cx: float, cy: float, grid: GridSpec = GRID) -> np.ndarray:
    col = np.rint((xy[:, 0] - cx) / grid.cell_m + (grid.cols - 1) / 2.0).astype(int)
    row = np.rint((cy - xy[:, 1]) / grid.cell_m + (grid.rows - 1) / 2.0).astype(int)
    return np.column_stack([np.clip(row, 0, grid.rows - 1), np.clip(col, 0, grid.cols - 1)])


def nearest_site(cx: float, cy: float) -> str:
    to_utm = Transformer.from_crs(4326, UTM, always_xy=True)
    where = {s: to_utm.transform(v["lon"], v["lat"]) for s, v in SITES.items()}
    return min(where, key=lambda s: np.hypot(where[s][0] - cx, where[s][1] - cy))


def weather_for(site: str, t1_utc: pd.Timestamp, steps: int):
    """The recorded weather from the pass onward, or None if the table has a gap in that stretch."""
    from .scenarios import _site                              # the same table and reference the scorecards use
    _, df, reference, *_ = _site(site)
    times = df["time"].to_numpy()
    local = np.datetime64((t1_utc + IST).floor("h"))
    i = int(np.searchsorted(times, local))
    hours = int(np.ceil(steps / 6.0)) + 1
    if i >= len(times) or times[i] != local or i + hours >= len(times):
        return None
    if times[i + hours] - times[i] != np.timedelta64(hours, "h"):
        return None
    return weather_window(df, i, steps, reference)


def active_pixel_distances(sim: FireSim, a: np.ndarray, cx: float, cy: float, rng: np.random.Generator,
                           active_min: float = 30.0) -> np.ndarray:
    """Distance from the earlier detections to each satellite-sized pixel the simulated fire is active in.

    Active = holding a cell that ignited within `active_min` of the end. If the fire stopped earlier, the
    last cells to ignite are used: that is where a sensor would still find it, if anywhere.
    """
    grid = sim.land.grid
    last = min(sim.time_min, float(sim.ign[np.isfinite(sim.ign)].max()))
    rows, cols = np.nonzero(np.isfinite(sim.ign) & (sim.ign > last - active_min))
    x = cx + (cols - (grid.cols - 1) / 2.0) * grid.cell_m
    y = cy - (rows - (grid.rows - 1) / 2.0) * grid.cell_m
    ox, oy = rng.uniform(0.0, PIXEL_M, size=2)                # the pixel grid does not line up between passes
    pix = np.unique(np.column_stack([np.floor((x - ox) / PIXEL_M), np.floor((y - oy) / PIXEL_M)]), axis=0)
    centres = np.column_stack([ox + (pix[:, 0] + 0.5) * PIXEL_M, oy + (pix[:, 1] + 0.5) * PIXEL_M])
    return cKDTree(a).query(centres)[0]


def simulate_pair(pair: Pair, r_ref: float, seed: int = 0, grid: GridSpec = GRID, spotting: bool = True,
                  active_min: float = 30.0, layers: dict | None = None) -> dict | None:
    """Run one recorded fire from its first pass to its next and measure it as the satellite would."""
    cx, cy = (float(v) for v in pair.a.mean(axis=0))
    steps = max(int(round(pair.dt_h * 60.0 / grid.dt_min)), 1)
    site = nearest_site(cx, cy)
    weather = weather_for(site, pair.t1, steps)
    if weather is None:
        return None
    land = landscape_at(cx, cy, grid, layers)
    starts = []
    for r, c in cells_of(pair.a, cx, cy, grid):
        if not land.burnable[r, c]:                           # the pixel centre fell on water or bare ground
            rr, cc = np.nonzero(land.burnable)
            if len(rr) == 0:
                return None
            k = int(np.argmin(np.hypot(rr - r, cc - c)))
            r, c = int(rr[k]), int(cc[k])
        starts.append((int(r), int(c)))
    sim = FireSim(land, weather, starts, fuel=FuelBed(r_ref=r_ref), spotting=Spotting() if spotting else None, seed=seed)
    for _ in range(steps):
        sim.step()
    dist = active_pixel_distances(sim, pair.a, cx, cy, np.random.default_rng(seed), active_min)
    edges = np.concatenate([RINGS_M, [OVERFLOW_M]])
    return {"rings": np.histogram(np.clip(dist, 0.0, OVERFLOW_M - 1.0), edges)[0], "pixels": int(len(dist)),
            "burned_ha": float(sim.burned.sum() * grid.cell_ha), "site": site,
            "wind_ms": float(weather.wind_speed.mean()), "moisture_shift": float(weather.moisture_shift.mean())}
