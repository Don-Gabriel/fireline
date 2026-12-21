"""Coordination, measured: idle unit time, units sent to the same cell, area saved per action.

Every response on the 400 real-terrain fires of the scorecard, watched step by step (fireline/coordination.py).
Writes outputs/coordination.csv (one row a run) and data/results/coordination.json (the summary).

    python scripts/coordination.py --jobs 12
    python scripts/coordination.py --jobs 12 --check     # run again and compare with the record

The runs are the scorecard's runs: where outputs/scorecard_real_six.csv is present, the area of every run is
compared with it and the largest difference is recorded (it must be 0).
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from fireline import coordination                          # noqa: E402
from fireline.scenarios import REAL_CONDITIONS, make_real_scenario   # noqa: E402
from scorecard import strategies                           # noqa: E402

SITES = ["masinagudi", "ooty", "coonoor", "mukurthi"]
SIX = ROOT / "outputs" / "scorecard_real_six.csv"
RUNS = ROOT / "outputs" / "coordination.csv"
RECORD = ROOT / "data" / "results" / "coordination.json"
OURS, GREEDY, NEAREST, NONE = "min-cut containment", "greedy line", "nearest flame", "no intervention"


def run_one(job) -> dict:
    site, kind, seed, k = job
    pol = strategies(False)[k]
    m = coordination.measure(make_real_scenario(site, seed, kind), pol)
    m.update(condition=f"{site}/{kind}", seed=seed, strategy=pol.name)
    return m


def boot_ci(x, rng, n: int = 2000):
    x = np.asarray(x, float)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    return [round(float(np.quantile(means, 0.025)), 1), round(float(np.quantile(means, 0.975)), 1)]


def summary(runs: pd.DataFrame) -> dict:
    key = ["condition", "seed"]
    none = runs[runs["strategy"] == NONE].set_index(key)["final_ha"]
    rng = np.random.default_rng(0)
    out = {"fires": int(len(none)), "responses": {}, "ours_against": {}}
    wide = {name: part.set_index(key) for name, part in runs.groupby("strategy", sort=False)}
    for name, part in wide.items():
        if name == NONE:
            continue
        saved = none.reindex(part.index) - part["final_ha"]
        hours = part["unit_min"].sum() / 60.0
        out["responses"][name] = {
            "idle_min": round(float(part["idle_min"].mean()), 1),
            "idle_share_pct": round(float(part["idle_min"].sum() / part["unit_min"].sum() * 100), 1),
            "acting_min": round(float(part["acting_min"].mean()), 1),
            "travelling_min": round(float(part["travelling_min"].mean()), 1),
            "resting_min": round(float(part["resting_min"].mean()), 1),
            "unit_min": round(float(part["unit_min"].mean()), 1),
            "doubled_orders": round(float(part["doubled_orders"].mean()), 2),
            "fires_with_a_doubled_order": int((part["doubled_orders"] > 0).sum()),
            "failed_attacks": round(float(part["failed_attacks"].mean()), 2),
            "actions": round(float(part["actions"].mean()), 1),
            "saved_ha": round(float(saved.mean()), 1),
            "saved_ha_per_action": round(float(saved.sum() / part["actions"].sum()), 2),
            "saved_ha_per_unit_hour": round(float(saved.sum() / hours), 2),
            "contained_min": round(float(part["end_min"].mean()), 0)}
    ours = wide[OURS]
    for name in (GREEDY, NEAREST):
        other = wide[name].reindex(ours.index)
        out["ours_against"][name] = {
            col: {"fewer": round(float((other[col] - ours[col]).mean()), 1), "ci": boot_ci(other[col] - ours[col], rng),
                  "fires_fewer": int((ours[col] < other[col]).sum()), "fires_more": int((ours[col] > other[col]).sum())}
            for col in ("idle_min", "unit_min", "doubled_orders", "actions")}
    if SIX.exists():                                        # the same runs as the scorecard: the areas must agree
        card = pd.read_csv(SIX).set_index(key + ["strategy"])["final_ha"]
        mine = runs.set_index(key + ["strategy"])["final_ha"]
        out["largest_difference_from_scorecard_ha"] = round(float((mine - card.reindex(mine.index)).abs().max()), 6)
        out["runs_compared_with_scorecard"] = int(card.reindex(mine.index).notna().sum())
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--check", action="store_true", help="compare with data/results/coordination.json; write nothing")
    args = ap.parse_args()
    jobs = [(site, kind, seed, k) for site in SITES for kind in REAL_CONDITIONS for seed in range(args.seeds)
            for k in range(len(strategies(False)))]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        runs = pd.DataFrame(list(pool.map(run_one, jobs, chunksize=4)))
    new = summary(runs)
    print(json.dumps(new, indent=1))
    if args.check:
        old = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}
        old.pop("commit", None)
        same = json.dumps(new, sort_keys=True) == json.dumps(old, sort_keys=True)
        print("The same as the record." if same else "DIFFERENT from the record.")
        raise SystemExit(0 if same else 1)
    RUNS.parent.mkdir(exist_ok=True)
    runs.to_csv(RUNS, index=False)
    try:
        new["commit"] = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        new["commit"] = ""
    RECORD.write_text(json.dumps(new, indent=1) + "\n", encoding="utf-8")
    print(f"written: {RECORD.relative_to(ROOT)}, {RUNS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
