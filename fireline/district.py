"""The whole Nilgiris district at 100 m: cut a working sheet around any point.

The simulator works on a 64 x 64 sheet of 100 m cells. Until now there were four such sheets. This
module reads the district store written by scripts/fetch_district_data.py and cuts the same kind of
sheet around any latitude and longitude in the district, with the roads, water and named places
that lie on it. Everything here works offline.

Weather comes from the nearest of the four places we hold eight dry seasons of hourly weather for.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from pyproj import Transformer

from .config import GridSpec, Spotting
from .env import CREW, HELI, Scenario
from .landscape import Landscape
from .realdata import DATA_DIR, SITES, UTM, landscape_from_layers, weather_window

STORE = DATA_DIR / "district_100m.npz"
PLACES = DATA_DIR / "district_places.json"
ROAD_NAMES = {0: "no road", 1: "track or path", 2: "minor road", 3: "main road"}


def have() -> bool:
    return STORE.exists()


@lru_cache(maxsize=1)
def load() -> dict:
    with np.load(STORE, allow_pickle=False) as z:
        out = {k: z[k] for k in z.files if k != "meta"}
        out["meta"] = json.loads(str(z["meta"]))
    out["places"] = json.loads(PLACES.read_text(encoding="utf-8")) if PLACES.exists() else []
    return out


@lru_cache(maxsize=1)
def _transformers():
    return Transformer.from_crs(4326, UTM, always_xy=True), Transformer.from_crs(UTM, 4326, always_xy=True)


def shape() -> tuple[int, int]:
    meta = load()["meta"]
    return int(meta["rows"]), int(meta["cols"])


def cell_of(lat: float, lon: float) -> tuple[int, int]:
    """District row and column of a point. May lie outside the district."""
    meta = load()["meta"]
    x, y = _transformers()[0].transform(lon, lat)
    return int((meta["origin_xy"][1] - y) // meta["cell_m"]), int((x - meta["origin_xy"][0]) // meta["cell_m"])


def latlon_of(row: float, col: float) -> tuple[float, float]:
    """Latitude and longitude of the centre of a district cell."""
    meta = load()["meta"]
    x = meta["origin_xy"][0] + (col + 0.5) * meta["cell_m"]
    y = meta["origin_xy"][1] - (row + 0.5) * meta["cell_m"]
    lon, lat = _transformers()[1].transform(x, y)
    return float(lat), float(lon)


def inside(lat: float, lon: float) -> bool:
    rows, cols = shape()
    r, c = cell_of(lat, lon)
    return 0 <= r < rows and 0 <= c < cols


def bounds() -> dict:
    """The corners of the district store, for a map."""
    rows, cols = shape()
    corners = [latlon_of(-0.5, -0.5), latlon_of(-0.5, cols - 0.5), latlon_of(rows - 0.5, -0.5), latlon_of(rows - 0.5, cols - 0.5)]
    return {"lat_min": min(c[0] for c in corners), "lat_max": max(c[0] for c in corners),
            "lon_min": min(c[1] for c in corners), "lon_max": max(c[1] for c in corners)}


def sheet_origin(lat: float, lon: float, n: int = 64) -> tuple[int, int]:
    """Top-left district cell of the n x n sheet centred on the point, moved inward at the district's edge.

    The rounding is the one scripts/fetch_real_data.py uses, so the four original places give their own sheets.
    """
    meta = load()["meta"]
    cell = meta["cell_m"]
    x, y = _transformers()[0].transform(lon, lat)
    x0 = round(x / cell) * cell - n * cell / 2
    y0 = round(y / cell) * cell + n * cell / 2
    rows, cols = shape()
    r0 = int(round((meta["origin_xy"][1] - y0) / cell))
    c0 = int(round((x0 - meta["origin_xy"][0]) / cell))
    return min(max(r0, 0), rows - n), min(max(c0, 0), cols - n)


def nearest_site(lat: float, lon: float) -> str:
    """The place whose recorded weather we use for this point."""
    to_utm = _transformers()[0]
    x, y = to_utm.transform(lon, lat)

    def far(site: str) -> float:
        sx, sy = to_utm.transform(SITES[site]["lon"], SITES[site]["lat"])
        return float(np.hypot(sx - x, sy - y))

    return min(SITES, key=far)


@dataclass
class Sheet:
    land: Landscape
    r0: int                         # district row of the sheet's top-left cell
    c0: int
    road: np.ndarray                # 0 none, 1 track or path, 2 minor road, 3 main road
    stream: np.ndarray
    water: np.ndarray               # a mapped water body touches the cell
    places: list = field(default_factory=list)       # named places on the sheet, with the sheet's own row and col
    weather_site: str = ""

    def cell(self, lat: float, lon: float) -> tuple[int, int]:
        """Row and column on this sheet of a point (may lie off the sheet)."""
        r, c = cell_of(lat, lon)
        return r - self.r0, c - self.c0

    def latlon(self, row: float, col: float) -> tuple[float, float]:
        return latlon_of(self.r0 + row, self.c0 + col)


def sheet(lat: float, lon: float, grid: GridSpec | None = None) -> Sheet:
    """The 64 x 64 working sheet around a point in the district."""
    if not inside(lat, lon):
        b = bounds()
        raise ValueError(f"({lat:.4f}, {lon:.4f}) is outside the district store "
                         f"(latitude {b['lat_min']:.2f} to {b['lat_max']:.2f}, longitude {b['lon_min']:.2f} to {b['lon_max']:.2f})")
    grid = grid or GridSpec()
    d = load()
    n = grid.rows
    r0, c0 = sheet_origin(lat, lon, n)
    rows, cols = slice(r0, r0 + n), slice(c0, c0 + n)
    cover = d["cover_pct"][:, rows, cols].astype(float) / 100.0
    land = landscape_from_layers(d["elevation"][rows, cols].astype(float), cover, grid, f"district:{lat:.4f},{lon:.4f}")
    here = [{**p, "row": p["row"] - r0, "col": p["col"] - c0} for p in d["places"]
            if r0 <= p["row"] < r0 + n and c0 <= p["col"] < c0 + n]
    blank = np.zeros((n, n), dtype=np.uint8)
    land.road = d.get("road", blank)[rows, cols]             # ground crews are faster along it (fireline/env.py)
    return Sheet(land=land, r0=r0, c0=c0, road=d.get("road", blank)[rows, cols], stream=d.get("stream", blank)[rows, cols].astype(bool),
                 water=d.get("water_osm", blank)[rows, cols].astype(bool), places=here, weather_site=nearest_site(lat, lon))


def nearest_place(lat: float, lon: float, kinds: tuple = ("city", "town", "village", "hamlet", "suburb")) -> dict | None:
    """The closest named place, with its distance in km and compass bearing from it to the point."""
    r, c = cell_of(lat, lon)
    best = None
    for p in load()["places"]:
        if p["kind"] in kinds and p["name"]:
            d = float(np.hypot(p["row"] - r, p["col"] - c)) / 10.0
            if best is None or d < best["km"]:
                bearing = float(np.degrees(np.arctan2(c - p["col"], p["row"] - r))) % 360.0
                best = {**p, "km": d, "bearing_deg": bearing}
    return best


def startable(land: Landscape) -> np.ndarray:
    """Cells where a fire can take hold: fuel that burns, and not a settlement."""
    return land.burnable & (land.density >= 0.5) & (land.value < 2.0)


def random_points(n: int, seed: int = 0) -> list[tuple[float, float]]:
    """n points in the district where a fire could start, for trying the system anywhere."""
    d = load()
    cover = d["cover_pct"].astype(float) / 100.0
    from .realdata import COVER_CLASSES, DENSITY
    density = sum(cover[k] * DENSITY[c] for k, c in enumerate(COVER_CLASSES))
    ok = np.argwhere((density >= 0.5) & (cover[COVER_CLASSES.index(80)] < 0.5))
    rng = np.random.default_rng(seed)
    return [latlon_of(int(r), int(c)) for r, c in ok[rng.choice(len(ok), size=n, replace=False)]]


def district_scenario(lat: float, lon: float, seed: int = 0, condition: str = "dry_day", n_crews: int = 4, n_helis: int = 1,
                      steps: int = 96, dispatch_delay: int = 6, spotting: bool = True, ignition_cell=None) -> Scenario:
    """A fire at a point anywhere in the district, under a recorded stretch of dry-season weather.

    The sheet is cut around the point. The fire starts in the cell under the point (or under `ignition_cell`,
    a cell of that sheet, when the fire has been marked more exactly), or in the nearest cell where a fire can take hold. Weather
    and the choice of day follow make_real_scenario for the nearest place we hold weather for; so do the
    conditions (dry_day, worst_days, two_fires, wind_turn, crew_lost) and the rule for where units wait.
    """
    from .scenarios import ON_WORST_DAYS, SURPRISE_STEP, _site, default_station, turn_wind
    sh = sheet(lat, lon)
    land = sh.land
    _, df, reference, dry, worst, _ = _site(sh.weather_site)
    rng = np.random.default_rng(20_000 + seed)
    start = int(rng.choice(worst if condition in ON_WORST_DAYS else dry))
    weather = weather_window(df, start, steps, reference)
    if condition == "wind_turn":
        weather = turn_wind(weather, SURPRISE_STEP, 90.0)
    base = default_station(land)
    ok = startable(land)
    if not ok.any():
        raise ValueError(f"nothing on the sheet around ({lat:.4f}, {lon:.4f}) can carry a fire")
    cells = np.argwhere(ok)
    r, c = ignition_cell if ignition_cell is not None else sh.cell(lat, lon)
    first = tuple(int(v) for v in cells[int(np.argmin(np.hypot(cells[:, 0] - r, cells[:, 1] - c)))])
    events = []
    if condition == "two_fires":
        far = cells[np.maximum(np.abs(cells[:, 0] - base[0]), np.abs(cells[:, 1] - base[1])) >= 8]
        pool = far if len(far) else cells
        events.append((steps // 4, "ignite", tuple(int(v) for v in pool[int(rng.integers(len(pool)))])))
    if condition == "crew_lost" and n_crews > 0:
        events.append((SURPRISE_STEP, "lose_unit", 0))
    units = [(CREW, base)] * n_crews + [(HELI, base)] * n_helis
    when = df["time"].iloc[start]
    return Scenario(name=f"district-{lat:.4f}-{lon:.4f}-{condition}-{seed}-{when:%Y%m%d%H}", land=land, weather=weather,
                    ignitions=[first], units=units, steps=steps, dispatch_delay=dispatch_delay, events=events,
                    spotting=Spotting() if spotting else None, seed=seed)
