"""Fire-risk model: the chance that a 1 km cell has a detected fire on a given day.

Inputs  static cell layers (terrain, land cover, distance to settlement and farmland),
        that day's weather and the dryness built up over the previous days,
        how often the cell burned in earlier years.
Target  a satellite fire detection in the cell on that day (NASA FIRMS, MODIS and VIIRS).

The model never sees the future: features for a day use weather up to that day and fire
history from earlier years only, and every evaluation trains on earlier years and tests on a
later one.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.ndimage import distance_transform_edt, uniform_filter

from .dataquality import Report, check_grid, check_table
from .realdata import COVER_CLASSES, DATA_DIR, SITES, fuel_moisture_1h
from .region import YEARS, cell_centres, cell_index, load_layers

# ---- cleaning rules (plain data, so the organisers' files can be given their own) -----------------
WEATHER_RULES = dict(
    required=("time", "temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m",
              "wind_gusts_10m", "precipitation"),
    ranges={"temperature_2m": (-10, 50), "relative_humidity_2m": (0, 100), "wind_speed_10m": (0, 60),
            "wind_direction_10m": (0, 360), "wind_gusts_10m": (0, 90), "precipitation": (0, 200)},
    key=("time",), time_col="time", expect_step="1h", spike={"temperature_2m": 12.0},
    fill={"temperature_2m": "interpolate", "relative_humidity_2m": "interpolate", "wind_speed_10m": "interpolate",
          "wind_direction_10m": "interpolate", "wind_gusts_10m": "interpolate", "precipitation": "zero"})
FIRE_RULES = dict(
    required=("latitude", "longitude", "acq_date", "acq_time", "satellite", "confidence", "frp", "type"),
    ranges={"latitude": (-90, 90), "longitude": (-180, 180), "frp": (0, 5000), "type": (0, 3)},
    key=("latitude", "longitude", "acq_date", "acq_time", "satellite"), time_col="acq_date",
    fill={"latitude": "drop", "longitude": "drop"})

SEASON_START = (1, 31)          # rows start here so that the 30-day dryness features are complete
WEATHER_FEATURES = ["tmax", "rh_min", "wind_afternoon", "gust_max", "fuel_moisture_min", "rain_today",
                    "rain_3d", "rain_7d", "rain_30d", "days_since_rain", "rh_min_3d", "tmax_3d", "day_of_year"]
STATIC_FEATURES = ["elevation", "relief", "slope", "sunward", "tree", "shrub", "grass", "crop", "built", "water",
                   "km_to_settlement", "km_to_farmland"]
HISTORY_FEATURES = ["fires_per_year_before", "fires_nearby_per_year_before"]
# What the satellites saw up to yesterday: known on the morning of the day being predicted.
RECENT_FEATURES = ["fires_yesterday_nearby", "fires_last_3_days_nearby"]
FEATURES = WEATHER_FEATURES + STATIC_FEATURES + HISTORY_FEATURES + RECENT_FEATURES


# ---- loading and cleaning ------------------------------------------------------------------------------
def clean_weather(site: str) -> tuple[pd.DataFrame, Report]:
    raw = pd.read_csv(DATA_DIR / f"{site}_weather.csv")
    return check_table(raw, f"weather: {site}", **WEATHER_RULES)


def clean_fires(sensor: str) -> tuple[pd.DataFrame, Report]:
    raw = pd.read_csv(DATA_DIR / f"fires_{sensor}.csv", dtype={"acq_time": str, "confidence": str})
    df, rep = check_table(raw, f"fire detections: {sensor}", **FIRE_RULES)
    n = len(df)
    df = df[df["type"].fillna(0) == 0]                       # 0 = presumed vegetation fire
    if len(df) < n:
        rep.add("not a vegetation fire (type other than 0)", "type", n - len(df), "row dropped")
    n = len(df)
    if sensor == "modis":
        df = df[pd.to_numeric(df["confidence"], errors="coerce") >= 30]
    else:
        df = df[df["confidence"].str.lower().isin(["n", "h", "nominal", "high"])]
    if len(df) < n:
        rep.add("low-confidence detection", "confidence", n - len(df), "row dropped")
    df = df.assign(sensor=sensor).reset_index(drop=True)
    rep.rows_out = len(df)
    return df, rep


def clean_layers() -> tuple[dict, list[Report]]:
    L = load_layers()
    reports = []
    for name, lo, hi in (("elevation", 0, 2700), ("relief", 0, 2000), ("slope", 0, 80), ("sunward", -1, 1)):
        L[name], rep = check_grid(L[name], f"layer: {name}", low=lo, high=hi)
        reports.append(rep)
    cover = L["cover"]
    total = cover.sum(axis=0)
    rep = Report("layer: land-cover shares", rows_in=int(total.size), rows_out=int(total.size))
    bad = np.abs(total - 1.0) > 0.05
    if bad.any():
        rep.add("shares do not add up to 1", "cover", int(bad.sum()), "left as is (reported)")
    reports.append(rep)
    return L, reports


# ---- features ------------------------------------------------------------------------------------------
def daily_weather(hourly: pd.DataFrame) -> pd.DataFrame:
    """One row per day from the cleaned hourly table."""
    h = hourly.copy()
    h["fuel_moisture"] = fuel_moisture_1h(h["relative_humidity_2m"], h["temperature_2m"], h["precipitation"])
    h["date"] = h["time"].dt.normalize()
    afternoon = h[h["time"].dt.hour.between(12, 16)]
    d = h.groupby("date").agg(tmax=("temperature_2m", "max"), rh_min=("relative_humidity_2m", "min"),
                              gust_max=("wind_gusts_10m", "max"), rain_today=("precipitation", "sum"),
                              fuel_moisture_min=("fuel_moisture", "min"), hours=("time", "size"))
    d["wind_afternoon"] = afternoon.groupby("date")["wind_speed_10m"].mean()
    d = d[d["hours"] >= 20].drop(columns="hours")            # a day with too few hours is not a day
    out = []
    for _, y in d.groupby(d.index.year):                      # rolling history never crosses from one year to the next
        y = y.copy()
        before = y["rain_today"].shift(1)                     # what had fallen by the morning
        for n in (3, 7, 30):
            y[f"rain_{n}d"] = before.rolling(n, min_periods=n).sum()
        wet = (y["rain_today"] > 1.0).to_numpy()
        since, run = np.empty(len(y)), 60.0
        for i in range(len(y)):
            since[i] = run
            run = 0.0 if wet[i] else min(run + 1.0, 60.0)
        y["days_since_rain"] = since
        y["rh_min_3d"] = y["rh_min"].rolling(3, min_periods=3).mean()
        y["tmax_3d"] = y["tmax"].rolling(3, min_periods=3).mean()
        out.append(y)
    d = pd.concat(out)
    d["day_of_year"] = d.index.day_of_year
    md = d.index.month * 100 + d.index.day
    return d[md >= SEASON_START[0] * 100 + SEASON_START[1]].dropna()


def static_features(L: dict) -> pd.DataFrame:
    frac = dict(zip(COVER_CLASSES, L["cover"]))
    km = L["meta"]["cell_m"] / 1000.0
    f = {"elevation": L["elevation"], "relief": L["relief"], "slope": L["slope"], "sunward": L["sunward"],
         "tree": frac[10], "shrub": frac[20], "grass": frac[30], "crop": frac[40], "built": frac[50], "water": frac[80],
         "km_to_settlement": distance_transform_edt(frac[50] < 0.10) * km,
         "km_to_farmland": distance_transform_edt(frac[40] < 0.20) * km}
    return pd.DataFrame({k: np.asarray(v, float).ravel() for k, v in f.items()})


def nearest_site(L: dict) -> np.ndarray:
    """Which cached weather series each cell uses (the nearest of our sites)."""
    lat, lon = cell_centres(L["meta"])
    names = list(SITES)
    d = np.stack([np.hypot((lat - SITES[s]["lat"]) * 111.0, (lon - SITES[s]["lon"]) * 109.0) for s in names])
    return np.argmin(d, axis=0).ravel()


def fire_days(fires: pd.DataFrame, L: dict) -> pd.DataFrame:
    """Distinct (date, cell) pairs with a detection."""
    r, c = cell_index(fires["latitude"], fires["longitude"], L["meta"])
    ok = r >= 0
    out = pd.DataFrame({"date": fires["acq_date"].to_numpy()[ok], "cell": (r[ok] * L["meta"]["cols"] + c[ok])})
    return out.drop_duplicates().reset_index(drop=True)


def history_features(fd: pd.DataFrame, L: dict, year: int) -> np.ndarray:
    """Fire-days per year in each cell, and in its 3 x 3 neighbourhood, over the years before `year`."""
    rows, cols = L["meta"]["rows"], L["meta"]["cols"]
    past = fd[(fd["date"].dt.year < year) & (fd["date"].dt.year >= YEARS[0])]
    n_years = year - YEARS[0]
    if n_years <= 0:
        return np.full((rows * cols, 2), np.nan)
    count = np.bincount(past["cell"].to_numpy(), minlength=rows * cols).reshape(rows, cols) / n_years
    near = uniform_filter(count, size=3, mode="constant") * 9.0
    return np.column_stack([count.ravel(), near.ravel()])


def build_year(year: int, weather: dict, static: pd.DataFrame, site_of_cell: np.ndarray, fd: pd.DataFrame, L: dict):
    """All cell-days of one season: features X, target y, and (date, cell) for each row."""
    names = list(SITES)
    days = sorted(set.intersection(*[set(weather[s].index[weather[s].index.year == year]) for s in names]))
    n_cells = len(static)
    hist = history_features(fd, L, year)
    stat = static[STATIC_FEATURES].to_numpy()
    burning = {day: g["cell"].to_numpy() for day, g in fd[fd["date"].dt.year == year].groupby("date")}
    rows, cols = L["meta"]["rows"], L["meta"]["cols"]
    one_day = pd.Timedelta(days=1)

    def seen_near(day, size):                                 # detections on one earlier day, counted around each cell
        grid = np.bincount(burning.get(day, np.empty(0, dtype=int)), minlength=n_cells).reshape(rows, cols).astype(float)
        return (uniform_filter(grid, size=size, mode="constant") * size * size).ravel()

    n_w, n_s, n_h = len(WEATHER_FEATURES), len(STATIC_FEATURES), len(HISTORY_FEATURES)
    X = np.empty((len(days) * n_cells, len(FEATURES)), dtype=np.float32)
    y = np.zeros(len(days) * n_cells, dtype=np.int8)
    date = np.empty(len(days) * n_cells, dtype="datetime64[ns]")
    w_by_site = {s: weather[s][WEATHER_FEATURES] for s in names}
    cells = np.arange(n_cells)
    for i, day in enumerate(days):
        sl = slice(i * n_cells, (i + 1) * n_cells)
        per_site = np.stack([w_by_site[s].loc[day].to_numpy(dtype=float) for s in names])
        X[sl, :n_w] = per_site[site_of_cell]
        X[sl, n_w:n_w + n_s] = stat
        X[sl, n_w + n_s:n_w + n_s + n_h] = hist
        X[sl, n_w + n_s + n_h] = seen_near(day - one_day, 3)
        X[sl, n_w + n_s + n_h + 1] = sum(seen_near(day - k * one_day, 5) for k in (1, 2, 3))
        date[sl] = np.datetime64(day)
        if day in burning:
            y[i * n_cells + burning[day]] = 1
    return X, y, date, np.tile(cells, len(days))


# ---- using the risk map: where to station units ---------------------------------------------------------
def km_between(cells_a, cells_b, cols: int, km: float = 1.0) -> np.ndarray:
    """Straight-line distance in km from every cell in a to every cell in b (cells are flat indices)."""
    a, b = np.asarray(cells_a), np.asarray(cells_b)
    dr = (a // cols)[:, None] - (b // cols)[None, :]
    dc = (a % cols)[:, None] - (b % cols)[None, :]
    return np.hypot(dr, dc) * km


def choose_bases(weight: np.ndarray, candidates: np.ndarray, k: int, cols: int, km: float = 1.0) -> list[int]:
    """Pick k base cells that minimise the weighted distance from every cell to its nearest base.

    Greedy: each step adds the candidate that lowers the total most. (The exact problem is the
    p-median problem; greedy is the standard quick answer and is within a known bound of optimal.)
    """
    w = np.asarray(weight, float).ravel()
    demand = np.flatnonzero(w > 0)
    d = km_between(demand, candidates, cols, km)                     # demand cell x candidate
    best = np.full(len(demand), np.inf)
    chosen: list[int] = []
    for _ in range(k):
        total = (np.minimum(best[:, None], d) * w[demand][:, None]).sum(axis=0)
        j = int(np.argmin(total))
        chosen.append(int(candidates[j]))
        best = np.minimum(best, d[:, j])
    return chosen


def km_to_nearest_base(bases, fire_cells, cols: int, km: float = 1.0) -> np.ndarray:
    return km_between(fire_cells, bases, cols, km).min(axis=1)


def largest_towns(built: np.ndarray, k: int, cols: int, spacing_km: float = 8.0, km: float = 1.0) -> list[int]:
    """The k most built-up cells that are at least spacing_km apart: bases placed where people already are."""
    order = np.argsort(-np.asarray(built, float).ravel())
    chosen: list[int] = []
    for c in order:
        if all(km_between([c], [b], cols, km)[0, 0] >= spacing_km for b in chosen):
            chosen.append(int(c))
        if len(chosen) == k:
            break
    return chosen


# ---- models and scoring --------------------------------------------------------------------------------
def sample_training(X, y, rng, negatives_per_positive: int = 100):
    pos = np.flatnonzero(y == 1)
    neg = np.flatnonzero(y == 0)
    keep = rng.choice(neg, size=min(len(neg), max(len(pos) * negatives_per_positive, 20_000)), replace=False)
    idx = np.concatenate([pos, keep])
    return X[idx], y[idx], len(keep) / len(neg)


def undo_sampling(p, kept_share: float):
    """Turn a probability learned on thinned-out negatives back into a real-world probability."""
    return p * kept_share / (p * kept_share + (1.0 - p))


def scores(y, p) -> dict:
    from sklearn.metrics import average_precision_score, roc_auc_score
    y = np.asarray(y)
    order = np.argsort(-p)
    n, n_pos = len(y), int(y.sum())
    out = {"cell_days": n, "fire_cell_days": n_pos, "base_rate": n_pos / n}
    if n_pos == 0 or n_pos == n:
        return out
    out["roc_auc"] = float(roc_auc_score(y, p))
    out["average_precision"] = float(average_precision_score(y, p))
    out["lift_over_chance"] = out["average_precision"] / out["base_rate"]
    for share in (0.01, 0.05, 0.10):
        k = max(int(n * share), 1)
        out[f"fires_in_top_{int(share * 100)}pct"] = float(y[order[:k]].sum() / n_pos)
    return out
