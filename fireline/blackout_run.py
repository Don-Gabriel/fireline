"""One offline Blackout evaluation, used by both the duty desk and CLI."""
from __future__ import annotations

import hashlib
import json
import zipfile

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from . import blackout as b
from .blackout_dispatch import Dispatcher, timing_review


def score(y, p):
    def metrics(i):
        return {name: round(float(f(y[:, i], p[:, i])), 6)
                for name, f in [("auc", roc_auc_score), ("ap", average_precision_score),
                                ("brier", brier_score_loss)]}
    return {target: metrics(i) for i, target in enumerate(b.TARGETS)}


def development_hits(y, model, previous, radial):
    """Post-forecast comparison on CAL01 only. Ties go to the lowest cell ID."""
    hits = {}
    for j in (2, 3):
        row = {"total": int(y[:, j].sum())}
        for name, p in (("model", model), ("previous", previous), ("radial", radial)):
            top = np.argsort(-p[j].ravel(), kind="stable")[:100]
            row[name] = int(y[top, j].sum())
        hits[b.TARGETS[j]] = row
    return hits


def prior(x, burnable, ignition):
    """Wind-displaced radial front with a soft boundary, without thermal reports or labels."""
    d = x[:, 0].astype(float)
    a = expit(-d/1.25)
    a[int(ignition[1:])] = 1.
    speed = np.clip(.48 + .023*x[:, 3], .15, .9)
    return np.stack([a*expit((d+2.4)/1.1), a, np.maximum(0, expit((3*speed-d)/1.25)-a),
                     np.maximum(0, expit((6*speed-d)/1.25)-a)]).reshape(4, 64, 64) * burnable


def combine(learned, base, previous):
    """The original forecast, also used as a paired control and outage fallback."""
    return preserve((learned + base) * .5, previous)


def preserve(p, previous):
    """Keep already affected mass, rescaling subsequent arrivals proportionally."""
    if previous is not None:
        affected = np.maximum(previous[1], p[1])
        # A cell already affected cannot become newly affected a second time.
        p[2:] *= (1-affected) / np.maximum(1-p[1], 1e-12)
        p[1] = affected
    return p


class Forecaster:
    """Track one scenario, including an independent copy of the original method."""

    def __init__(self, data, land, scenario):
        self.inputs = {k: data[k] for k in ("thermal_packets", "weather_packets", "scenario_catalog",
                                            "sensor_sources")}
        self.land, self.scenario = land, scenario
        catalog = data["scenario_catalog"].set_index("scenario_id")
        self.ignition = catalog.at[scenario, "initial_ignition_cell"]
        self.learned = self.fallback = self.previous = None
        self.step = -1

    def forecast(self, step, models):
        if step <= self.step:
            raise ValueError("Checkpoints must advance")
        burn = self.land[-1]
        x, diag, edge = b.snapshot(self.inputs, self.land, self.scenario, step)
        base = prior(x, burn, self.ignition)
        if models is None:
            self.fallback = preserve(base.copy(), self.fallback)
        else:
            self.learned = b.predict(models, x, burn, self.ignition, self.learned)
            self.fallback = combine(self.learned, base, self.fallback)
        # A separate history keeps the control free from any edge adjustments.
        estimate = self.fallback.copy() if edge is None else .8 * edge + .2 * self.fallback
        p = preserve(estimate, self.previous)
        if not (np.isfinite(p).all() and p.min() >= 0 and p.max() <= 1
                and np.all(p[0] <= p[1]) and np.all(p[2] <= p[3]) and np.all(p[1]+p[3] <= 1+1e-12)
                and (self.previous is None or np.all(p[1] >= self.previous[1]))):
            raise ValueError("Inconsistent probabilities")
        self.step, self.previous = step, p
        return x, p, base, diag


def write_json(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, allow_nan=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def package_submission(out):
    """Use fixed archive metadata so the same files replay across Windows and Linux."""
    with zipfile.ZipFile(out / "Fireline-Blackout.zip", "w") as bundle:
        for name in ("predictions.csv", "dispatch.csv", "audit.json", "development.json"):
            entry = zipfile.ZipInfo(name, (2026, 12, 21, 0, 0, 0))
            entry.create_system = 0  # Match the original Windows export on every host.
            bundle.writestr(entry, (out/name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)


def run(archive, out, *, on_fit=None, review_timing=False):
    data, hashes = b.load_archive(archive)
    land = b.terrain_features(data["terrain"])
    burn = land[-1]
    out.mkdir(parents=True, exist_ok=True)
    xs, ys, measured, predictions, baselines, learned = [], [], [], [], [], []
    frames, dispatches, audit, controls = [], [], [], []
    timing = []
    checkpoints = {}
    for scenario in b.SCENARIOS:
        dispatch = Dispatcher(data["resources"])
        replay = Forecaster(data, land, scenario)
        for step in b.STEPS:
            if scenario == "CAL01":
                # All previous +6 labels have resolved before this checkpoint.
                models = b.fit(np.vstack(xs), np.vstack(ys), np.tile(burn.ravel(), len(xs))) if xs else None
            else:
                models = blind_models
            x, p, base, diag = replay.forecast(step, models)
            orders = dispatch.plan(step, p, burn)
            if review_timing:
                timing.extend(timing_review(scenario, step, p, dispatch))
            review = {}
            if scenario == "CAL01":
                # Read this checkpoint's targets only after committing the forecast.
                y = b.labels(data, step, burn)
                hits = development_hits(y, p, replay.fallback, base)
                checkpoints[str(step)] = hits
                review["development"] = hits
                if xs:
                    learned.append(replay.learned.reshape(4, -1).T)
                    controls.append(replay.fallback.reshape(4, -1).T)
                    predictions.append(p.reshape(4, -1).T)
                    baselines.append(base.reshape(4, -1).T)
                    measured.append(y)
                xs.append(x)
                ys.append(y)
            audit.append(dict(scenario=scenario, step=step, **diag))
            values = np.round(p.reshape(4, -1), 8)
            write_json(out / f"{scenario}-{step}.json", dict(scenario=scenario, step=step,
                       probabilities=values.tolist(), orders=orders, diagnostics=diag, **review))
            if scenario != "CAL01":
                frames.append(pd.DataFrame(dict(scenario_id=scenario, cutoff_step=step, cell_id=b.CELLS,
                                                **dict(zip(b.TARGETS, values)))))
                dispatches.extend(dict(scenario_id=scenario, cutoff_step=step, **row) for row in orders)
            print(scenario, step, "accepted", diag["thermal"], diag["weather"], flush=True)
        if scenario == "CAL01":
            # Freeze this separate estimator before either blind scenario. No blind input to fit().
            blind_models = b.fit(np.vstack(xs), np.vstack(ys), np.tile(burn.ravel(), len(xs)))
            if on_fit is not None:
                on_fit(blind_models, data["resources"].copy(), tuple(data["sensor_sources"].source_id))
            actual = np.vstack(measured)
            report = dict(steps=list(b.STEPS[1:]), rows=len(actual), model=score(actual, np.vstack(predictions)),
                          top100=checkpoints,
                          learned=score(actual, np.vstack(learned)),
                          previous=score(actual, np.vstack(controls)),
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
    package_submission(out)
    if review_timing:
        columns = ["scenario_id", "cutoff_step", "unit_id", "cell_id", "finish_min", "at_horizon",
                   "affected_by_finish", "spread_after_finish"]
        pd.DataFrame(timing, columns=columns).to_csv(out / "dispatch_timing.csv", index=False,
                                                     float_format="%.8f", lineterminator="\n")
    return report
