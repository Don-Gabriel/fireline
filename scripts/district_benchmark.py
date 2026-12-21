"""Replay the same six responses at 20 reproducible sites beyond the four reference sheets."""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
from statistics import mean
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline import district
from fireline.env import FirelineEnv
from fireline.scenarios import REAL_CONDITIONS
from scripts.scorecard import strategies

RECORD = ROOT / "data/results/district.json"


def cases(n):
    points = district.random_points(n, seed=167)
    return [(lat, lon, seed, condition, speed)
            for seed, (lat, lon) in enumerate(points, 200)
            for condition in REAL_CONDITIONS for speed in (0.5, 1.0, 2.0)]


def run(job):
    lat, lon, seed, condition, speed = job
    scene = district.district_scenario(lat, lon, seed=seed, condition=condition)
    scene = replace(scene, fuel=replace(scene.fuel, r_ref=scene.fuel.r_ref * speed))
    rows = []
    for policy in strategies(False):
        started = time.perf_counter()
        m = FirelineEnv(scene).run(policy)
        rows.append(dict(scenario=scene.name, condition=condition, seed=seed, speed=speed,
                         strategy=policy.name, ha=m["final_ha"], actions=m["actions"],
                         km=m["travel_km"], contained=bool(m["contained"]), minutes=m["containment_min"],
                         elapsed=time.perf_counter()-started))
    return rows


def summary(rows):
    groups, pairs = defaultdict(list), defaultdict(list)
    for row in rows:
        pairs[row["scenario"], row["speed"]].append(row["strategy"])
        for key in ("all", row["condition"]):
            groups[row["speed"], key, row["strategy"]].append(row)
    required = sorted(p.name for p in strategies(False))
    if not pairs or any(sorted(v) != required for v in pairs.values()):
        raise ValueError("Every fire and speed must have exactly one of each response")
    table = []
    for (speed, kind, strategy), sample in sorted(groups.items()):
        mins = [r["minutes"] for r in sample if r["contained"] and r["minutes"] is not None]
        table.append(dict(speed=speed, condition=kind, strategy=strategy, n=len(sample),
                          minutes=round(mean(mins), 2) if mins else None,
                          **{k:round(mean(float(r[k]) for r in sample), 4) for k in ("ha","actions","km","contained")}))
    return dict(runs=len(rows), paired_cases=len(pairs), table=table)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs", default=4, type=int)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    jobs = cases(20)
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        rows = [r for group in pool.map(run, jobs) for r in group]
    result = summary(rows)
    result["sites"] = [{"seed":i,"lat":round(a,7),"lon":round(b,7)} for a,b,i,_,_ in jobs[::15]]
    out = ROOT / "outputs/district_runs.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, default=float), encoding="utf-8")
    if args.check:
        if result != json.loads(RECORD.read_text(encoding="utf-8")):
            raise SystemExit("District results differ")
    else:
        RECORD.write_text(json.dumps(result, indent=1)+"\n", encoding="utf-8")
    print(result["runs"], "runs,", result["paired_cases"], "complete paired cases")
    for r in result["table"]:
        if r["condition"] == "all":
            print(r["speed"], r["strategy"], r["ha"], "ha", r["contained"])


if __name__ == "__main__":
    main()
