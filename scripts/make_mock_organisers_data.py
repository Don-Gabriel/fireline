"""Build a stand-in for the organisers' dataset, with faults planted in it, to rehearse the test run.

    python scripts/make_mock_organisers_data.py [--out data/organisers_mock] [--seed 7]

We do not know what the real dataset looks like. This one is deliberately awkward: five file formats,
per-cent and fraction mixed, two wind units in one column, two date formats, gaps, repeats and
impossible values. What was planted is written to <out>/_planted.json (files starting with "_" are
ignored by the loader), so the rehearsal can count how much the cleaning found and how close the
repaired values are to the truth.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline.landscape import synthetic_landscape                                            # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "data" / "organisers_mock"))
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    out = Path(args.out)
    rng = np.random.default_rng(args.seed)
    land = synthetic_landscape(seed=700 + args.seed)
    rows, cols = land.elevation.shape
    planted: dict = {}
    for sub in ("terrain", "weather", "resources", "scenarios", "history"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    def scatter(n):
        flat = rng.choice(rows * cols, size=n, replace=False)
        return np.unravel_index(flat, (rows, cols))

    # ---- elevation: GeoTIFF in metres, with holes and impossible heights ---------------------------
    import rasterio
    from rasterio.transform import from_origin
    elev = land.elevation.astype("float32").copy()
    holes, wild = scatter(30), scatter(6)
    elev[holes] = np.nan
    elev[wild] = 99999.0
    with rasterio.open(out / "terrain" / "elevation_dem.tif", "w", driver="GTiff", height=rows, width=cols, count=1,
                       dtype="float32", crs="EPSG:32643", transform=from_origin(640000, 1290000, 100, 100),
                       nodata=float("nan")) as dst:
        dst.write(elev, 1)
    planted["elevation"] = {"missing": 30, "impossible": 6}

    # ---- vegetation density: CSV matrix in per cent, blanks, "NA", negative and above 100 ---------
    veg = np.round(land.density * 100.0, 1).astype(object)
    blanks, na, neg, over = scatter(25), scatter(15), scatter(5), scatter(5)
    veg[blanks] = ""
    veg[na] = "NA"
    veg[neg] = -1
    veg[over] = 250
    pd.DataFrame(veg).to_csv(out / "terrain" / "vegetation_density_pct.csv", header=False, index=False)
    planted["density"] = {"missing": int(len(set(zip(*blanks)) | set(zip(*na)))), "impossible": 10}

    # ---- fuel moisture: JSON, per cent, with nulls --------------------------------------------------
    moist = np.round(land.moisture * 100.0, 2).tolist()
    for r, c in zip(*scatter(40)):
        moist[r][c] = None
    (out / "terrain" / "fuel_moisture.json").write_text(json.dumps({"unit": "percent", "grid": moist}), encoding="utf-8")
    planted["moisture"] = {"missing": 40}

    # ---- what is at risk: NumPy --------------------------------------------------------------------
    np.save(out / "terrain" / "assets_value.npy", land.value.astype("float32"))

    # ---- weather: hourly CSV. Two date formats, two wind units, a gap, repeats, a spike ----------
    hours = 30
    t = pd.date_range("2026-03-14 09:00", periods=hours, freq="1h")
    speed = np.clip(5.5 + 2.0 * np.sin(np.arange(hours) / 4.0) + rng.normal(0, 0.4, hours), 1.0, None)   # m/s, truth
    direction = (70.0 + np.cumsum(rng.normal(0, 4.0, hours))) % 360.0
    direction[9:] = (direction[9:] + 80.0) % 360.0                      # the wind turns after nine hours
    w = pd.DataFrame({"timestamp": t.strftime("%Y-%m-%d %H:%M:%S"), "wind": np.round(speed * 3.6, 1), "unit": "km/h",
                      "wind_dir_deg": np.round(direction, 0), "temp_c": np.round(31 - 0.2 * np.arange(hours), 1),
                      "rh_pct": np.round(18 + 0.6 * np.arange(hours), 0)})
    truth_weather = pd.DataFrame({"time": t, "wind_speed": speed, "wind_from": direction})
    in_ms = np.arange(12, 18)                                           # six rows reported in m/s
    w.loc[in_ms, "wind"] = np.round(speed[in_ms], 1)
    w.loc[in_ms, "unit"] = "m/s"
    other_format = np.arange(20, 26)                                    # six rows written day first
    w.loc[other_format, "timestamp"] = t[other_format].strftime("%d/%m/%Y %H:%M")
    w.loc[5, "wind"] = 400.0                                            # a spike
    w.loc[7, "wind_dir_deg"] = 370.0
    w.loc[8, "wind_dir_deg"] = -10.0
    w.loc[27, "wind"] = np.nan
    w = w.drop(index=[15])                                              # one hour missing altogether
    w = pd.concat([w, w.iloc[[3, 3, 10]]], ignore_index=True)           # three repeated rows
    w = w.sample(frac=1.0, random_state=args.seed).reset_index(drop=True)   # and out of order
    w.to_csv(out / "weather" / "weather_hourly.csv", index=False)
    truth_weather.to_csv(out / "_truth_weather.csv", index=False)
    planted["weather"] = {"rows_in_m_per_s": 6, "rows_day_first": 6, "spike": 1, "direction_outside_0_360": 2,
                          "missing_value": 1, "missing_hour": 1, "repeated_rows": 3, "shuffled": True}

    # ---- units: Excel. km/h and minutes, a repeat, a missing capacity, one off the map -----------
    station = np.unravel_index(int(np.argmax(land.value)), land.value.shape)
    sr, sc = int(station[0]) + 1, int(station[1]) + 1
    u = pd.DataFrame({"unit_id": ["G1", "G2", "G3", "G4", "H1"], "type": ["Ground crew"] * 4 + ["Helicopter"],
                      "speed_kmh": [1.8, 1.8, 1.8, 1.8, 9.0], "capacity": [12, 12, np.nan, 12, 2],
                      "cooldown_min": [20, 20, 20, 20, 40], "row": [sr, sr, sr, sr, sr], "col": [sc, sc, sc, sc, sc]})
    u = pd.concat([u, u.iloc[[1]], pd.DataFrame({"unit_id": ["G9"], "type": ["Ground crew"], "speed_kmh": [1.8],
                                                 "capacity": [12], "cooldown_min": [20], "row": [200], "col": [3]})],
                  ignore_index=True)
    u.to_excel(out / "resources" / "units.xlsx", index=False)
    planted["units"] = {"repeated_rows": 1, "missing_capacity": 1, "position_off_the_map": 1, "real_units": 5}

    # ---- ignitions: JSON list of records, six scenarios, one with a second fire -------------------
    ok = np.argwhere(land.burnable & (land.moisture < 0.2))
    ok = ok[(np.abs(ok[:, 0] - sr) >= 8) | (np.abs(ok[:, 1] - sc) >= 8)]
    ok = ok[(ok[:, 0] > 10) & (ok[:, 0] < rows - 10) & (ok[:, 1] > 10) & (ok[:, 1] < cols - 10)]
    pick = ok[rng.choice(len(ok), size=7, replace=False)]
    ign = [{"scenario": f"S{i + 1}", "row": int(pick[i, 0]), "col": int(pick[i, 1]), "minute": 0} for i in range(6)]
    ign.append({"scenario": "S3", "row": int(pick[6, 0]), "col": int(pick[6, 1]), "minute": 240})   # a second fire
    ign.append(dict(ign[0]))                                            # a repeat
    ign.append({"scenario": "S4", "row": 90, "col": 10, "minute": 0})   # off the map
    (out / "scenarios" / "ignition_scenarios.json").write_text(json.dumps(ign, indent=1), encoding="utf-8")
    planted["ignitions"] = {"repeated_rows": 1, "outside_the_grid": 1, "scenarios": 6, "second_fire_in": "S3"}

    # ---- historical fires: CSV with repeats and gaps; only cleaned and counted in the rehearsal ---
    n = 120
    h = pd.DataFrame({"date": pd.date_range("2022-01-15", periods=n, freq="5D").strftime("%Y-%m-%d"),
                      "row": rng.integers(0, rows, n), "col": rng.integers(0, cols, n),
                      "area_ha": np.round(rng.gamma(1.5, 4.0, n), 1),
                      "cause": rng.choice(["human", "lightning", "unknown"], n, p=[0.7, 0.1, 0.2])})
    h.loc[rng.choice(n, 8, replace=False), "area_ha"] = np.nan
    h = pd.concat([h, h.iloc[[4, 4, 17, 60]]], ignore_index=True)
    h.to_csv(out / "history" / "historical_fires.csv", index=False)
    planted["history"] = {"repeated_rows": 4, "missing_area": 8}

    np.savez(out / "_truth_layers.npz", elevation=land.elevation, density=land.density, moisture=land.moisture)
    (out / "_planted.json").write_text(json.dumps(planted, indent=1), encoding="utf-8")
    (out / "README_dataset.txt").write_text(
        "Stand-in dataset made by scripts/make_mock_organisers_data.py to rehearse the test run.\n"
        "It is NOT the organisers' data. Files starting with '_' hold the truth and what was planted.\n", encoding="utf-8")
    print(f"wrote {sum(1 for p in out.rglob('*') if p.is_file())} files to {out}")
    print(json.dumps(planted))


if __name__ == "__main__":
    main()
