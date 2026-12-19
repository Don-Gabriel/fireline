"""Paired comparison of strategies on identical scenarios.

    python scripts/scorecard.py --seeds 30 --conditions steady windshift second_ignition

Writes outputs/scorecard.csv and prints a summary with bootstrap confidence intervals.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fireline.env import FirelineEnv                      # noqa: E402
from fireline.mincut import MinCutContainment             # noqa: E402
from fireline.policies import BASELINES, NoIntervention    # noqa: E402
from fireline.realdata import SITES                       # noqa: E402
from fireline.scenarios import (CONDITIONS, IGNITIONS, REAL_CONDITIONS, STATIONS, make_real_scenario,  # noqa: E402
                                make_scenario)


def strategies(ablations: bool):
    nearest, *others = [cls() for cls in BASELINES]
    out = [NoIntervention(), nearest, MinCutContainment(), *others]
    if ablations:
        extra = [("with wind ensemble", MinCutContainment(members=12)),
                 ("no re-plan", MinCutContainment(replan=False)),
                 ("no feasibility check", MinCutContainment(feasibility=False))]
        for label, pol in extra:
            pol.name = f"min-cut: {label}"
            out.append(pol)
    return out


def run_one(job) -> dict:
    """One strategy on one scenario. Top-level so that it can run in a worker process."""
    condition, site, kind, seed, k, crews, helis, ablations, ignition, station, spread = job
    pol = strategies(ablations)[k]
    sc = (make_real_scenario(site, seed, kind, n_crews=crews, n_helis=helis, ignition=ignition, station=station) if site
          else make_scenario(seed, kind, n_crews=crews, n_helis=helis))
    if spread != 1.0:                       # the same fires with every spread rate multiplied (a sensitivity run)
        sc = replace(sc, fuel=replace(sc.fuel, r_ref=sc.fuel.r_ref * spread))
    env = FirelineEnv(sc)
    t0 = time.perf_counter()
    m = env.run(pol)
    m.update(condition=condition, seed=seed, strategy=pol.name, scenario=sc.name, run_s=time.perf_counter() - t0,
             plan_ms=float(np.mean(getattr(pol, "plan_ms", []) or [np.nan])),
             plan_ms_max=float(np.max(getattr(pol, "plan_ms", []) or [np.nan])))
    return m


def boot_ci(x: np.ndarray, rng, n: int = 2000):
    x = np.asarray(x, float)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--conditions", nargs="+", default=None, choices=CONDITIONS + REAL_CONDITIONS)
    ap.add_argument("--sites", nargs="+", default=None, choices=list(SITES),
                    help="run on real Nilgiris terrain and recorded weather (data/real/)")
    ap.add_argument("--ignition", default="uniform", choices=IGNITIONS,
                    help="with --sites: where fires start. risk = in proportion to the fire-risk model's map")
    ap.add_argument("--station", default="built", choices=STATIONS,
                    help="with --sites: where the units wait (see fireline.scenarios.site_stations)")
    ap.add_argument("--crews", type=int, default=4)
    ap.add_argument("--helis", type=int, default=1)
    ap.add_argument("--ablations", action="store_true")
    ap.add_argument("--spread", type=float, default=1.0,
                    help="multiply the base spread rate, for example 2.0 (see scripts/validate_growth.py for why)")
    ap.add_argument("--out", default="outputs/scorecard.csv")
    ap.add_argument("--jobs", type=int, default=1,
                    help="worker processes; timings (plan_ms, run_s) are only trustworthy with 1")
    args = ap.parse_args()
    if args.conditions is None:
        args.conditions = list(REAL_CONDITIONS) if args.sites else ["steady"]

    # With --sites the scenarios use real terrain and recorded weather; otherwise generated terrain.
    cases = ([(f"{site}/{c}", site, c) for site in args.sites for c in args.conditions] if args.sites
             else [(c, None, c) for c in args.conditions])
    jobs = [(condition, site, kind, seed, k, args.crews, args.helis, args.ablations, args.ignition, args.station,
             args.spread)
            for condition, site, kind in cases for seed in range(args.seeds)
            for k in range(len(strategies(args.ablations)))]
    t_start = time.perf_counter()
    if args.jobs > 1:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            rows = list(pool.map(run_one, jobs, chunksize=4))
    else:
        rows = [run_one(job) for job in jobs]
    df = pd.DataFrame(rows)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)

    rng = np.random.default_rng(0)
    pd.set_option("display.width", 200)
    print(f"{len(df)} runs in {time.perf_counter() - t_start:.0f} s  ->  {out}")
    for condition, part in df.groupby("condition", sort=False):
        print(f"\n=== {condition}: {part['seed'].nunique()} scenarios, {args.crews} crews + {args.helis} heli ===")
        summary = part.groupby("strategy", sort=False).agg(
            final_ha=("final_ha", "mean"), value_lost=("value_lost", "mean"),
            contained_pct=("contained", lambda s: 100.0 * s.mean()),
            containment_min=("containment_min", "mean"), actions=("actions", "mean"),
            travel_km=("travel_km", "mean"), burnovers=("burnovers", "mean"),
            plan_ms=("plan_ms", "mean"), run_s=("run_s", "mean"))
        print(summary.round(1).to_string())
        wide = part.pivot(index="seed", columns="strategy", values="final_ha")
        base = "no intervention"
        for name in wide.columns:
            if name == base:
                continue
            saved = (wide[base] - wide[name]).to_numpy()
            lo, hi = boot_ci(saved, rng)
            sub = part[part["strategy"] == name].set_index("seed")
            per_action = saved.sum() / max(sub["actions"].sum(), 1)
            per_km = saved.sum() / max(sub["travel_km"].sum(), 1e-9)
            print(f"  {name:32s} saves {saved.mean():7.1f} ha vs no intervention (95% CI {lo:.1f} to {hi:.1f}); "
                  f"{per_action:.2f} ha/action, {per_km:.2f} ha/km")
        ours = "min-cut containment"
        rivals = [cls.name for cls in BASELINES if cls.name in wide]
        for rival in rivals if ours in wide else []:
            diff = (wide[rival] - wide[ours]).to_numpy()
            lo, hi = boot_ci(diff, rng)
            wins = int((diff > 0).sum())
            print(f"  min-cut vs {rival}: {diff.mean():+.1f} ha less burned (95% CI {lo:.1f} to {hi:.1f}); "
                  f"better in {wins}/{len(diff)}, worse in {int((diff < 0).sum())}/{len(diff)}")
        if rivals and ours in wide:
            strongest = min(rivals, key=lambda r: float(wide[r].mean()))
            print(f"  strongest baseline on area here: {strongest} ({wide[strongest].mean():.1f} ha; min-cut {wide[ours].mean():.1f} ha)")


if __name__ == "__main__":
    main()
