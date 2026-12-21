"""Paired dispatch comparison. Synthetic interventions and a separate fixed CAL01 replay."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import product
import json
import os
from pathlib import Path
from statistics import fmean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if __name__ in ("__main__", "__mp_main__"):
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[key] = "1"

import numpy as np

from fireline import blackout as b, trials
from fireline.blackout_dispatch import Dispatcher
from fireline.blackout_run import Forecaster
from scripts import trial_report

SEEDS = {"arrival": range(4100, 4112), "front": range(4200, 4212)}
CONDITIONS = ((90, "partial"), (180, "partial"), (90, "none"), (90, "total"))
RECORDS = ROOT / "data/results"
MODEL = None


def cases(candidate="arrival"):
    return [(site, seed, factor, turn, outage)
            for site, seed, factor, (turn, outage) in product(
                trials.SITES, SEEDS[candidate], trial_report.FACTORS, CONDITIONS)]


def init(calibration):
    global MODEL
    MODEL = calibration


def evaluate(case, *, candidate="arrival"):
    site, seed, factor, turn, outage = case
    fire, ignition = trials._scenario(site, seed, turn, factor)
    result = dict(site=site, seed=seed, factor=factor, turn=turn, outage=outage)
    control = None
    for arm in ("legacy", candidate):
        _, initial, outcome = trials._arm(fire.copy(), ignition, seed, outage, MODEL,
                                          "edge", False, policy=arm, full_initial=True)
        if control is not None and not np.array_equal(initial, control):
            raise ValueError("Different initial forecast")
        control = initial
        result.update({arm + "_" + k: v for k, v in outcome.items()})
    return result


def _stats(rows, candidate):
    changes = defaultdict(int)
    wins = losses = 0
    for row in rows:
        d = row["legacy_ha"] - row[candidate + "_ha"]
        changes[row["site"], row["seed"]] += d
        wins += d > 0
        losses += d < 0
    rng = np.random.default_rng(trial_report.BOOTSTRAP_SEED)
    draws = rng.choice([changes[k] for k in sorted(changes)],
                       size=(trial_report.RESAMPLES, len(changes)))
    n = len(rows)
    out = dict(n=n, clusters=len(changes), wins=wins, losses=losses, ties=n-wins-losses,
               delta_ha=sum(changes.values())/n,
               ci95_ha=np.percentile(draws.sum(axis=1)/n, [2.5, 97.5]).tolist(),
               seed_ci95_ha=trial_report.seed_interval(rows, "legacy", candidate))
    if candidate == "front":
        out["ci975_ha"] = np.percentile(draws.sum(axis=1)/n, [1.25, 98.75]).tolist()
    for arm in ("legacy", candidate):
        for key in ("attempts", "lines", "ha"):
            out[arm + "_" + key] = fmean(r[arm + "_" + key] for r in rows)
        out[arm + "_stops"] = sum(r[arm + "_stop"] is not None for r in rows)
    return out


def summary(rows, candidate="arrival"):
    expected = set(cases(candidate))
    for row in rows:
        key = tuple(row[k] for k in ("site", "seed", "factor", "turn", "outage"))
        if key not in expected:
            raise ValueError(f"Unexpected or duplicate trial {key}")
        expected.remove(key)
        for arm in ("legacy", candidate):
            area, attempts, lines, stop = (row[arm + "_" + k] for k in ("ha", "attempts", "lines", "stop"))
            if (any(type(n) is not int for n in (area, attempts, lines))
                    or not 1 <= area <= 4096 or not 0 <= lines <= attempts <= 6*6*len(trials.DECISIONS)
                    or (stop is not None and (type(stop) is not int or stop % 10 or not 120 <= stop <= 480))):
                raise ValueError(f"Invalid results in {key}")
    if expected:
        raise ValueError(f"Missing {len(expected)} cases")
    result = {loss: _stats([r for r in rows if r["outage"] == loss], candidate)
              for loss in ("partial", "none", "total")}
    partial = [r for r in rows if r["outage"] == "partial"]
    for name in ("factor", "turn", "site"):
        result[name] = {str(v): _stats([r for r in partial if r[name] == v], candidate)
                        for v in sorted({r[name] for r in partial})}
    main = result["partial"]
    if candidate == "front":
        result["candidate"] = candidate
    bounds = main.get("ci975_ha", main["ci95_ha"])
    result["eligible"] = (bounds[0] > 0
                          and main[candidate + "_stops"] >= main["legacy_stops"]
                          and all(result[loss]["ci95_ha"][1] >= 0 for loss in ("none", "total")))
    return result


def classify(labels, work):
    """Which deadlines can we resolve from a fixed, two-horizon truth record?"""
    counts = dict(targets=0, burning=0, already_affected=0, new30=0, new30_by_finish=0,
                  new60_only=0, new60_only_by_finish=0, outside=0)
    for cell, finish in work:
        active, affected, soon, later = labels[cell]
        counts["targets"] += 1
        if active:
            counts["burning"] += 1
        elif affected:
            counts["already_affected"] += 1
        elif soon:
            counts["new30"] += 1
            counts["new30_by_finish"] += int(finish >= 3)
        elif later:
            counts["new60_only"] += 1
            counts["new60_only_by_finish"] += int(finish >= 6)
        else:
            counts["outside"] += 1
    return counts


def audit(archive, candidate="arrival"):
    data, _ = b.load_archive(archive)
    land = b.terrain_features(data["terrain"])
    predictor = Forecaster(data, land, "CAL01")
    dispatch = {p: Dispatcher(data["resources"], policy=p) for p in ("legacy", candidate)}
    sums = {p: Counter() for p in ("legacy", candidate)}
    xs, ys = [], []
    for step in b.STEPS:
        models = b.fit(np.vstack(xs), np.vstack(ys), np.tile(land[-1].ravel(), len(xs))) if xs else None
        x, probabilities, _, _ = predictor.forecast(step, models)
        jobs = {}
        for policy, d in dispatch.items():
            d.plan(step, probabilities, land[-1])
            jobs[policy] = [(c, t-step) for u in d.units for t, c, work in u.schedule if work]
        y = b.labels(data, step, land[-1])
        for policy in ("legacy", candidate):
            sums[policy].update(classify(y, jobs[policy]))
        xs.append(x)
        ys.append(y)
    return sums

def table(report):
    """Build the paired outcome tables from validated one-row-per-case records."""
    candidate = report.get("candidate", "arrival")
    groups = [("Partial outage", report["partial"]), ("Normal reports", report["none"]),
              ("Total outage", report["total"])]
    groups += [(f"Partial · {factor}×", report["factor"][str(factor)]) for factor in trial_report.FACTORS]
    groups += [(f"Partial · {turn}°", report["turn"][str(turn)]) for turn in (90, 180)]
    rows = ["| Condition | Pairs | Area at 8 h (ha) | Decrease (ha), 95% interval | Wins / ties / losses |",
            "|---|---:|---:|---:|---:|"]
    for label, r in groups:
        lo, hi = r["ci95_ha"]
        rows.append(f"| {label} | {r['n']} | {r['legacy_ha']:.2f} / {r[candidate + '_ha']:.2f} | "
                    f"{r['delta_ha']:+.3f} ({lo:+.3f} to {hi:+.3f}) | "
                    f"{r['wins']} / {r['ties']} / {r['losses']} |")
    rows += ["", "| Condition | Attempts per case | Completed cells per case | Full stops |",
             "|---|---:|---:|---:|"]
    for label, r in groups:
        rows.append(f"| {label} | {r['legacy_attempts']:.2f} / {r[candidate + '_attempts']:.2f} | "
                    f"{r['legacy_lines']:.2f} / {r[candidate + '_lines']:.2f} | "
                    f"{r['legacy_stops']} / {r[candidate + '_stops']} |")
    return "\n".join(rows)


def audit_table(audit_data):
    candidate = "front" if "front" in audit_data else "arrival"
    rows = ["| Dispatch rule | Targets | Burning now | Affected earlier | New by 30 | New in 30–60 | Outside 60 | "
            "New by completion, lower bound |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for policy in ("legacy", candidate):
        r = audit_data[policy]
        rows.append(f"| {policy.capitalize()} | {r['targets']} | {r['burning']} | {r['already_affected']} | "
                    f"{r['new30']} | {r['new60_only']} | {r['outside']} | "
                    f"{r['new30_by_finish'] + r['new60_only_by_finish']} |")
    return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?")
    parser.add_argument("--workers", type=int, choices=range(1, 13), default=4)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--candidate", choices=tuple(SEEDS), default="arrival")
    parser.add_argument("--report-only", action="store_true", help="verify published rows without the archive")
    parser.add_argument("--check", action="store_true", help="compare the fresh results with the public evidence")
    args = parser.parse_args()
    candidate = args.candidate
    prefix = "dispatch" if candidate == "arrival" else "front"
    args.out = args.out or ROOT / "outputs" / (prefix + "-study")
    if args.report_only:
        rows = [json.loads(s) for s in (RECORDS / f"{prefix}_pairs.jsonl").read_text().splitlines()]
        result = summary(rows, candidate)
        if result != json.loads((RECORDS / f"{prefix}_summary.json").read_text()):
            raise SystemExit("Summary differs from the public record")
        report = (ROOT / "docs/DISPATCH_STUDY.md").read_text(encoding="utf-8")
        audit_data = json.loads((RECORDS / f"{prefix}_calibration.json").read_text())
        if table(result) not in report or audit_table(audit_data) not in report:
            raise SystemExit("Dispatch tables differ from the published report")
        print("The 720 synthetic case records match the published summary.")
    else:
        if not args.archive or args.out.resolve() == RECORDS.resolve():
            parser.error("Use the local archive and a separate output directory")
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / f"{prefix}_pairs.jsonl"
        temporary = path.with_suffix(".part")
        calibration = trials.calibrate(args.archive)
        with ProcessPoolExecutor(args.workers, initializer=init, initargs=(calibration,)) as pool:
            with temporary.open("w", encoding="utf-8", newline="\n") as stream:
                for n, row in enumerate(pool.map(partial(evaluate, candidate=candidate), cases(candidate)), 1):
                    stream.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
                    if n % 24 == 0:
                        stream.flush()
                        print(f"{n}/720", flush=True)
        result = summary([json.loads(s) for s in temporary.read_text().splitlines()], candidate)
        temporary.replace(path)
        for name, data in [(prefix + "_summary", result), (prefix + "_calibration", audit(args.archive, candidate))]:
            (args.out / (name + ".json")).write_text(json.dumps(data, sort_keys=True, indent=2,
                  allow_nan=False) + "\n", encoding="utf-8", newline="\n")
        if args.check:
            for name in (path.name, f"{prefix}_summary.json", f"{prefix}_calibration.json"):
                if (args.out / name).read_text() != (RECORDS / name).read_text():
                    raise SystemExit("Different from public record: " + name)
    print(json.dumps(result["partial"], indent=2), "Eligible:", result["eligible"])


if __name__ == "__main__":
    main()
