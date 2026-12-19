"""Test the frozen system on a dataset we did not make. See docs/TEST_PROTOCOL.md.

    python scripts/evaluate_on_organisers.py --data data/organisers --propose     # write a first mapping, then stop
    python scripts/evaluate_on_organisers.py --data data/organisers               # run the test, write the report

Nothing is fitted here. The script reads the files, cleans them by rules committed beforehand, runs the
frozen risk model, simulator and planner, and writes what came out. Run twice, it writes the same report.

    <data>/mapping.yaml          which file and column is which input (names and units only)
    <out>/results.json           every number in the report
    <out>/run_info.json          times and durations (the only part that differs between runs)
    <report>                     docs/ORGANISERS_TEST.md for data/organisers, else <out>/REPORT.md
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import freeze_models                                                                           # noqa: E402
from fireline import ingest, portable                                                          # noqa: E402
from fireline.config import Spotting                                                           # noqa: E402
from fireline.env import FirelineEnv, Scenario                                                 # noqa: E402
from fireline.mincut import MinCutContainment                                                  # noqa: E402
from fireline.policies import BASELINES, NoIntervention                                        # noqa: E402
from fireline.scenarios import turn_wind                                                       # noqa: E402

NONE, MC = "no intervention", "min-cut containment"
RIVALS = [cls.name for cls in BASELINES]          # nearest flame, head attack, protect values, greedy line
SHOWN = {NONE: "Nobody acts", "nearest flame": "Nearest flame", "head attack": "Head attack",
         "protect values": "Protect values", "greedy line": "Greedy line", MC: "Minimum cut (ours)"}
MEASURES = ("final_ha", "contained", "containment_min", "actions", "travel_km", "value_lost")
SURPRISE_STEP = 12            # two hours in
DISPATCH_DELAY = 6            # steps between the fire starting and units being allowed to act
LATE_DISPATCH = 12            # the same, when the fire is reported an hour late
TOLERANCE = {"elevation": 0.01, "density": 0.001, "moisture": 0.0002}     # rounding in the stand-in's files


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return ""


def run(sc: Scenario) -> dict:
    """Every response on one scenario: same fire, same weather, same units, same random numbers."""
    out = {}
    for pol in (NoIntervention(), *[cls() for cls in BASELINES], MinCutContainment()):
        m = FirelineEnv(sc).run(pol)
        out[pol.name] = {k: (None if isinstance(m[k], float) and np.isnan(m[k]) else float(m[k])) for k in MEASURES}
    return out


def interval(d: np.ndarray, rng) -> dict:
    b = rng.choice(d, size=(4000, len(d)), replace=True).mean(axis=1)
    return {"mean": float(d.mean()), "lo": float(np.quantile(b, 0.025)), "hi": float(np.quantile(b, 0.975)),
            "better": int((d > 0).sum()), "worse": int((d < 0).sum()), "n": int(len(d))}


def auc(y: np.ndarray, score: np.ndarray) -> float | None:
    """Chance that a cell with a fire is ranked above one without (ties count half)."""
    y = y.astype(bool)
    if y.all() or not y.any():
        return None
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score))
    sorted_scores = score[order]
    i = 0
    while i < len(score):                                    # average ranks over ties
        j = i
        while j + 1 < len(score) and sorted_scores[j + 1] == sorted_scores[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    n1, n0 = int(y.sum()), int((~y).sum())
    return float((ranks[y].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def top_share(y: np.ndarray, score: np.ndarray, share: float) -> float:
    k = max(1, int(round(share * len(score))))
    top = np.argsort(-score, kind="mergesort")[:k]
    return float(y[top].sum() / max(y.sum(), 1))


def risk_test(L: ingest.Loaded, mapping: dict) -> dict:
    """The frozen portable risk model against where the dataset's own fire history lies. No fitting."""
    fires = L.tables.get("fires")
    spec = mapping.get("fires", {})
    if fires is None or "row" not in spec or "col" not in spec:
        return {"available": False, "why": "the dataset has no fire history with a grid position we could map"}
    g = L.land.grid
    r = np.asarray(fires[spec["row"]], dtype=float)
    c = np.asarray(fires[spec["col"]], dtype=float)
    ok = np.isfinite(r) & np.isfinite(c) & (r >= 0) & (r < g.rows) & (c >= 0) & (c < g.cols)
    count = np.zeros(g.shape)
    np.add.at(count, (r[ok].astype(int), c[ok].astype(int)), 1)
    y = (count > 0).ravel()
    gy, gx = np.gradient(L.land.elevation, g.cell_m)
    inputs = {"slope_deg": np.degrees(np.arctan(np.hypot(gx, gy))).ravel(), "vegetation_density": L.land.density.ravel(),
              "fuel_moisture": L.land.moisture.ravel(), "wind_ms": np.full(y.size, float(L.weather.wind_speed.mean()))}
    means = L.tables.get("weather_means", {})
    for key, name in (("temperature", "temperature_c"), ("humidity", "humidity_pct"), ("rain", "rain_mm")):
        if key in means:
            inputs[name] = np.full(y.size, means[key])
    out = {"available": True, "cells": int(y.size), "cells_with_a_fire": int(y.sum()), "fire_records": int(ok.sum()),
           "inputs_found": sorted(inputs), "chosen": portable.choose(inputs),
           "share_outside_training_range": portable.outside_training_range(inputs), "models": {}}
    for v in portable.applicable(inputs):
        p = portable.predict(v, inputs)
        out["models"][v] = {"roc_auc": auc(y, p), "fires_in_top_5pct": top_share(y, p, 0.05),
                            "fires_in_top_10pct": top_share(y, p, 0.10)}
    dry = -inputs["fuel_moisture"]
    out["models"]["rule: driest fuel first"] = {"roc_auc": auc(y, dry), "fires_in_top_5pct": top_share(y, dry, 0.05),
                                                "fires_in_top_10pct": top_share(y, dry, 0.10)}
    out["note"] = ("Weather is one series for the whole grid, so it shifts every cell alike and cannot change the "
                   "ranking of cells; the ranking comes from slope, vegetation and fuel moisture.")
    return out


def recovery(folder: Path, L: ingest.Loaded) -> dict | None:
    """Rehearsal only: how close the repaired values are to the truth the stand-in was made from."""
    if not (folder / "_planted.json").exists():
        return None
    truth = np.load(folder / "_truth_layers.npz")
    out = {"planted": json.loads((folder / "_planted.json").read_text(encoding="utf-8")), "layers": {}}
    for k in ("elevation", "density", "moisture"):
        d = getattr(L.land, k) - truth[k]
        out["layers"][k] = {"rmse": float(np.sqrt((d ** 2).mean())), "largest_error": float(np.abs(d).max()),
                            "cells_changed": int((np.abs(d) > TOLERANCE[k]).sum())}
    import pandas as pd
    tw = pd.read_csv(folder / "_truth_weather.csv", parse_dates=["time"])
    steps_per_row = int(round((tw["time"].iloc[1] - tw["time"].iloc[0]).total_seconds() / 60 / L.land.grid.dt_min))
    n = min(len(tw), len(L.weather.wind_speed) // steps_per_row)
    got = L.weather.wind_speed[::steps_per_row][:n]
    out["wind_speed_rmse_ms"] = float(np.sqrt(((got - tw["wind_speed"].to_numpy()[:n]) ** 2).mean()))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default=str(ROOT / "data" / "organisers"))
    ap.add_argument("--mapping", default=None, help="default: <data>/mapping.yaml")
    ap.add_argument("--out", default=None, help="default: outputs/<name of the data folder>")
    ap.add_argument("--report", default=None)
    ap.add_argument("--propose", action="store_true", help="write a first mapping for a person to check, then stop")
    ap.add_argument("--steps", type=int, default=96, help="10-minute steps to simulate (96 = 16 hours)")
    args = ap.parse_args()
    data = Path(args.data).resolve()
    mapping_path = Path(args.mapping) if args.mapping else data / "mapping.yaml"
    out = Path(args.out) if args.out else ROOT / "outputs" / data.name
    real = data == (ROOT / "data" / "organisers").resolve()
    report = Path(args.report) if args.report else (ROOT / "docs" / "ORGANISERS_TEST.md" if real else out / "REPORT.md")
    out.mkdir(parents=True, exist_ok=True)

    if args.propose:
        if mapping_path.exists():
            print(f"{mapping_path} exists; not overwritten")
            return 1
        header = ("# Which file and column is which input. Names, units and orientation only: no model value.\n"
                  "# First written by `evaluate_on_organisers.py --propose` from file and column names.\n"
                  "# A person must read every line against the dataset's own description before the test is run.\n")
        mapping_path.write_text(header + yaml.safe_dump(ingest.propose_mapping(data), sort_keys=False), encoding="utf-8")
        print(f"wrote {mapping_path}; read it, correct it, then run without --propose")
        return 0
    if not mapping_path.exists():
        print(f"no mapping at {mapping_path}; run with --propose first")
        return 1

    t0 = time.perf_counter()
    rng = np.random.default_rng(0)
    frozen = json.loads(freeze_models.FROZEN.read_text(encoding="utf-8"))
    drift = freeze_models.differences(frozen, freeze_models.snapshot())
    mapping = yaml.safe_load(mapping_path.read_text(encoding="utf-8"))
    inv = ingest.inventory(data)
    t1 = time.perf_counter()
    L = ingest.load(data, mapping, steps=args.steps)
    t2 = time.perf_counter()

    # ---- scenarios: as given, and each again with a surprise two hours in ----------------------
    base = {name: Scenario(name=name, land=L.land, weather=L.weather, ignitions=first, units=L.units, steps=args.steps,
                           dispatch_delay=DISPATCH_DELAY, events=later, spotting=Spotting(), seed=0)
            for name, (first, later) in L.scenarios.items()}
    ground = [i for i, (u, _) in enumerate(L.units) if not u.air]
    sets = {"as given": base,
            "wind turns 90 degrees after two hours":
                {n: replace(s, name=n + "+turn", weather=turn_wind(s.weather, SURPRISE_STEP, 90.0)) for n, s in base.items()}}
    if len(ground) > 1:
        sets["a ground unit is withdrawn after two hours"] = {
            n: replace(s, name=n + "+lost", events=list(s.events) + [(SURPRISE_STEP, "lose_unit", ground[-1])])
            for n, s in base.items()}
    sets["the fire is reported an hour late"] = {n: replace(s, name=n + "+late", dispatch_delay=LATE_DISPATCH)
                                                 for n, s in base.items()}
    notes = L.notes + [f"How long a fire burns before units are sent is not in the dataset. We take {DISPATCH_DELAY * 10} minutes, "
                       f"and show {LATE_DISPATCH * 10} minutes as a separate set.",
                       "Embers that start new fires ahead of the front are switched on, with our own frozen settings."]
    results, plan_times = {}, []
    for label, scs in sets.items():
        runs = {}
        for name, sc in scs.items():
            ta = time.perf_counter()
            runs[name] = run(sc)
            plan_times.append(time.perf_counter() - ta)
        names = list(runs)
        summary = {"scenarios": len(names)}
        for pol in (NONE, *RIVALS, MC):
            summary[pol] = {k: (float(np.mean([runs[n][pol][k] for n in names if runs[n][pol][k] is not None]))
                                if any(runs[n][pol][k] is not None for n in names) else None) for k in MEASURES}
        summary["baseline_minus_mincut"] = {
            rival: {k: interval(np.array([runs[n][rival][k] - runs[n][MC][k] for n in names]), rng)
                    for k in ("final_ha", "actions", "travel_km")} for rival in RIVALS}
        summary["strongest_baseline_on_area"] = min(RIVALS, key=lambda r: summary[r]["final_ha"])
        saved = {p: sum(runs[n][NONE]["final_ha"] - runs[n][p]["final_ha"] for n in names) for p in (*RIVALS, MC)}
        acts = {p: sum(runs[n][p]["actions"] for n in names) for p in (*RIVALS, MC)}
        summary["ha_saved_per_action"] = {p: float(saved[p] / max(acts[p], 1)) for p in (*RIVALS, MC)}
        results[label] = {"summary": summary, "runs": runs}
    t3 = time.perf_counter()
    risk = risk_test(L, mapping)
    rec = recovery(data, L)

    res = {"dataset": data.name, "is_the_organisers_dataset": real, "frozen_at": frozen["frozen_at"],
           "matches_the_freeze": not drift, "differences_from_the_freeze": drift, "code_commit": git("rev-parse", "HEAD"),
           "files": inv, "mapping": mapping, "data_quality": [r.to_dict() for r in L.reports], "notes": notes,
           "units": [{"kind": u.kind, "cells_per_step": u.speed, "capacity": u.capacity, "cooldown_steps": u.cooldown_steps,
                      "air": u.air, "start": list(pos)} for u, pos in L.units],
           "simulation": results, "risk_model": risk, "recovery_of_planted_faults": rec}
    (out / "results.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    info = {"written": time.strftime("%Y-%m-%d %H:%M:%S %z"), "seconds_total": time.perf_counter() - t0,
            "seconds_reading_and_cleaning": t2 - t1, "seconds_simulating": t3 - t2,
            "seconds_per_scenario_six_responses": float(np.mean(plan_times)), "runs": 6 * len(plan_times)}
    (out / "run_info.json").write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8")

    # ---- the report ----------------------------------------------------------------------------
    def num(v, d=1):
        return "n/a" if v is None else f"{v:,.{d}f}"

    title = "Test on the organisers' dataset" if real else f"Rehearsal of the test run on `{data.name}`"
    md = [f"# {title}", ""]
    if not real:
        md += ["**This is not the organisers' data.** It is a stand-in we made ourselves, with faults planted in it, to",
               "prove that the path from raw files to a finished report works before the real data arrives.", ""]
    protocol = os.path.relpath(ROOT / "docs" / "TEST_PROTOCOL.md", report.resolve().parent).replace(os.sep, "/")
    md += ["Written by `scripts/evaluate_on_organisers.py`. Nothing here is typed by hand, and nothing was fitted to this",
           f"dataset. The rules are in [TEST_PROTOCOL.md]({protocol}).", "",
           "## Was anything changed since the freeze", "",
           f"Models and settings frozen at {frozen['frozen_at']}. Code at commit `{res['code_commit'][:7]}`.", "",
           ("**Matches the freeze.** Every model file and every frozen value is as it was recorded." if not drift else
            "**Differs from the freeze:**\n\n" + "\n".join(f"- {d}" for d in drift)), "",
           "## The files", "", "| File | Kind | Shape or columns | Read as | SHA-256 (first 12) |", "|---|---|---|---|---|"]
    used = {spec.get("file"): role for role, spec in {**mapping.get("layers", {}), **{k: mapping[k] for k in
            ("weather", "units", "ignitions", "fires") if k in mapping}}.items()}
    for f in inv:
        shape = f.get("shape") if f["kind"] in ("grid", "grids") else (f"{f.get('rows')} rows: " + ", ".join(f.get("columns", []))
                                                                        if f["kind"] == "table" else f.get("note", ""))
        md.append(f"| `{f['file']}` | {f['kind']} | {shape} | {used.get(f['file'], 'not used')} | `{f['sha256'][:12]}` |")
    md += ["", "## What was wrong in the data, and what was done", ""]
    total = sum(r.problems for r in L.reports)
    md.append(f"{total:,} problems found across {len(L.reports)} checks. Every one is listed.")
    md.append("")
    md += [r.to_markdown() for r in L.reports]
    md += ["What the dataset does not say, and what we assumed:", ""] + [f"- {n}" for n in notes] + [""]
    if rec:
        md += ["### Rehearsal only: how well the planted faults were repaired", "",
               "Planted: " + "; ".join(f"{k} ({', '.join(f'{a.replace(chr(95), chr(32))} {b}' for a, b in v.items())})"
                                       for k, v in rec["planted"].items()) + ".", "",
               "| Layer | Cells that differ from the truth | Root mean square error | Largest error |", "|---|---|---|---|"]
        md += [f"| {k} | {v['cells_changed']} | {v['rmse']:.4g} | {v['largest_error']:.4g} |" for k, v in rec["layers"].items()]
        md += ["", f"Wind speed after cleaning, against the truth, at the hours given: error {rec['wind_speed_rmse_ms']:.3f} m/s "
                   "(root mean square).", ""]
    md += ["## Units", "", "| Kind | Cells per 10-minute step | Actions before a rest | Rest, steps | Flies | Starts at |",
           "|---|---|---|---|---|---|"]
    md += [f"| {u['kind']} | {u['cells_per_step']:.2f} | {u['capacity']} | {u['cooldown_steps']} | {'yes' if u['air'] else 'no'} | "
           f"{tuple(u['start'])} |" for u in res["units"]]
    md += ["", "## Baseline against optimised, under identical starting conditions", "",
           "Each scenario is run six times: nobody acts; four baselines (every unit to the nearest flame; every unit to the",
           "head of the fire; ring the most valuable place; build line ahead of the fire one cell at a time); and our",
           "minimum-cut planner. The baselines are defined in `fireline/policies.py` and were fixed before the data arrived.",
           f"Same fire, same weather, same units, same random numbers. {args.steps} steps of 10 minutes.", ""]
    for label, block in results.items():
        s = block["summary"]
        md += [f"### {label.capitalize()} ({s['scenarios']} scenarios)", "",
               "| Response | Burned, ha | Contained | Minutes to containment | Actions | Travel, km | Value lost | Hectares saved per action |",
               "|---|---|---|---|---|---|---|---|"]
        for pol in (NONE, *RIVALS, MC):
            v = s[pol]
            per = "" if pol == NONE else f"{s['ha_saved_per_action'][pol]:.2f}"
            md.append(f"| {SHOWN[pol]} | {num(v['final_ha'])} | {100 * v['contained']:.0f} % | {num(v['containment_min'], 0)} | "
                      f"{num(v['actions'])} | {num(v['travel_km'])} | {num(v['value_lost'])} | {per} |")
        md += ["", "Minimum cut against each baseline, per scenario (a positive saving means minimum cut burned less):", "",
               "| Against | Area saved, ha | 95 % interval | Better / worse / scenarios | Fewer actions | Less travel, km |",
               "|---|---|---|---|---|---|"]
        for rival in RIVALS:
            b = s["baseline_minus_mincut"][rival]
            d = b["final_ha"]
            md.append(f"| {SHOWN[rival]} | {d['mean']:+.1f} | {d['lo']:+.1f} to {d['hi']:+.1f} | {d['better']} / {d['worse']} / {d['n']} | "
                      f"{b['actions']['mean']:+.1f} | {b['travel_km']['mean']:+.1f} |")
        md += ["", f"The baseline that burned least here: {SHOWN[s['strongest_baseline_on_area']].lower()}.", ""]
    md += ["### Every run", "", "| Set | Scenario | Response | Burned, ha | Contained | Minutes | Actions | Travel, km |",
           "|---|---|---|---|---|---|---|---|"]
    for label, block in results.items():
        for name, runs in block["runs"].items():
            for pol in (NONE, *RIVALS, MC):
                v = runs[pol]
                md.append(f"| {label} | {name} | {pol} | {num(v['final_ha'])} | {'yes' if v['contained'] else 'no'} | "
                          f"{num(v['containment_min'], 0)} | {num(v['actions'], 0)} | {num(v['travel_km'])} |")
    md += ["", "## The frozen risk model against the dataset's own fire history", ""]
    if not risk["available"]:
        md += [f"Not available: {risk['why']}.", ""]
    else:
        md += [f"{risk['fire_records']} fire records fall on {risk['cells_with_a_fire']} of {risk['cells']:,} cells. Inputs found "
               f"in the dataset: {', '.join(risk['inputs_found'])}. By the rule fixed in advance the model to use is "
               f"`{risk['chosen']}`; every model the dataset can feed is shown.", "",
               "| Model | ROC AUC | Fires in the riskiest 5 % of cells | In the riskiest 10 % |", "|---|---|---|---|"]
        md += [f"| `{k}` | {num(v['roc_auc'], 3)} | {100 * v['fires_in_top_5pct']:.0f} % | {100 * v['fires_in_top_10pct']:.0f} % |"
               for k, v in risk["models"].items()]
        md += ["| chance | 0.500 | 5 % | 10 % |", "", risk["note"], "",
               "Share of each input outside the range the model was trained on: "
               + "; ".join(f"{k} {100 * v:.0f} %" for k, v in risk["share_outside_training_range"].items()) + ".", ""]
        if rec:
            md += ["In this stand-in the fire history was placed at random, so no model can beat chance here. The row only",
                   "shows that the path runs.", ""]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"{len(inv)} files, {total} problems found, {sum(len(b['runs']) for b in results.values())} scenarios x 6 responses, "
          f"{info['seconds_total']:.1f} s -> {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
