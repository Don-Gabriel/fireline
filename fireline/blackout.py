"""Offline Blackout bonus. The frozen Fireline model is never loaded or modified here."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path
import zipfile

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter, map_coordinates

from . import blackout_edge

N = 64
CELLS = np.array([f"C{i:04d}" for i in range(N * N)])
Y, X = np.indices((N, N))
TARGETS = ("burning_now", "affected_now", "new_affected_3", "new_affected_6")
SCENARIOS = ("CAL01", "BLIND01", "BLIND02")
STEPS = (18, 30, 42, 54, 66)
FILES = ("calibration_truth", "checkpoints", "scenario_catalog", "sensor_sources",
         "thermal_packets", "weather_packets", "core_reference/terrain", "core_reference/resources")


def load_archive(path: Path):
    """Read only named CSVs in memory. No extraction, credentials or network."""
    data, hashes = {}, {}
    with zipfile.ZipFile(path) as z:
        for key in FILES:
            name = key + ".csv"
            if z.namelist().count(name) != 1 or z.getinfo(name).file_size > 32_000_000:
                raise ValueError(f"Expected a single bounded file for {name}")
            content = z.read(name)
            hashes[name] = hashlib.sha256(content).hexdigest()
            data[key.split("/")[-1]] = pd.read_csv(io.BytesIO(content))
    cp = data["checkpoints"]
    expected = {(s, t, 10*t, 3, 6) for s in SCENARIOS for t in STEPS}
    if len(cp) != len(expected) or set(cp.itertuples(index=False, name=None)) != expected:
        raise ValueError("Unexpected checkpoint or horizon")
    if set(data["calibration_truth"].scenario_id) != {"CAL01"}:
        raise ValueError("Only CAL01 labels are permitted")
    if len(data["resources"]) != 6 or len(data["sensor_sources"]) != 4:
        raise ValueError("Expected six units and four sensor sources")
    if len(data["calibration_truth"]) != 5*N*N or len(data["scenario_catalog"]) != 3:
        raise ValueError("Incomplete participant data")
    return data, hashes


def terrain_features(frame):
    a = frame.copy()
    idx = pd.Index(CELLS).get_indexer(a.cell_id)
    if (idx < 0).any() or (a.x_m != idx % N * 100).any() or (a.y_m != idx // N * 100).any():
        raise ValueError("Unexpected 100 m grid")
    a["elevation"] *= a.elevation_unit.map({"ft": 0.3048, "m": 1.0})
    for k in ("fuel_density", "fuel_moisture"):
        a[k] = a[k].where(a[k].between(0, 1))
    a = a.groupby("cell_id").agg({"elevation": "median", "fuel_density": "median",
                                   "fuel_moisture": "median", "land_cover": "first"}).reindex(CELLS)
    if a.land_cover.isna().any() or a.elevation.isna().any():
        raise ValueError("Incomplete terrain")
    for k in ("fuel_density", "fuel_moisture"):
        a[k] = a[k].fillna(a.groupby("land_cover")[k].transform("median")).fillna(a[k].median())
    return tuple(a[k].to_numpy(float).reshape(N, N) for k in ("elevation", "fuel_density", "fuel_moisture")) + (
        (a.land_cover != "rock").to_numpy().reshape(N, N),)


def available(df, scenario, step):
    # First gate both clocks. Even duplicate handling and quality estimates must never see later rows.
    return df.loc[(df.scenario_id == scenario) & (df.available_step <= step)
                  & (df.event_step >= 0) & (df.event_step <= df.available_step)].copy()


def converted(values, units, factors):
    """Force numeric arrays even when pandas preserves string dtype on an empty map."""
    scale = units.map(factors).to_numpy(dtype=float, na_value=np.nan)
    raw = pd.to_numeric(values, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    return pd.Series(raw * scale, index=values.index, dtype=float)


def wind_history(frame, step):
    """Robust station consensus by event time. Directions describe where the wind comes from."""
    w = frame.sort_values(["available_step", "packet_id"], kind="stable").drop_duplicates("packet_id").copy()
    speed = converted(w.wind_speed, w.speed_unit, {"km/h": 1/3.6, "m/s": 1.})
    ok = speed.between(0, 45) & w.wind_from_deg.between(0, 360)
    w = w.loc[ok].copy()
    direction = np.radians(w.wind_from_deg)
    w["u"] = -np.sin(direction) * speed.loc[ok]
    w["v"] = -np.cos(direction) * speed.loc[ok]
    for k, low, high in (("temp_c", -40, 65), ("humidity_pct", 0, 100)):
        w[k] = w[k].where(w[k].between(low, high))
    series = w.groupby("event_step")[["u", "v", "temp_c", "humidity_pct"]].median()
    # Untimed reference weather and future stations never fill a gap.
    history = series.reindex(range(step+1)).ffill().fillna(
        {"u": 0., "v": 0., "temp_c": 25., "humidity_pct": 50.}).to_numpy(float)
    return history, len(w)


def thermal(frame, sources):
    t = frame.sort_values(["available_step", "packet_id"], kind="stable").drop_duplicates("packet_id").copy()
    t["heat"] = converted(t.thermal_value, t.thermal_unit, {"fraction": 1., "pct": .01})
    t["idx"] = pd.Index(CELLS).get_indexer(t.cell_id)
    t = t.loc[t.heat.between(0, 1) & t.source_id.isin(sources) & (t.idx >= 0)].copy()
    t["q"] = t.quality_hint.fillna(.5).clip(.05, 1)
    t["weight"] = t.q ** 2 / (1 + .12 * (t.available_step - t.event_step))
    group = t.groupby(["event_step", "idx"])
    conflicts = group.heat.transform("max") - group.heat.transform("min") > .45
    # Divergent reports retain evidence but exert less influence than independent agreement.
    t.loc[conflicts, "weight"] *= .45
    return t, int(t[conflicts].groupby(["event_step", "idx"]).ngroups)


def features(data, terrain, scenario, step):
    x, diag, _ = snapshot(data, terrain, scenario, step)
    return x, diag


def snapshot(data, terrain, scenario, step):
    """Build both estimators from exactly the same time-gated packet set."""
    if (scenario not in (*SCENARIOS, "TRIAL") or step not in STEPS):
        raise ValueError("Unknown checkpoint")
    raw_t = available(data["thermal_packets"], scenario, step)
    raw_w = available(data["weather_packets"], scenario, step)
    t, conflicts = thermal(raw_t, data["sensor_sources"].source_id)
    weather, used_w = wind_history(raw_w, step)
    u, v, temp, humid = weather[-3:].mean(axis=0)
    diag = dict(thermal=len(t), weather=used_w, rejected=len(raw_t)+len(raw_w)-len(t)-used_w,
                conflicts=conflicts, sources={str(k): int(n) for k, n in t.source_id.value_counts().items()},
                wind_from_deg=round(float(np.degrees(np.arctan2(-u, -v)) % 360), 2),
                wind_ms=round(float(np.hypot(u, v)), 3))
    z, fuel, moisture, burnable = terrain
    catalog = data["scenario_catalog"].set_index("scenario_id")
    ignition = int(catalog.at[scenario, "initial_ignition_cell"][1:])
    dy, dx = Y - ignition // N, X - ignition % N
    # Approximate front in cell units. The prior only centres the evidence, never fixes an outcome.
    shift = weather[:step, :2].sum(axis=0) * .023
    rx, ry = dx-shift[0], dy-shift[1]
    radius = np.hypot(rx, ry)
    radial = (rx*u + ry*v) / np.maximum(1, radius)
    front = radius - .48*step
    channels = [front, np.hypot(dx, dy)-.48*step, radius/(step+1), radial,
                front-.075*radial, front-.15*radial, fuel, moisture, fuel*(1-moisture),
                gaussian_filter(fuel*burnable, 1.5), gaussian_filter(moisture, 1.5),
                z-gaussian_filter(z, 2.), gaussian_filter(burnable.astype(float), 1.5)]
    # Mark cells near a hot cluster on the upwind side. Sample continuous positions.
    back = [Y-v*.23, X-u*.23]
    channels.extend([z-map_coordinates(z, back, order=1, mode="nearest"),
                     map_coordinates(fuel, back, order=1, mode="nearest")])
    idx = t.idx.to_numpy()
    age = step - t.event_step.to_numpy()
    heat = t.heat.to_numpy()
    weight = t.weight.to_numpy()
    def grid(values):
        return np.bincount(idx, weights=values, minlength=N*N).reshape(N, N)
    channels.extend([grid(weight), grid(weight * heat), grid(weight * heat * np.exp(-age/4))])
    for lifetime in (2., 6., 16., 60.):
        wt = weight * np.exp(-age/lifetime)
        # A heat excess, a count of strong readings and total support, across scales.
        evidence = np.stack([grid(wt), grid(wt*(heat-.2)), grid(wt*(heat > .62))])
        for sigma in (1.1, 2.7, 5.):
            support, excess, hot = gaussian_filter(evidence, (0, sigma, sigma), mode="constant")
            signal = excess / (support+.008)
            channels.extend([signal, hot/(support+.008), support])
            if lifetime <= 6:
                channels.append(map_coordinates(signal, back, order=1, mode="nearest"))
    for src in sorted(data["sensor_sources"].source_id):
        wt = weight * (t.source_id.to_numpy()==src) * np.exp(-age/9)
        den, excess = gaussian_filter(np.stack([grid(wt), grid(wt*(heat-.2))]), (0, 3., 3.))
        channels.append(excess/(den+.005))
    edge = blackout_edge.estimate(t, weather, dx, dy, burnable)
    diag["forecast"] = "fallback" if edge is None else ("edge" if used_w else "thermal_only")
    return np.stack(channels, axis=-1).reshape(N*N, -1).astype(np.float32), diag, edge


def labels(data, step, burnable):
    frame = data["calibration_truth"]
    truth = frame[(frame.scenario_id == "CAL01") & (frame.cutoff_step == step)].set_index("cell_id").loc[CELLS]
    y = truth[list(TARGETS)].to_numpy(int)
    if y.shape != (N*N, 4) or not np.isin(y, (0, 1)).all() or not np.array_equal(
            truth.burnable.to_numpy(), burnable.ravel()):
        raise ValueError("Unexpected CAL01 grid or labels")
    return y


def fit(x, y, mask):
    """Estimate successive conditional probabilities, exclusively on labelled CAL01."""
    from lightgbm import LGBMClassifier
    models = []
    for target, select in [(1, mask), (0, mask & (y[:, 1] == 1)),
                           (2, mask & (y[:, 1] == 0)), (3, mask & (y[:, 1]+y[:, 2] == 0))]:
        model = LGBMClassifier(n_estimators=76, learning_rate=.055, num_leaves=10, min_child_samples=42,
                               reg_lambda=3., colsample_bytree=.65, subsample=.85, subsample_freq=1,
                               random_state=167, deterministic=True, force_col_wise=True,
                               verbosity=-1, n_jobs=2)
        model.fit(x[select], y[select, target])
        models.append(model.booster_)
    return models


def predict(models, x, burnable, ignition, prior=None):
    affected, active, early, late = (model.predict(x, num_threads=2) for model in models)
    if prior is not None:
        affected = np.maximum(affected, prior[1].ravel())
    affected[int(ignition[1:])] = 1.
    # Disjoint events: already affected, new by 30, new from 30 to 60 or later.
    p = np.stack([affected*active, affected, (1-affected)*early, (1-affected)*(early+(1-early)*late)])
    p = p.reshape(4, N, N) * burnable
    if not np.isfinite(p).all():
        raise ValueError("Non-finite probability")
    return p
