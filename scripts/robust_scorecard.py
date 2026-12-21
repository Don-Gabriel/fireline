"""Re-run the 400 public double-rate fires with two different first orders. See docs/ROBUST.md."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fireline.env import FirelineEnv, Scenario  # noqa: E402
from fireline.mincut import MinCutContainment  # noqa: E402
from fireline.robust import projection, stronger_plan  # noqa: E402
from fireline.scenarios import REAL_CONDITIONS, make_real_scenario  # noqa: E402
from scripts.reproduce import SITES, results_sha256  # noqa: E402

PLAIN, ROBUST = "expected first order", "checked first order"
REFERENCE = "outputs/scorecard_real_spread2.csv"
RECORD = ROOT / "data/results/robust.json"


def _finish(env: FirelineEnv, policy: MinCutContainment) -> dict:
    # Retain the selected first queues and the usual timing of the next re-plan. All subsequent
    # plans use the standard solver with observed rates, even if direct attack was initially ruled out.
    policy.direct_attack, policy.standoffs = True, MinCutContainment().standoffs
    policy.replan = False  # even a direct attack must execute once before it can be re-aimed
    last_event = max((e[0] for e in env.sc.events), default=-1)
    while env.sim.step_index < env.sc.steps:
        if env.sim.step_index > last_event and env.remaining == 0:
            break
        env.step(policy.act(env))
        policy.replan = True
    return env.metrics()


def compare(sc: Scenario) -> tuple[dict, dict]:
    """Same realized 2x fire from ignition. Only the opening order assumes 1x spread."""
    actual = FirelineEnv(replace(sc, fuel=replace(sc.fuel, r_ref=2 * sc.fuel.r_ref)))
    for _ in range(sc.dispatch_delay):
        actual.step({})
    expected = projection(actual, 0.5)
    plan = MinCutContainment()
    plan.reset(expected)
    plan.act(expected)
    held, alternative = stronger_plan(expected, plan)
    plain = _finish(deepcopy(actual), plan)
    checked = _finish(actual, alternative) if alternative is not None else plain.copy()
    plain.update(strategy=PLAIN, changed=False, held_double=held)
    checked.update(strategy=ROBUST, changed=alternative is not None, held_double=held or alternative is not None)
    return plain, checked


def run_one(job):
    site, kind, seed = job
    sc = make_real_scenario(site, seed, kind)
    return [dict(row, condition=f"{site}/{kind}", seed=seed, scenario=sc.name) for row in compare(sc)]


def summary(rows: pd.DataFrame) -> dict:
    data = rows.pivot(index=["condition", "seed", "scenario"], columns="strategy", values="final_ha")
    if data.isna().any().any():
        raise ValueError("Unpaired scorecard cases")
    by_strategy = {}
    for name, part in rows.groupby("strategy"):
        by_strategy[name] = {"area_ha": round(float(part.final_ha.mean()), 2),
                             "contained": int(part.contained.sum()), "actions": round(float(part.actions.mean()), 2),
                             "burnovers": int(part.burnovers.sum())}
    diff = data[PLAIN] - data[ROBUST]
    # A given site's seed is reused in related conditions. Resample whole site-seed groups.
    sites = diff.index.get_level_values("condition").str.split("/").str[0]
    pairs = diff.groupby([sites, diff.index.get_level_values("seed")]).mean().to_numpy()
    means = np.random.default_rng(17).choice(pairs, size=(5000, len(pairs))).mean(axis=1)
    return {"fires": len(data), "strategies": by_strategy,
            "changed": int(rows.loc[rows.strategy == ROBUST, "changed"].sum()),
            "held_double": int(rows.loc[rows.strategy == ROBUST, "held_double"].sum()),
            "saved_ha": round(float(diff.mean()), 2),
            "interval_95_ha": np.quantile(means, [0.025, 0.975]).round(2).tolist(),
            "smaller": int((diff > 0).sum()), "larger": int((diff < 0).sum())}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="compare the summary without writing it")
    ap.add_argument("--reference", type=Path, default=ROOT / REFERENCE)
    args = ap.parse_args()
    old = json.loads((ROOT / "data/results/reproduce.json").read_text(encoding="utf-8"))
    digest = old["steps"]["double"]["results"][REFERENCE]
    if not args.reference.exists() or results_sha256(args.reference) != digest:
        ap.error("Rebuild the double-rate reference first using the command in docs/ROBUST.md")
    jobs = [(site, condition, i) for site in SITES for condition in REAL_CONDITIONS for i in range(20)]
    runs = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for i, pair in enumerate(pool.map(run_one, jobs), start=1):
            runs.extend(pair)
            if i % 20 == 0:
                print(f"{i}/{len(jobs)} scenarios", flush=True)
    new = pd.DataFrame(runs)
    reference = pd.read_csv(args.reference)
    rows = pd.concat([reference, new], ignore_index=True)
    out = {"reference_sha256_excluding_timings": digest, "all": summary(rows)}
    for kind in REAL_CONDITIONS:
        out[kind] = summary(rows[rows.condition.str.endswith("/" + kind)])
    print(json.dumps(out["all"], indent=2))
    if args.check:
        raise SystemExit(0 if out == json.loads(RECORD.read_text(encoding="utf-8")) else 1)
    new.to_csv(ROOT / "outputs/robust.csv", index=False)
    RECORD.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
