"""How far each response is from the best that any plan could do.

Two measurements, written to data/results/gap.json:

  floor   On the 400 real-terrain fires of the scorecard: the area that burns under every possible plan
          (fireline/bound.py), against what each response burned. The difference is the most that any
          plan, however clever, could still save on that fire.
  exact   On small cases, where every plan can be tried (fireline/exact.py): the best plan there is,
          against what each response did.
  price   Our planner prices one action at 2 hectares. The same 400 fires with that price turned down:
          what it then burns, how much more work it does, and how near the floor it gets.

    python scripts/gap.py --jobs 12            # both
    python scripts/gap.py --only floor
    python scripts/gap.py --check              # run again and compare with the file on record

The floor reads outputs/scorecard_real_six.csv, which `python scripts/reproduce.py --only baselines` writes.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fireline import bound, exact                          # noqa: E402
from fireline.env import FirelineEnv                       # noqa: E402
from fireline.mincut import MinCutContainment              # noqa: E402
from fireline.scenarios import make_real_scenario          # noqa: E402

SIX = ROOT / "outputs" / "scorecard_real_six.csv"
RECORD = ROOT / "data" / "results" / "gap.json"
OURS, GREEDY, NEAREST = "min-cut containment", "greedy line", "nearest flame"


def boot_ci(x, rng, n: int = 2000):
    x = np.asarray(x, float)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    return [round(float(np.quantile(means, 0.025)), 2), round(float(np.quantile(means, 0.975)), 2)]


def floor_one(job) -> dict:
    condition, seed = job
    site, kind = condition.split("/")
    out = bound.floor(make_real_scenario(site, int(seed), kind))
    out.update(condition=condition, seed=int(seed))
    return out


def floor_part(jobs: int) -> dict:
    if not SIX.exists():
        raise SystemExit(f"{SIX.relative_to(ROOT)} is missing. Run: python scripts/reproduce.py --only baselines")
    runs = pd.read_csv(SIX)
    fires = sorted({(c, int(s)) for c, s in zip(runs["condition"], runs["seed"])})
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        floors = pd.DataFrame(list(pool.map(floor_one, fires, chunksize=8)))
    wide = runs.pivot(index=["condition", "seed"], columns="strategy", values="final_ha")
    burned = runs.pivot(index=["condition", "seed"], columns="strategy", values="burned_ha")
    table = floors.set_index(["condition", "seed"]).join(wide)
    rng = np.random.default_rng(0)
    below = {name: int((burned[name].reindex(table.index) < table["floor_ha"] - 1e-9).sum()) for name in wide.columns}
    out = {"fires": int(len(table)), "floor_ha": round(float(table["floor_ha"].mean()), 2),
           "at_dispatch_ha": round(float(table["at_dispatch_ha"].mean()), 2),
           "first_effect_min": round(float(table["first_effect_min"].mean()), 1),
           "runs_below_the_floor": below,                    # must be 0 for every response, or the floor is wrong
           "responses": {}, "by_kind": {}}
    for name in wide.columns:
        over = table[name] - table["floor_ha"]
        out["responses"][name] = {"final_ha": round(float(table[name].mean()), 2), "above_floor_ha": round(float(over.mean()), 2),
                                  "above_floor_ci": boot_ci(over, rng), "at_floor": int((over <= 1e-9).sum()),
                                  "within_1_ha": int((over <= 1.0 + 1e-9).sum()), "worst_ha": round(float(over.max()), 1)}
    kind = table.index.get_level_values("condition").str.split("/").str[1]
    for k in sorted(set(kind)):
        part = table[kind == k]
        out["by_kind"][k] = {"fires": int(len(part)), "floor_ha": round(float(part["floor_ha"].mean()), 2),
                             **{name: round(float(part[name].mean()), 2) for name in (OURS, GREEDY, NEAREST)}}
    return out


def exact_part(jobs: int, cases: int) -> dict:
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        rows = list(pool.map(exact.solve_case, range(cases), chunksize=1))
    return exact.summary(rows)


PRICES = (1.0, 0.5, 0.1)                                   # hectares one action is priced at; the planner ships with 2.0


def price_one(job) -> dict:
    condition, seed, lam = job
    site, kind = condition.split("/")
    sc = make_real_scenario(site, int(seed), kind)
    env = FirelineEnv(sc)
    m = env.run(MinCutContainment(lam=lam))
    return {"condition": condition, "seed": int(seed), "price": lam, "final_ha": m["final_ha"], "actions": m["actions"],
            "travel_km": m["travel_km"], "contained": m["contained"], "containment_min": m["containment_min"]}


def price_part(jobs: int) -> dict:
    if not SIX.exists():
        raise SystemExit(f"{SIX.relative_to(ROOT)} is missing. Run: python scripts/reproduce.py --only baselines")
    runs = pd.read_csv(SIX)
    fires = sorted({(c, int(s)) for c, s in zip(runs["condition"], runs["seed"])})
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        floors = pd.DataFrame(list(pool.map(floor_one, fires, chunksize=8))).set_index(["condition", "seed"])["floor_ha"]
        new = pd.DataFrame(list(pool.map(price_one, [(c, s, lam) for c, s in fires for lam in PRICES], chunksize=8)))
    shipped = runs[runs["strategy"] == OURS].assign(price=2.0)
    cols = ["condition", "seed", "price", "final_ha", "actions", "travel_km", "contained", "containment_min"]
    table = pd.concat([shipped[cols], new[cols]])
    greedy = runs[runs["strategy"] == GREEDY].set_index(["condition", "seed"])
    base = shipped.set_index(["condition", "seed"])
    rng = np.random.default_rng(0)
    out = {"fires": len(fires), "greedy_line": {"final_ha": round(float(greedy["final_ha"].mean()), 2), "actions": round(float(greedy["actions"].mean()), 1)},
           "prices": {}}
    for lam in (2.0, *PRICES):
        part = table[table["price"] == lam].set_index(["condition", "seed"])
        over = part["final_ha"] - floors.reindex(part.index)
        less = base["final_ha"] - part["final_ha"].reindex(base.index)
        vs_greedy = greedy["final_ha"] - part["final_ha"].reindex(greedy.index)
        out["prices"][str(lam)] = {
            "final_ha": round(float(part["final_ha"].mean()), 2), "actions": round(float(part["actions"].mean()), 1),
            "travel_km": round(float(part["travel_km"].mean()), 1), "contained_pct": round(float(part["contained"].mean() * 100), 1),
            "containment_min": round(float(part["containment_min"].mean()), 0),
            "above_floor_ha": round(float(over.mean()), 2), "at_floor": int((over <= 1e-9).sum()),
            "less_than_shipped_ha": round(float(less.mean()), 2), "less_than_shipped_ci": boot_ci(less, rng),
            "less_than_greedy_ha": round(float(vs_greedy.mean()), 2), "less_than_greedy_ci": boot_ci(vs_greedy, rng),
            "fewer_actions_than_greedy": round(float((greedy["actions"] - part["actions"].reindex(greedy.index)).mean()), 1)}
    return out


def commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", choices=["floor", "exact", "price"])
    ap.add_argument("--cases", type=int, default=exact.CASES, help="how many small cases to solve exactly")
    ap.add_argument("--check", action="store_true", help="run again and compare with data/results/gap.json; write nothing")
    args = ap.parse_args()
    record = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}
    new = {}
    for key, run in (("floor", lambda: floor_part(args.jobs)), ("exact", lambda: exact_part(args.jobs, args.cases)),
                     ("price", lambda: price_part(args.jobs))):
        if args.only and args.only != key:
            continue
        t0 = time.perf_counter()
        new[key] = run()
        print(f"{key}: {time.perf_counter() - t0:.0f} s")
        print(json.dumps(new[key], indent=1)[:3000])
    if args.check:
        different = [k for k in new if json.dumps(new[k], sort_keys=True) != json.dumps(record.get(k), sort_keys=True)]
        print("The same as the record." if not different else f"DIFFERENT from the record: {', '.join(different)}")
        raise SystemExit(1 if different else 0)
    record.update(new)
    record["commit"] = commit()
    RECORD.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(f"written: {RECORD.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
