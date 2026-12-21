"""Paired CAL01 stress tests. Run with the same archive as scripts/blackout.py."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline import blackout as b
from fireline.blackout_run import Forecaster, score, write_json


def cases(data):
    packets = data["thermal_packets"]
    yield "as_received", data
    for src in sorted(data["sensor_sources"].source_id):
        yield f"without_{src}", dict(data, thermal_packets=packets[packets.source_id != src])
    delayed = {k: data[k].assign(available_step=data[k].available_step + 3)
               for k in ("thermal_packets", "weather_packets")}
    yield "delay_30min", dict(data, **delayed)
    yield "without_thermal", dict(data, thermal_packets=packets.iloc[:0])
    yield "without_weather", dict(data, weather_packets=data["weather_packets"].iloc[:0])
    yield "without_both", dict(data, thermal_packets=packets.iloc[:0],
                               weather_packets=data["weather_packets"].iloc[:0])


def stress(archive):
    data, _ = b.load_archive(archive)
    for key in ("scenario_catalog", "thermal_packets", "weather_packets"):
        data[key] = data[key].loc[data[key].scenario_id == "CAL01"].copy()
    land = b.terrain_features(data["terrain"])
    runs = {name: Forecaster(inputs, land, "CAL01") for name, inputs in cases(data)}
    forecasts = {name: {"model": [], "previous": []} for name in runs}
    xs, ys = [], []
    for step in b.STEPS:
        # Only change the inference stream. Train once on the original, earlier packets.
        models = b.fit(np.vstack(xs), np.vstack(ys), np.tile(land[-1].ravel(), len(xs))) if xs else None
        for name, replay in runs.items():
            x, p, _, _ = replay.forecast(step, models)
            if name == "as_received":
                xs.append(x)
            if models is not None:
                forecasts[name]["model"].append(p.reshape(4, -1).T)
                forecasts[name]["previous"].append(replay.fallback.reshape(4, -1).T)
        ys.append(b.labels(data, step, land[-1]))
    truth = np.vstack(ys[1:])
    results = {}
    for name, pair in forecasts.items():
        results[name] = {key: score(truth, np.vstack(predictions))["new_affected_3"]
                         for key, predictions in pair.items()}
    steps = {}
    for index, step in enumerate(b.STEPS[1:]):
        steps[str(step)] = {
            name: round(float(average_precision_score(ys[index+1][:, 2], preds[index][:, 2])), 6)
            for name, preds in forecasts["as_received"].items()
        }
    return {"stress": results, "checkpoint_ap_30": steps}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "outputs/blackout-stress.json")
    parser.add_argument("--check", action="store_true", help="compare with the published CAL01 results")
    args = parser.parse_args()
    results = stress(args.archive)
    print(json.dumps(results, indent=2))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.out, results)
    if args.check:
        record = json.loads((ROOT / "data/results/blackout.json").read_text(encoding="utf-8"))
        if any(record.get(key) != values for key, values in results.items()):
            raise SystemExit("CAL01 results differ from the published record")
        print("All nine stress cases and four paired checkpoint scores match.")


if __name__ == "__main__":
    main()
