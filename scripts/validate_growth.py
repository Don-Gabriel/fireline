"""Check the simulated spread against fires the satellite saw twice, fit the base rate, test it on other years.

    python scripts/validate_growth.py            # all fires, several minutes on 8 processes
    python scripts/validate_growth.py --quick    # every sixth fire, to see that it runs

Writes outputs/growth_validation.json and outputs/growth_pairs.csv. Works offline.
See fireline/growth.py for the method and its assumptions.
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fireline import growth                                                    # noqa: E402
from fireline.config import FuelBed, GridSpec, Spotting                        # noqa: E402
from fireline.realdata import SITES, UTM, real_landscape                       # noqa: E402
from fireline.sim import FireSim                                               # noqa: E402

MULTIPLIERS = (0.25, 0.5, 0.7, 1.0, 1.4, 2.0, 4.0)       # times the base spread rate the scorecards use
FIT_YEARS, TEST_YEARS = (2017, 2020), (2021, 2024)
QUANTILES = (0.5, 0.75, 0.9)
EDGES = np.concatenate([growth.RINGS_M, [growth.OVERFLOW_M]])
BASE = FuelBed().r_ref


def _one(job):
    i, pair, mult, active_min, spotting = job
    r = growth.simulate_pair(pair, BASE * mult, seed=i, active_min=active_min, spotting=spotting)
    return i, mult, active_min, spotting, r


def run(pairs, jobs, workers):
    out = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, mult, active_min, spotting, r in pool.map(_one, jobs, chunksize=8):
            out[(i, mult, active_min, spotting)] = r
    return out


def pooled(results, pairs, idx, mult, active_min=30.0, spotting=True) -> np.ndarray:
    """Simulated ring counts, each fire weighted by how many detections the satellite had for it."""
    total = np.zeros(len(EDGES) - 1)
    for i in idx:
        r = results.get((i, mult, active_min, spotting))
        if r is not None and r["rings"].sum() > 0:
            total += r["rings"] / r["rings"].sum() * len(pairs[i].dist)
    return total


def quantiles(counts, edges) -> dict:
    return {f"q{int(q * 100)}": round(growth.ring_quantile(counts, q, edges), 0) for q in QUANTILES}


def tidy(x):
    """Plain JSON: no NaN (a quiet year can leave nothing to take a quantile of), no NumPy types."""
    if isinstance(x, dict):
        return {str(k): tidy(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [tidy(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if not np.isfinite(x) else float(x)
    if isinstance(x, np.integer):
        return int(x)
    return x


def misfit(obs: dict, sim: dict) -> float:
    return float(np.mean([abs(np.log(sim[k] / obs[k])) for k in obs]))


def observed(pairs, idx, chance_per_pair) -> np.ndarray:
    """Later detections per ring for these fires, less the share expected from unrelated fires (one row per fire)."""
    seen = sum((np.histogram(pairs[i].dist, growth.RINGS_M)[0] for i in idx), np.zeros(len(growth.RINGS_M) - 1))
    return np.clip(seen - chance_per_pair[list(idx)].sum(axis=0), 0.0, None)


def pairs_by_year(d):
    """Fires seen twice, with the chance allowance worked out inside each year: busy years have more unrelated fires."""
    pairs, chance, table = [], [], {}
    for year, part in d.groupby(d["t"].dt.year):
        found, looked = growth.growth_pairs(part)
        rings = growth.observed_rings(found, looked, growth.background_per_km2(part))
        pairs += found
        chance += [rings["chance"] / max(len(found), 1)] * len(found)
        table[int(year)] = {k: [round(float(x), 1) for x in v] for k, v in rings.items()}
    return pairs, np.array(chance), table


def best_multiplier(results, pairs, idx, chance_per_pair):
    obs = quantiles(observed(pairs, idx, chance_per_pair), growth.RINGS_M)
    scores = {m: misfit(obs, quantiles(pooled(results, pairs, idx, m), EDGES)) for m in MULTIPLIERS}
    return min(scores, key=scores.get), scores


def terrain_check(n: int = 12) -> dict:
    """What interpolating the 1 km layers costs: the same fires on the cached 100 m terrain and on the stand-in."""
    from pyproj import Transformer
    from fireline.scenarios import _site
    from fireline.realdata import weather_window
    to_utm = Transformer.from_crs(4326, UTM, always_xy=True)
    grid, rows = GridSpec(), []
    for site, v in SITES.items():
        real, df, reference, dry, *_ = _site(site)
        cx, cy = to_utm.transform(v["lon"], v["lat"])
        coarse = growth.landscape_at(cx, cy, grid)
        rng = np.random.default_rng(7)
        for k in range(n):
            start = int(rng.choice(dry))
            weather = weather_window(df, start, 72, reference)                 # 12 hours
            for _ in range(1000):
                cell = (int(rng.integers(20, 44)), int(rng.integers(20, 44)))
                if real.burnable[cell] and coarse.burnable[cell] and real.density[cell] >= 0.5:
                    break
            ha = []
            for land in (real, coarse):
                sim = FireSim(land, weather, [cell], spotting=Spotting(), seed=k)
                for _ in range(72):
                    sim.step()
                ha.append(float(sim.burned.sum() * grid.cell_ha))
            rows.append({"site": site, "real_ha": ha[0], "coarse_ha": ha[1]})
    t = pd.DataFrame(rows)
    ratio = (t["coarse_ha"] / t["real_ha"]).to_numpy()
    return {"fires": int(len(t)), "real_ha_mean": round(float(t["real_ha"].mean()), 1),
            "coarse_ha_mean": round(float(t["coarse_ha"].mean()), 1),
            "ratio_median": round(float(np.median(ratio)), 2),
            "ratio_quartiles": [round(float(q), 2) for q in np.quantile(ratio, [0.25, 0.75])],
            "by_site": {s: round(float(np.median(g["coarse_ha"] / g["real_ha"])), 2) for s, g in t.groupby("site")}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--reuse", action="store_true", help="reuse the simulations saved by the last run")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    began = time.time()

    d = growth.load_detections()
    pairs, chance_per_pair, rings_by_year = pairs_by_year(d)
    rings = {k: np.sum([v[k] for v in rings_by_year.values()], axis=0) for k in ("seen", "chance", "excess")}
    if args.quick:
        pairs, chance_per_pair = pairs[::6], chance_per_pair[::6]
    years = np.array([p.t1.year for p in pairs])
    everyone = list(range(len(pairs)))

    cache = ROOT / "outputs" / ("growth_sims_quick.pkl" if args.quick else "growth_sims.pkl")
    side_jobs = ([(i, pairs[i], m, 180.0, True) for i in everyone for m in MULTIPLIERS]
                 + [(i, pairs[i], m, 30.0, False) for i in everyone for m in MULTIPLIERS])
    if args.reuse and cache.exists():                     # the simulations are the slow part; the sums are not
        results = pickle.loads(cache.read_bytes())
    else:
        jobs = [(i, pairs[i], m, 30.0, True) for i in everyone for m in MULTIPLIERS]
        results = run(pairs, jobs + side_jobs, args.workers)
        cache.write_bytes(pickle.dumps(results))
    usable = [i for i in everyone if results[(i, 1.0, 30.0, True)] is not None]
    fit = [i for i in usable if FIT_YEARS[0] <= years[i] <= FIT_YEARS[1]]
    test = [i for i in usable if TEST_YEARS[0] <= years[i] <= TEST_YEARS[1]]
    print(f"{len(pairs)} fires seen twice, {len(usable)} with weather; fit {len(fit)}, test {len(test)}; "
          f"{time.time() - began:.0f} s", flush=True)

    best, scores = best_multiplier(results, pairs, fit, chance_per_pair)
    rng = np.random.default_rng(11)
    boot = [best_multiplier(results, pairs, list(rng.choice(fit, len(fit))), chance_per_pair)[0] for _ in range(400)]

    def block(idx, mult):
        sim = pooled(results, pairs, idx, mult)
        obs = observed(pairs, idx, chance_per_pair)
        o, s = quantiles(obs, growth.RINGS_M), quantiles(sim, EDGES)
        return {"fires": len(idx), "observed_m": o, "simulated_m": s, "misfit": round(misfit(o, s), 3),
                "simulated_over_observed": {k: round(s[k] / o[k], 2) for k in o},
                "simulated_share_beyond_3km": round(float(sim[-1] / sim.sum()), 3),
                "observed_ring_share": [round(float(v), 3) for v in obs / obs.sum()],
                "simulated_ring_share": [round(float(v), 3) for v in sim / sim.sum()]}

    def year_row(y):
        idx = [i for i in usable if years[i] == y]
        b = block(idx, 1.0)
        return {"fires": len(idx), "later_detections": int(sum(len(pairs[i].dist) for i in idx)),
                "observed_m": b["observed_m"], "simulated_m": b["simulated_m"],
                "simulated_over_observed": b["simulated_over_observed"]}

    # How much the answer leans on the choices made: a longer "still hot" time, and no embers.
    def alt_best(active_min, spotting):
        obs = quantiles(observed(pairs, fit, chance_per_pair), growth.RINGS_M)
        sc = {m: misfit(obs, quantiles(pooled(results, pairs, fit, m, active_min, spotting), EDGES)) for m in MULTIPLIERS}
        return min(sc, key=sc.get)

    sizes = pd.DataFrame([{"seen": len(pairs[i].dist), "sim": results[(i, 1.0, 30.0, True)]["pixels"],
                           "sim_best": results[(i, best, 30.0, True)]["pixels"]} for i in usable])
    out = {
        "written": time.strftime("%d %b %Y, %H:%M"),
        "source": "data/real/fires_viirs.csv, the four weather tables, data/real/region_layers.npz",
        "base_spread_rate_m_per_min": BASE,
        "detections_used": int(len(d)), "overpasses": int(d["pass"].nunique()),
        "fires_seen_twice": int(len(pairs)), "with_weather": len(usable),
        "hours_between_passes": {k: round(float(v), 1) for k, v in
                                 zip(("q10", "median", "q90"), np.quantile([p.dt_h for p in pairs], [0.1, 0.5, 0.9]))},
        "rings_m": growth.RINGS_M.tolist(),
        "later_detections_per_ring": {k: [round(float(x), 1) for x in v] for k, v in rings.items()},
        "density_ratio_next_pass_to_chance": [round(float(a / b), 1) if b > 0 else None
                                               for a, b in zip(rings["seen"], rings["chance"])],
        "multipliers": list(MULTIPLIERS),
        "fit_years": FIT_YEARS, "test_years": TEST_YEARS,
        "misfit_by_multiplier_fit_years": {str(m): round(v, 3) for m, v in scores.items()},
        "best_multiplier": best,
        "best_multiplier_bootstrap": {str(m): int(boot.count(m)) for m in MULTIPLIERS if boot.count(m)},
        "fit": {"as_built": block(fit, 1.0), "fitted": block(fit, best)},
        "test": {"as_built": block(test, 1.0), "fitted": block(test, best)},
        "all": {"as_built": block(usable, 1.0), "fitted": block(usable, best)},
        "by_year_as_built": {str(y): year_row(y) for y in sorted(set(years[usable].tolist()))},
        "rings_by_year": rings_by_year,
        "sensitivity_best_multiplier": {"hot_for_180_min": alt_best(180.0, True), "no_embers": alt_best(30.0, False)},
        "pixels_per_fire_median": {"seen_on_later_pass": float(sizes["seen"].median()),
                                   "simulated_as_built": float(sizes["sim"].median()),
                                   "simulated_fitted": float(sizes["sim_best"].median())},
        "terrain_check": terrain_check(4 if args.quick else 12),
        "seconds": round(time.time() - began, 0),
    }
    out = tidy(out)
    (ROOT / "outputs").mkdir(exist_ok=True)
    name = "growth_validation_quick.json" if args.quick else "growth_validation.json"
    (ROOT / "outputs" / name).write_text(json.dumps(out, indent=1), encoding="utf-8")
    pd.DataFrame([{"t1_utc": pairs[i].t1, "hours": round(pairs[i].dt_h, 2), "detections_first": len(pairs[i].a),
                   "detections_later": len(pairs[i].dist), "farthest_later_m": round(float(pairs[i].dist.max()), 0),
                   "site": results[(i, 1.0, 30.0, True)]["site"],
                   "wind_ms": round(results[(i, 1.0, 30.0, True)]["wind_ms"], 2),
                   "sim_burned_ha": results[(i, 1.0, 30.0, True)]["burned_ha"],
                   "sim_pixels": results[(i, 1.0, 30.0, True)]["pixels"]} for i in usable]
                 ).to_csv(ROOT / "outputs" / ("growth_pairs_quick.csv" if args.quick else "growth_pairs.csv"), index=False)
    print(json.dumps({k: out[k] for k in ("best_multiplier", "best_multiplier_bootstrap", "misfit_by_multiplier_fit_years",
                                          "fit", "test", "sensitivity_best_multiplier", "pixels_per_fire_median",
                                          "terrain_check", "seconds")}, indent=1))


if __name__ == "__main__":
    main()
