"""Does the fire-risk model help the response? A like-for-like test inside the simulator.

    python scripts/risk_link_experiment.py --jobs 12

Fires are started where satellites really detected fires that the risk map never saw (two folds, see
data/model/risk_map.npz). The same fire, weather and planner are then run three times, with the units
waiting at three different stations:

  built  the most built-up block of the site (the rule used before the risk model existed)
  risk   the cell with the least risk-weighted distance to fuel
  even   the same rule without the risk: least distance to fuel

Writes outputs/risk_link.csv and docs/RISK_LINK.md (every sentence of the verdict is chosen by the numbers).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline import risklink                                                   # noqa: E402
from fireline.env import FirelineEnv                                            # noqa: E402
from fireline.mincut import MinCutContainment                                   # noqa: E402
from fireline.realdata import SITES                                             # noqa: E402
from fireline.scenarios import STATIONS, _site, make_real_scenario, site_stations  # noqa: E402

CONDITIONS = ("dry_day", "worst_days")


def run_one(job) -> dict:
    fold, site, cell, date, condition, seed, station = job
    sc = make_real_scenario(site, seed, condition, station=station, risk_map=fold, ignition_cell=cell)
    m = FirelineEnv(sc).run(MinCutContainment())
    base = sc.units[0][1]
    fire = sc.ignitions[0]
    m.update(fold=fold, site=site, cell=f"{fire[0]}_{fire[1]}", detected=date, condition=condition, seed=seed,
             station=station, km_station_to_fire=float(np.hypot(base[0] - fire[0], base[1] - fire[1]) * 0.1))
    return m


def boot_ci(x, rng, n: int = 4000):
    x = np.asarray(x, float)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--seeds", type=int, default=2, help="weather draws per recorded fire and condition")
    ap.add_argument("--max-fires", type=int, default=30, help="recorded fires used per site and fold")
    args = ap.parse_args()
    _, meta = risklink.load_risk_map("held_out")
    folds = meta["folds"]
    pick = np.random.default_rng(0)

    jobs, used = [], []
    for fold, info in folds.items():
        y0, y1 = info["test_fires"]
        for site in SITES:
            land = _site(site)[0]
            stations = site_stations(site, fold)
            allowed = risklink.can_start_here(land, tuple(stations.values()))
            starts = {}
            for r, c, d in risklink.recorded_fires(site, y0, y1):
                cell = risklink.nearest_allowed((r, c), allowed)
                if cell is not None:
                    starts.setdefault(cell, d)
            cells = sorted(starts)
            if len(cells) > args.max_fires:
                cells = [cells[i] for i in sorted(pick.choice(len(cells), size=args.max_fires, replace=False))]
            used.append({"fold": fold, "site": site, "test_years": f"{y0}-{y1}",
                         "detections": len(risklink.recorded_fires(site, y0, y1)), "start_cells": len(cells),
                         **{f"station_{k}": list(v) for k, v in stations.items()}})
            for i, cell in enumerate(cells):
                for condition in CONDITIONS:
                    for s in range(args.seeds):
                        for station in STATIONS:
                            jobs.append((fold, site, cell, starts[cell], condition, 5000 + 17 * i + s, station))
    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(run_one, jobs, chunksize=6))
    df = pd.DataFrame(rows)
    (ROOT / "outputs").mkdir(exist_ok=True)
    df.to_csv(ROOT / "outputs" / "risk_link.csv", index=False)
    print(f"{len(df)} runs in {time.perf_counter() - t0:.0f} s")

    rng = np.random.default_rng(0)
    key = ["fold", "site", "cell", "condition", "seed"]
    wide = df.pivot_table(index=key, columns="station", values=["final_ha", "km_station_to_fire", "containment_min",
                                                                 "value_lost", "contained"]).reset_index()

    def compare(part, other):
        d = (part[("final_ha", other)] - part[("final_ha", "risk")]).to_numpy()
        lo, hi = boot_ci(d, rng)
        return {"n": int(len(d)), "mean": float(d.mean()), "lo": lo, "hi": hi, "better": int((d > 0.05).sum()),
                "worse": int((d < -0.05).sum())}

    def means(part):
        return {s: {"ha": float(part[("final_ha", s)].mean()), "km": float(part[("km_station_to_fire", s)].mean()),
                    "contained": float(part[("contained", s)].mean()), "value_lost": float(part[("value_lost", s)].mean())}
                for s in STATIONS}

    results = {"used": used, "pooled": {"means": means(wide), "vs_built": compare(wide, "built"),
                                        "vs_even": compare(wide, "even")}, "by_site": {}, "by_condition": {}}
    for site, part in wide.groupby("site", sort=False):
        results["by_site"][site] = {"fires": int(part["cell"].nunique()), "means": means(part),
                                    "vs_built": compare(part, "built"), "vs_even": compare(part, "even")}
    for cond, part in wide.groupby("condition", sort=False):
        results["by_condition"][cond] = {"means": means(part), "vs_built": compare(part, "built"),
                                         "vs_even": compare(part, "even")}
    (ROOT / "outputs" / "risk_link.json").write_text(json.dumps(results, indent=1))

    # ---- the write-up -------------------------------------------------------------------------
    P = results["pooled"]

    def ci(c):
        return f"{c['mean']:+.1f} ha ({c['lo']:+.1f} to {c['hi']:+.1f}); better in {c['better']}, worse in {c['worse']} of {c['n']}"

    def verdict(c, name):
        if c["lo"] > 0:
            return f"Against the {name} station the risk-sited station burns less, and the interval excludes zero."
        if c["hi"] < 0:
            return f"Against the {name} station the risk-sited station burns MORE, and the interval excludes zero."
        return f"Against the {name} station there is no reliable difference: the interval includes zero."

    n_fires = sum(u["start_cells"] for u in used)
    md = ["# Risk model and simulator, linked: does it help the response?", "",
          f"Written by `scripts/risk_link_experiment.py` from its last run ({time.strftime('%d %b %Y, %H:%M')}). "
          "Numbers: `outputs/risk_link.json`.", "",
          "## What is linked", "",
          "- `fireline/risklink.py` reads the regional risk map (1 km cells) onto each simulation site (100 m cells).",
          "- `make_real_scenario(..., ignition='risk')` starts fires in proportion to that risk; "
          "`ignition_cell=` starts one where a satellite really detected a fire.",
          "- `make_real_scenario(..., station='risk')` keeps the units at the cell with the least risk-weighted "
          "distance to fuel.", "",
          "## The test", "",
          f"{n_fires} recorded fires inside the four sites that the risk map never saw, each run under "
          f"{len(CONDITIONS) * args.seeds} recorded weather windows ({', '.join(CONDITIONS)}), with the same planner "
          f"(race-constrained minimum cut, 4 crews and 1 helicopter) and three stations: {len(wide)} like-for-like cases, "
          f"{len(df)} runs.", "",
          "Two folds keep the test fair:", ""]
    for fold, info in folds.items():
        md.append(f"- `{fold}`: map trained on {info['trained_on'][0]} to {info['trained_on'][1]}"
                  + (f" ({info['inputs']})" if "inputs" in info else "")
                  + f", fires taken from {info['test_fires'][0]} to {info['test_fires'][1]}.")
    md += ["", "| Fold | Site | Detections in the test years | Fires used | Station: built | risk | even |", "|---|---|---|---|---|---|---|"]
    md += [f"| {u['fold']} | {u['site']} | {u['detections']} | {u['start_cells']} | {tuple(u['station_built'])} | "
           f"{tuple(u['station_risk'])} | {tuple(u['station_even'])} |" for u in used]
    md += ["", "## Result", "",
           "| Station | Mean area burned | Mean distance to the fire | Contained | Value lost |", "|---|---|---|---|---|"]
    md += [f"| {s} | {P['means'][s]['ha']:.1f} ha | {P['means'][s]['km']:.1f} km | {P['means'][s]['contained'] * 100:.0f} % | "
           f"{P['means'][s]['value_lost']:.1f} |" for s in STATIONS]
    md += ["", "Area saved by the risk-sited station, same fire and weather (positive = risk station better; 95 % interval):", "",
           f"- against the built station: {ci(P['vs_built'])}", f"- against the even station: {ci(P['vs_even'])}", "",
           verdict(P["vs_built"], "built") + " " + verdict(P["vs_even"], "even"),
           "The comparison with the even station is the one that says whether the *risk map* adds anything beyond "
           "putting the station in the middle of the fuel.", "",
           "By site:", "", "| Site | Fires | built | risk | even | risk vs built | risk vs even |", "|---|---|---|---|---|---|---|"]
    for site, r in results["by_site"].items():
        md.append(f"| {site} | {r['fires']} | {r['means']['built']['ha']:.1f} ha | {r['means']['risk']['ha']:.1f} ha | "
                  f"{r['means']['even']['ha']:.1f} ha | {r['vs_built']['mean']:+.1f} ({r['vs_built']['lo']:+.1f} to {r['vs_built']['hi']:+.1f}) | "
                  f"{r['vs_even']['mean']:+.1f} ({r['vs_even']['lo']:+.1f} to {r['vs_even']['hi']:+.1f}) |")
    md += ["", "By weather:", "", "| Condition | built | risk | even | risk vs built | risk vs even |", "|---|---|---|---|---|---|"]
    for cond, r in results["by_condition"].items():
        md.append(f"| {cond} | {r['means']['built']['ha']:.1f} ha | {r['means']['risk']['ha']:.1f} ha | {r['means']['even']['ha']:.1f} ha | "
                  f"{r['vs_built']['mean']:+.1f} ({r['vs_built']['lo']:+.1f} to {r['vs_built']['hi']:+.1f}) | "
                  f"{r['vs_even']['mean']:+.1f} ({r['vs_even']['lo']:+.1f} to {r['vs_even']['hi']:+.1f}) |")
    md += ["", "## Limits", "",
           "- The intervals treat every case as independent. They are not: fires recorded in one site cluster in a few "
           "places, and each fire is reused under several weather windows. The true uncertainty is wider than shown.",
           "- A detection is located to a few hundred metres and is moved to the nearest cell where a scenario fire may "
           "start (at most 500 m). The weather is a recorded dry or dangerous window, not the weather of the day of the "
           "detection.",
           "- The risk map has 1 km cells, so inside a 6.4 km site it holds about 40 distinct values.",
           "- One station per site, straight-line siting, simulated response. Nothing here is a claim about real response times.",
           "- Sites with no recorded fire in a fold contribute nothing to that fold.", ""]
    (ROOT / "docs" / "RISK_LINK.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({"means": P["means"], "vs_built": P["vs_built"], "vs_even": P["vs_even"]}, indent=1))
    for site, r in results["by_site"].items():
        print(site, r["fires"], {s: round(r["means"][s]["ha"], 1) for s in STATIONS}, "vs_built", round(r["vs_built"]["mean"], 1),
              "vs_even", round(r["vs_even"]["mean"], 1))


if __name__ == "__main__":
    main()
