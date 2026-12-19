"""Read a dataset we did not make into the simulator's own terms.

Three steps, each of which can be looked at on its own:

    inventory(folder)            every file: what kind it is, its shape or columns, what it probably holds
    propose_mapping(folder)      a first guess of which file is which input, for a person to confirm
    load(folder, mapping)        cleaned layers, weather, ignitions and units, with a data-quality report

The mapping is a small YAML file. It holds names, units and orientation, never a model value:

    layers:
      elevation: {file: terrain/elevation.tif}                 # metres
      density:   {file: terrain/vegetation.csv, scale: 0.01}   # to a 0..1 fraction
      moisture:  {file: terrain/moisture.json, key: grid, scale: 0.01}
      value:     {file: terrain/assets.npy}                    # optional
    weather:
      file: weather/weather.csv
      time: timestamp
      dayfirst: true
      temperature: temp_c                                      # optional; with humidity and rain, for the risk model
      humidity: rh_pct
      wind_speed: {column: wind, unit_column: unit, unit_scales: {"km/h": 0.27778, "m/s": 1.0}}
      wind_from:  {column: wind_dir_deg, blows_to: false}
    ignitions: {file: scenarios/ignitions.json, scenario: scenario, row: row, col: col, minute: minute}
    units:
      file: resources/units.csv
      id: unit_id
      kind: type
      row: row
      col: col
      speed: {column: speed_kmh, scale: 1.66667}               # to cells per 10-minute step
      capacity: capacity
      cooldown: {column: cooldown_min, scale: 0.1}             # to steps
      air_kinds: [helicopter]

A layer spec may also carry `offset`, `flip` (ud, lr or transpose) and `band` (GeoTIFF).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .config import GridSpec
from .dataquality import Report, check_grid, check_table
from .env import CREW, HELI, UnitSpec
from .landscape import Landscape, Weather

MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "?", "missing"}
BOUNDS = {"elevation": (-500.0, 9000.0), "density": (0.0, 1.0), "moisture": (0.0, 1.0), "value": (0.0, 1e12)}
ROLE_WORDS = {
    "elevation": ("elev", "dem", "height", "altitude"),
    "density": ("veg", "fuel_load", "density", "ndvi", "canopy", "biomass"),
    "moisture": ("moist", "wetness"),
    "value": ("value", "asset", "settle", "population", "infra"),
    "weather": ("weather", "wind", "meteo", "climate"),
    "ignitions": ("ignit", "scenario", "start"),
    "units": ("unit", "resource", "crew", "station", "fleet"),
    "fires": ("histor", "fire", "burn", "incident"),
}
SPEED_UNITS = {"km/h": 0.27778, "kmh": 0.27778, "kph": 0.27778, "m/s": 1.0, "ms": 1.0, "mph": 0.44704, "knots": 0.51444}


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _numeric_grid(obj) -> np.ndarray | None:
    """A rectangular list of lists of numbers (null allowed) as a float array, else None."""
    if not (isinstance(obj, list) and obj and all(isinstance(r, list) for r in obj)):
        return None
    if len({len(r) for r in obj}) != 1:
        return None
    try:
        return np.array([[np.nan if v is None else float(v) for v in r] for r in obj], dtype=float)
    except (TypeError, ValueError):
        return None


def read_any(path: Path):
    """What a file holds: ('grid', array), ('grids', {name: array}), ('table', DataFrame) or ('other', note)."""
    path = Path(path)
    ext = path.suffix.lower()
    try:
        if ext == ".npy":
            return "grid", np.load(path, allow_pickle=False).astype(float)
        if ext == ".npz":
            with np.load(path, allow_pickle=False) as z:
                return "grids", {k: z[k].astype(float) for k in z.files}
        if ext in (".tif", ".tiff"):
            import rasterio
            with rasterio.open(path) as src:
                bands = src.read().astype(float)
                if src.nodata is not None:
                    bands[bands == src.nodata] = np.nan
            return ("grid", bands[0]) if len(bands) == 1 else ("grids", {f"band{i + 1}": b for i, b in enumerate(bands)})
        if ext in (".json", ".geojson"):
            obj = json.loads(path.read_text(encoding="utf-8-sig"))
            g = _numeric_grid(obj)
            if g is not None:
                return "grid", g
            if isinstance(obj, list) and obj and all(isinstance(r, dict) for r in obj):
                return "table", pd.DataFrame(obj)
            if isinstance(obj, dict):
                grids = {k: g for k, v in obj.items() if (g := _numeric_grid(v)) is not None}
                if grids:
                    return "grids", grids
                for v in obj.values():
                    if isinstance(v, list) and v and all(isinstance(r, dict) for r in v):
                        return "table", pd.DataFrame(v)
            return "other", "JSON that is neither a grid nor a table"
        if ext in (".xlsx", ".xls"):
            return "table", pd.read_excel(path)
        if ext == ".parquet":
            return "table", pd.read_parquet(path)
        if ext in (".csv", ".tsv", ".txt"):
            raw = pd.read_csv(path, header=None, sep=None, engine="python", dtype=str, keep_default_na=False,
                              encoding="utf-8-sig")
            cells = raw.to_numpy()
            blank = np.vectorize(lambda s: str(s).strip().lower() in MISSING)(cells)
            nums = pd.to_numeric(pd.Series(cells.ravel()), errors="coerce").to_numpy().reshape(cells.shape)
            filled = ~blank
            if cells.shape[0] >= 8 and cells.shape[1] >= 8 and filled.any() \
                    and np.isfinite(nums[filled]).mean() >= 0.98 and np.isfinite(nums[0][filled[0]]).all():
                return "grid", np.where(blank, np.nan, nums)
            return "table", pd.read_csv(path, sep=None, engine="python", encoding="utf-8-sig")
    except Exception as e:                                   # a file we cannot read is reported, not fatal
        if ext == ".txt":
            return "other", "plain text, not a table"
        return "other", f"could not be read: {type(e).__name__}: {e}"
    return "other", "not a format we read"


def guess_role(name: str) -> str | None:
    """What a file probably holds, from its own name first and its folder second."""
    path = Path(name)
    for low in (path.stem.lower(), path.as_posix().lower()):
        for role, words in ROLE_WORDS.items():
            if any(w in low for w in words):
                return role
    return None


def inventory(folder: Path) -> list[dict]:
    """Every file under the folder, with what it is. Files whose name starts with '_' or 'mapping' are ours."""
    folder = Path(folder)
    out = []
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.name.startswith("_") or p.name.startswith("mapping"):
            continue
        kind, obj = read_any(p)
        rec = {"file": p.relative_to(folder).as_posix(), "bytes": p.stat().st_size, "sha256": sha256(p), "kind": kind,
               "guess": guess_role(p.relative_to(folder).as_posix())}
        if kind == "grid":
            rec["shape"] = list(obj.shape)
            rec["range"] = [float(np.nanmin(obj)), float(np.nanmax(obj))] if np.isfinite(obj).any() else None
            rec["missing"] = int(np.isnan(obj).sum())
        elif kind == "grids":
            rec["shape"] = {k: list(v.shape) for k, v in obj.items()}
            first = next(iter(obj.values()))
            rec["range"] = [float(np.nanmin(first)), float(np.nanmax(first))] if np.isfinite(first).any() else None
        elif kind == "table":
            rec["rows"], rec["columns"] = int(len(obj)), [str(c) for c in obj.columns]
        else:
            rec["note"] = obj
        out.append(rec)
    return out


def _column(columns, *words) -> str | None:
    for c in columns:
        low = str(c).lower()
        if all(w in low for w in words):
            return str(c)
    return None


def propose_mapping(folder: Path) -> dict:
    """A first guess from file names, column names and value ranges. A person must read it before it is used."""
    folder = Path(folder)
    inv = inventory(folder)
    m: dict = {"layers": {}}
    for rec in inv:
        role = rec["guess"]
        if role in BOUNDS and rec["kind"] in ("grid", "grids") and role not in m["layers"]:
            spec = {"file": rec["file"]}
            if rec["kind"] == "grids":
                spec["key"] = next(iter(rec["shape"]))
            rng = rec.get("range")
            if role in ("density", "moisture") and rng and rng[1] > 1.5:
                spec["scale"] = 0.01                         # stored as per cent
            m["layers"][role] = spec
        elif rec["kind"] == "table" and role == "weather" and "weather" not in m:
            cols = rec["columns"]
            speed = _column(cols, "wind", "speed") or _column(cols, "wind", "kmh") or _column(cols, "wind")
            w = {"file": rec["file"], "time": _column(cols, "time") or _column(cols, "date"),
                 "wind_speed": {"column": speed}, "wind_from": {"column": _column(cols, "dir")}}
            for key, words in (("temperature", ("temp",)), ("humidity", ("rh",)), ("humidity", ("humid",)), ("rain", ("rain",)),
                               ("rain", ("precip",))):
                if key not in w and _column(cols, *words):
                    w[key] = _column(cols, *words)
            unit_col = _column(cols, "unit")
            if unit_col:
                w["wind_speed"].update(unit_column=unit_col, unit_scales={"km/h": 0.27778, "m/s": 1.0})
            elif speed and any(k in speed.lower() for k in ("kmh", "km/h", "kph")):
                w["wind_speed"]["scale"] = 0.27778
            m["weather"] = w
        elif rec["kind"] == "table" and role == "ignitions" and "ignitions" not in m:
            cols = rec["columns"]
            m["ignitions"] = {"file": rec["file"], "scenario": _column(cols, "scen"), "row": _column(cols, "row"),
                              "col": _column(cols, "col"), "minute": _column(cols, "min")}
        elif rec["kind"] == "table" and role == "units" and "units" not in m:
            cols = rec["columns"]
            speed = _column(cols, "speed")
            cool = _column(cols, "cool")
            m["units"] = {"file": rec["file"], "id": _column(cols, "id"), "kind": _column(cols, "type") or _column(cols, "kind"),
                          "row": _column(cols, "row"), "col": _column(cols, "col"),
                          "speed": {"column": speed, "scale": 1.66667 if speed and "km" in speed.lower() else 1.0},
                          "capacity": _column(cols, "capac"),
                          "cooldown": {"column": cool, "scale": 0.1 if cool and "min" in cool.lower() else 1.0},
                          "air_kinds": ["helicopter", "heli", "aircraft", "air"]}
        elif rec["kind"] == "table" and role == "fires" and "fires" not in m:
            m["fires"] = {"file": rec["file"]}
            for key in ("row", "col"):
                if _column(rec["columns"], key):
                    m["fires"][key] = _column(rec["columns"], key)
    return m


@dataclass
class Loaded:
    land: Landscape
    weather: Weather
    scenarios: dict                      # name -> (first ignitions, later events)
    units: list                          # (UnitSpec, (row, col))
    reports: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    tables: dict = field(default_factory=dict)       # cleaned tables we do not simulate with, e.g. historical fires


def _layer(folder: Path, spec: dict, name: str, grid: GridSpec):
    kind, obj = read_any(folder / spec["file"])
    if kind == "grids":
        obj = obj[spec.get("key") or next(iter(obj))]
    elif kind == "table":                                    # one row per cell
        obj = obj.pivot(index=spec["row"], columns=spec["col"], values=spec["value"]).to_numpy(dtype=float)
    elif kind != "grid":
        raise ValueError(f"{name}: {spec['file']} {obj}")
    arr = np.asarray(obj, dtype=float) * float(spec.get("scale", 1.0)) + float(spec.get("offset", 0.0))
    flip = spec.get("flip")
    arr = {"ud": np.flipud, "lr": np.fliplr, "transpose": np.transpose}.get(flip, lambda a: a)(arr)
    if arr.shape != grid.shape:
        raise ValueError(f"{name}: {spec['file']} is {arr.shape}, the grid is {grid.shape}")
    lo, hi = BOUNDS[name]
    outside = float(((arr < lo) | (arr > hi))[np.isfinite(arr)].mean()) if np.isfinite(arr).any() else 1.0
    if outside > 0.2:                                        # a wrong unit or the wrong file, not a few bad cells
        raise ValueError(f"{name}: {100 * outside:.0f} % of {spec['file']} lies outside {lo} to {hi} after scaling by "
                         f"{spec.get('scale', 1.0)}. Check the unit in the mapping.")
    return check_grid(arr, f"layer: {name} ({spec['file']})", low=lo, high=hi)


def _number_spec(spec) -> tuple[str, float]:
    return (spec, 1.0) if isinstance(spec, str) else (spec["column"], float(spec.get("scale", 1.0)))


def _weather(folder: Path, spec: dict, steps: int, grid: GridSpec):
    kind, df = read_any(folder / spec["file"])
    if kind != "table":
        raise ValueError(f"weather: {spec['file']} is not a table")
    notes = []
    rep_pre = Report(f"weather ({spec['file']}): before cleaning", rows_in=len(df), rows_out=len(df))
    t = pd.to_datetime(df[spec["time"]].astype(str).str.strip(), format="mixed", dayfirst=bool(spec.get("dayfirst")),
                       errors="coerce")
    if t.isna().any():
        rep_pre.add("time not readable", spec["time"], int(t.isna().sum()), "row dropped")
    ws = spec["wind_speed"]
    speed = pd.to_numeric(df[ws["column"]], errors="coerce")
    if ws.get("unit_column"):
        units = df[ws["unit_column"]].astype(str).str.strip().str.lower()
        scales = {str(k).lower(): float(v) for k, v in ws.get("unit_scales", SPEED_UNITS).items()}
        factor = units.map(scales)
        unknown = factor.isna() & speed.notna()
        if unknown.any():
            rep_pre.add("unit not recognised", ws["unit_column"], int(unknown.sum()), "value set to missing")
        counts = units[factor.notna()].value_counts()
        if len(counts) > 1:
            rep_pre.add("mixed units in one column", ws["column"], int(counts.iloc[1:].sum()),
                        f"converted to m/s row by row ({', '.join(f'{k}: {v}' for k, v in counts.items())})")
        speed = speed * factor
    else:
        speed = speed * float(ws.get("scale", 1.0))
    wd = spec["wind_from"]
    direction = pd.to_numeric(df[wd["column"]], errors="coerce")
    if wd.get("blows_to"):
        direction = direction + 180.0
    wrapped = direction.notna() & ((direction < 0) | (direction >= 360))
    if wrapped.any():
        rep_pre.add("direction outside 0 to 360", wd["column"], int(wrapped.sum()), "wrapped into 0 to 360")
    direction = direction % 360.0
    clean = pd.DataFrame({"time": t, "wind_speed": speed, "wind_from": direction})[t.notna()]
    rep_pre.rows_out = len(clean)
    step = clean["time"].sort_values().diff().dropna().mode()
    step = step.iloc[0] if len(step) else pd.Timedelta(minutes=grid.dt_min)
    clean, rep = check_table(clean, f"weather ({spec['file']})", required=("time", "wind_speed", "wind_from"),
                             ranges={"wind_speed": (0.0, 60.0), "wind_from": (0.0, 360.0)}, key=["time"], time_col="time",
                             expect_step=step, fill={"wind_speed": "interpolate", "wind_from": "interpolate"},
                             spike={"wind_speed": 15.0})
    clean = clean.set_index("time").sort_index()
    ticks = pd.date_range(clean.index[0], periods=steps, freq=pd.Timedelta(minutes=grid.dt_min))
    speed10 = clean["wind_speed"].reindex(clean.index.union(ticks)).interpolate("time").reindex(ticks).ffill().bfill()
    dir10 = clean["wind_from"].reindex(clean.index.union(ticks)).ffill().reindex(ticks).ffill().bfill()
    covered = int((ticks <= clean.index[-1]).sum())
    if covered < steps:
        notes.append(f"Weather covers {covered} of {steps} steps; the last value is held for the rest.")
    notes.append(f"Weather rows are {step} apart; wind speed is interpolated to {grid.dt_min:.0f}-minute steps, "
                 "direction holds until the next reading.")
    weather = Weather(speed10.to_numpy(dtype=float), dir10.to_numpy(dtype=float), np.zeros(steps))
    return weather, [rep_pre, rep], notes


def _units(folder: Path, spec: dict, grid: GridSpec):
    kind, df = read_any(folder / spec["file"])
    if kind != "table":
        raise ValueError(f"units: {spec['file']} is not a table")
    notes = []
    sp_col, sp_scale = _number_spec(spec["speed"])
    cd_col, cd_scale = _number_spec(spec["cooldown"])
    cap_col = spec["capacity"]
    t = pd.DataFrame({"id": df[spec["id"]], "kind": df[spec["kind"]].astype(str).str.strip().str.lower(),
                      "row": df[spec["row"]], "col": df[spec["col"]], "speed": df[sp_col], "capacity": df[cap_col],
                      "cooldown": df[cd_col]})
    t, rep = check_table(t, f"units ({spec['file']})", required=("id", "kind", "row", "col"),
                         ranges={"row": (0, grid.rows - 1), "col": (0, grid.cols - 1), "speed": (0.01, 400.0),
                                 "capacity": (1, 10_000), "cooldown": (0, 10_000)}, key=["id"])
    for col in ("speed", "capacity", "cooldown"):            # a gap is filled from units of the same kind in this file
        gap = t[col].isna()
        if gap.any():
            t[col] = t[col].fillna(t.groupby("kind")[col].transform("median")).fillna(t[col].median())
            rep.add("missing value", col, int(gap.sum()), "filled with the median of the same kind of unit in this file")
    bad = t["row"].isna() | t["col"].isna()
    if bad.any():
        rep.add("no usable position", "row, col", int(bad.sum()), "unit dropped")
        t = t[~bad]
    rep.rows_out = len(t)
    air = {str(k).lower() for k in spec.get("air_kinds", [])}
    units = []
    for r in t.itertuples():
        like = HELI if r.kind in air else CREW               # what their data does not say is taken from our own units
        s = UnitSpec(kind=r.kind, speed=float(r.speed) * sp_scale, capacity=int(round(r.capacity)),
                     cooldown_steps=int(round(float(r.cooldown) * cd_scale)), actions_per_step=like.actions_per_step,
                     air=like.air, move_in_cooldown=like.move_in_cooldown, attack_max_rate=like.attack_max_rate)
        units.append((s, (int(r.row), int(r.col))))
    notes.append("Actions per step, whether a unit can move while it rests, and the fire intensity it can attack are not "
                 "in the dataset; they are taken from our own crew and helicopter.")
    return units, rep, notes


def _ignitions(folder: Path, spec: dict, land: Landscape, grid: GridSpec):
    kind, df = read_any(folder / spec["file"])
    if kind != "table":
        raise ValueError(f"ignitions: {spec['file']} is not a table")
    name_col = spec.get("scenario")
    t = pd.DataFrame({"scenario": df[name_col].astype(str) if name_col else "S1", "row": df[spec["row"]],
                      "col": df[spec["col"]], "minute": df[spec["minute"]] if spec.get("minute") else 0})
    t, rep = check_table(t, f"ignitions ({spec['file']})", required=("scenario", "row", "col"),
                         ranges={"row": (0, grid.rows - 1), "col": (0, grid.cols - 1), "minute": (0, 100_000)},
                         key=["scenario", "row", "col", "minute"])
    bad = t["row"].isna() | t["col"].isna()
    if bad.any():
        rep.add("outside the grid", "row, col", int(bad.sum()), "ignition dropped")
        t = t[~bad]
    t["minute"] = t["minute"].fillna(0)
    rows, cols = t["row"].astype(int).to_numpy(), t["col"].astype(int).to_numpy()
    dead = ~land.burnable[rows, cols]
    if dead.any():
        rep.add("on a cell that cannot burn", "row, col", int(dead.sum()), "ignition dropped")
        t = t[~dead]
    rep.rows_out = len(t)
    scenarios = {}
    for name, part in t.groupby("scenario", sort=True):
        part = part.sort_values(["minute", "row", "col"])
        first = [(int(r.row), int(r.col)) for r in part.itertuples() if r.minute < grid.dt_min]
        later = [(int(round(r.minute / grid.dt_min)), "ignite", (int(r.row), int(r.col)))
                 for r in part.itertuples() if r.minute >= grid.dt_min]
        if first:
            scenarios[str(name)] = (first, later)
    return scenarios, rep


def load(folder: Path, mapping: dict, steps: int = 96, grid: GridSpec | None = None) -> Loaded:
    """Everything the simulator needs, cleaned, with the report of what was found."""
    folder, grid = Path(folder), grid or GridSpec()
    reports, notes, layers = [], [], {}
    for name in ("elevation", "density", "moisture", "value"):
        if name in mapping.get("layers", {}):
            layers[name], rep = _layer(folder, mapping["layers"][name], name, grid)
            reports.append(rep)
    missing = [n for n in ("elevation", "density", "moisture") if n not in layers]
    if missing:
        raise ValueError(f"the mapping names no file for: {missing}")
    burnable = layers["density"] > 0.05
    notes.append("A cell is taken as burnable when its vegetation density is above 0.05. The dataset does not say.")
    if "value" not in layers:
        layers["value"] = np.zeros(grid.shape)
        notes.append("No layer of what is at risk; value lost is reported as zero.")
    land = Landscape(elevation=layers["elevation"], density=layers["density"], moisture=layers["moisture"],
                     burnable=burnable, value=layers["value"], passable=np.ones(grid.shape, dtype=bool), grid=grid,
                     source=str(folder.name))
    weather, wrep, wnotes = _weather(folder, mapping["weather"], steps, grid)
    reports += wrep
    notes += wnotes
    units, urep, unotes = _units(folder, mapping["units"], grid)
    reports.append(urep)
    notes += unotes
    scenarios, irep = _ignitions(folder, mapping["ignitions"], land, grid)
    reports.append(irep)
    tables = {}
    kind, wdf = read_any(folder / mapping["weather"]["file"])         # plain means of the optional weather columns
    means = {}
    for key in ("temperature", "humidity", "rain"):
        col = mapping["weather"].get(key)
        if col and kind == "table" and col in wdf.columns:
            means[key] = float(pd.to_numeric(wdf[col], errors="coerce").mean())
    tables["weather_means"] = means
    if "fires" in mapping:
        kind, df = read_any(folder / mapping["fires"]["file"])
        if kind == "table":
            key = list(df.columns)
            tables["fires"], rep = check_table(df, f"historical fires ({mapping['fires']['file']})", key=key)
            blank = int(tables["fires"].isna().any(axis=1).sum())
            if blank:
                rep.add("row with a missing value", "any", blank, "kept; the value stays missing")
            reports.append(rep)
    return Loaded(land=land, weather=weather, scenarios=scenarios, units=units, reports=reports, notes=notes, tables=tables)
