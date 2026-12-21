"""Offline G3 experiment on public detections and weather. Never writes a model or simulator setting."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fireline import growth  # noqa: E402
from fireline.config import FuelBed  # noqa: E402
from fireline.realdata import SITES, load_weather  # noqa: E402
from scripts.validate_growth import EDGES, pairs_by_year  # noqa: E402


def history(daily_mm: pd.Series, local_time: pd.Timestamp) -> tuple[int, float] | None:
    """Dry days since a day of at least 1 mm, capped at 30, and the previous 30 complete days' rain."""
    days = pd.date_range(end=local_time.normalize() - pd.Timedelta(days=1), periods=30, freq="D")
    amounts = daily_mm.reindex(days)
    if amounts.isna().any():
        return None
    wet = np.flatnonzero(amounts.to_numpy() >= 1)
    return (29 - int(wet[-1]) if wet.size else 30, float(amounts.sum()))


def predictions(rows: pd.DataFrame) -> np.ndarray:
    """Predict the log ratio of measured to simulated median movement. Fit on earlier years only."""
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    phase = rows.month * (2 * np.pi / 12)
    features = np.column_stack([rows.dry_days, rows.rain_mm, np.sin(phase), np.cos(phase)])
    train, test = rows.year.between(2017, 2021), rows.year.between(2022, 2024)
    earlier = rows.loc[train]
    model = make_pipeline(StandardScaler(), Ridge(alpha=10))
    model.fit(features[train], np.log(earlier.observed / earlier.baseline))
    return rows.loc[test, "baseline"].to_numpy() * np.exp(model.predict(features[test]))


def _simulate(indexed_pair):
    index, pair = indexed_pair
    return growth.simulate_pair(pair, FuelBed().r_ref, seed=index)


def experiment(jobs: int) -> dict:
    pairs, _, _ = pairs_by_year(growth.load_detections())
    daily = {site: load_weather(site).set_index("time").precipitation.resample("D").sum(min_count=24)
             for site in SITES}
    rows, weather_missing, history_missing = [], 0, 0
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for i, simulation in enumerate(pool.map(_simulate, enumerate(pairs), chunksize=4)):
            if simulation is None:
                weather_missing += 1
                continue
            pair = pairs[i]
            local = pair.t1 + growth.IST
            rain = history(daily[simulation["site"]], local)
            if rain is None:
                history_missing += 1
                continue
            seen = np.histogram(pair.dist, growth.RINGS_M)[0]
            rows.append(dict(year=pair.t1.year, month=local.month, dry_days=rain[0], rain_mm=rain[1],
                             observed=growth.ring_quantile(seen, 0.5, growth.RINGS_M),
                             baseline=growth.ring_quantile(simulation["rings"], 0.5, EDGES)))
    data = pd.DataFrame(rows)
    train = data[data.year.between(2017, 2021)]
    test = data[data.year.between(2022, 2024)].copy()
    test["corrected"] = predictions(data)
    # A constant ratio distinguishes an overall offset from information in rain or month.
    test["constant"] = test.baseline * np.exp(np.log(train.observed / train.baseline).mean())

    def metrics(part):
        errors = {k: np.abs(np.log(part[k] / part.observed)) for k in ("baseline", "constant", "corrected")}
        return {"cases": len(part), "mean_absolute_log_error": {k: round(float(v.mean()), 4)
                                                                for k, v in errors.items()},
                "mean_absolute_error_m": {k: round(float(np.abs(part[k] - part.observed).mean()), 1)
                                          for k in errors}}

    result = metrics(test)
    score = result["mean_absolute_log_error"]
    return {"pairs": len(pairs), "no_simulation": weather_missing, "incomplete_rain_history": history_missing,
            "training_pairs": len(train), "test": result,
            "by_year": {str(y): metrics(part) for y, part in test.groupby("year")},
            "beats_no_correction": score["corrected"] < score["baseline"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    result = experiment(parser.parse_args().jobs)
    report = json.dumps(result, indent=2, allow_nan=False)
    print(report)
    (ROOT / "outputs").mkdir(exist_ok=True)
    (ROOT / "outputs/spread_correction.json").write_text(report + "\n", encoding="utf-8")
