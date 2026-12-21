"""Generate the PS1 Blackout entries locally, including a dated, replayable desk view.

    python scripts/blackout.py PATH_TO_ZIP
    python scripts/blackout.py PATH_TO_ZIP --verify
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import zipfile

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline import blackout as b
from fireline.blackout_dispatch import Dispatcher


def score(y, p):
    def metrics(i):
        return {name: round(float(f(y[:, i], p[:, i])), 6)
                for name, f in [("auc", roc_auc_score), ("ap", average_precision_score),
                                ("brier", brier_score_loss)]}
    return {target: metrics(i) for i, target in enumerate(b.TARGETS)}


def prior(x, burnable, ignition):
    """Wind-displaced radial front with a soft boundary, without thermal reports or labels."""
    d = x[:, 0].astype(float)
    a = expit(-d/1.25)
    a[int(ignition[1:])] = 1.
    speed = np.clip(.48 + .023*x[:, 3], .15, .9)
    return np.stack([a*expit((d+2.4)/1.1), a, np.maximum(0, expit((3*speed-d)/1.25)-a),
                     np.maximum(0, expit((6*speed-d)/1.25)-a)]).reshape(4, 64, 64) * burnable


def combine(learned, base, previous):
    """Average two distributions, then keep cumulative mass from earlier checkpoints."""
    p = (learned + base) * .5
    if previous is not None:
        affected = np.maximum(previous[1], p[1])
        # A cell already affected cannot become newly affected a second time.
        p[2:] *= (1-affected) / np.maximum(1-p[1], 1e-12)
        p[1] = affected
    return p


def write_json(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, allow_nan=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def run(archive, out):
    data, hashes = b.load_archive(archive)
    land = b.terrain_features(data["terrain"])
    burn = land[-1]
    catalog = data["scenario_catalog"].set_index("scenario_id")
    out.mkdir(parents=True, exist_ok=True)
    xs, ys, measured, predictions, baselines, learned = [], [], [], [], [], []
    frames, dispatches, audit = [], [], []
    for scenario in b.SCENARIOS:
        dispatch = Dispatcher(data["resources"])
        ignition = catalog.at[scenario, "initial_ignition_cell"]
        previous = None
        last_learned = None
        for step in b.STEPS:
            # Provide the feature builder with a minimal view. No labels or withheld reference weather.
            inputs = {k: data[k] for k in ("thermal_packets", "weather_packets", "scenario_catalog", "sensor_sources")}
            x, diag = b.features(inputs, land, scenario, step)
            base = prior(x, burn, ignition)
            if scenario == "CAL01":
                if xs:
                    # Last previous checkpoint's +6 target has resolved before this checkpoint.
                    models = b.fit(np.vstack(xs), np.vstack(ys), np.tile(burn.ravel(), len(xs)))
                    last_learned = b.predict(models, x, burn, ignition, last_learned)
                    p = combine(last_learned, base, previous)
                    learned.append(last_learned.reshape(4, -1).T)
                    predictions.append(p.reshape(4, -1).T)
                    baselines.append(base.reshape(4, -1).T)
                else:
                    p = base
                # Read this checkpoint's targets only after committing the forecast.
                y = b.labels(data, step, burn)
                if xs:
                    measured.append(y)
                xs.append(x)
                ys.append(y)
            else:
                last_learned = b.predict(blind_models, x, burn, ignition, last_learned)
                p = combine(last_learned, base, previous)
            if not (np.isfinite(p).all() and p.min() >= 0 and p.max() <= 1
                    and np.all(p[0] <= p[1]) and np.all(p[2] <= p[3]) and np.all(p[1]+p[3] <= 1+1e-12)
                    and (previous is None or np.all(p[1] >= previous[1]))):
                raise ValueError("Inconsistent probabilities")
            previous = p
            orders = dispatch.plan(step, p, burn)
            audit.append(dict(scenario=scenario, step=step, **diag))
            values = np.round(p.reshape(4, -1), 8)
            write_json(out / f"{scenario}-{step}.json", dict(scenario=scenario, step=step,
                       probabilities=values.tolist(), orders=orders, diagnostics=diag))
            if scenario != "CAL01":
                frames.append(pd.DataFrame(dict(scenario_id=scenario, cutoff_step=step, cell_id=b.CELLS,
                                                **dict(zip(b.TARGETS, values)))))
                dispatches.extend(dict(scenario_id=scenario, cutoff_step=step, **row) for row in orders)
            print(scenario, step, "accepted", diag["thermal"], diag["weather"], flush=True)
        if scenario == "CAL01":
            # Freeze this separate estimator before either blind scenario. No blind input to fit().
            blind_models = b.fit(np.vstack(xs), np.vstack(ys), np.tile(burn.ravel(), len(xs)))
            actual = np.vstack(measured)
            report = dict(steps=list(b.STEPS[1:]), rows=len(actual), model=score(actual, np.vstack(predictions)),
                          learned=score(actual, np.vstack(learned)),
                          radial=score(actual, np.vstack(baselines)))
            write_json(out / "development.json", report)
    result = pd.concat(frames, ignore_index=True)
    orders = pd.DataFrame(dispatches)
    for table, key, count, filename in [(result, "cell_id", 40960, "predictions.csv"),
                                         (orders, "unit_id", 60, "dispatch.csv")]:
        if len(table) != count or table.duplicated(["scenario_id", "cutoff_step", key]).any():
            raise ValueError(f"Missing or duplicate {key}")
        table.to_csv(out / filename, index=False, float_format="%.8f", lineterminator="\n")
    write_json(out / "audit.json", dict(used_inputs=hashes, archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
               terrain_rows=len(data["terrain"]), thermal_rows=len(data["thermal_packets"]),
               weather_rows=len(data["weather_packets"]), checkpoints=audit))
    write_json(out / "index.json", dict(ready=True, scenarios=b.SCENARIOS, cutoffs=b.STEPS))
    with zipfile.ZipFile(out / "Fireline-Blackout.zip", "w") as bundle:
        for name in ("predictions.csv", "dispatch.csv", "audit.json", "development.json"):
            bundle.writestr(zipfile.ZipInfo(name, (2026, 12, 21, 0, 0, 0)), (out/name).read_bytes(),
                            compress_type=zipfile.ZIP_DEFLATED)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT/"outputs/blackout")
    parser.add_argument("--verify", action="store_true", help="repeat in isolation and compare every output byte")
    args = parser.parse_args()
    if args.verify:
        with TemporaryDirectory() as tmp:
            test = Path(tmp)
            run(args.archive, test)
            for f in test.iterdir():
                if f.read_bytes() != (args.out/f.name).read_bytes():
                    raise ValueError(f"Different file: {f.name}")
            print("All Blackout outputs match.")
    else:
        print(json.dumps(run(args.archive, args.out), indent=2))
        print(args.out / "Fireline-Blackout.zip")


if __name__ == "__main__":
    main()
