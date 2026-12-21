"""Gather the measured results into one file for the interface.

    python scripts/build_evidence.py

Reads local run tables and the data quality report. Risk, growth and the hosted briefing
evaluation can use archived inputs on a clean checkout. Never publish a partial result.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
CORE = ["no intervention", "nearest flame", "min-cut containment"]
CONDITION_TEXT = {"steady": "Steady wind", "windshift": "Wind turns 90° a quarter of the way in",
                  "second_ignition": "Second fire a quarter of the way in", "severe": "Strong wind, late call-out",
                  "dry_day": "A dry afternoon", "worst_days": "One of the worst days on record",
                  "two_fires": "A dry afternoon, second fire after four hours",
                  "wind_turn": "A worst day, wind turns 90° after two hours",
                  "crew_lost": "A worst day, a crew is withdrawn after two hours"}


def paired(d: np.ndarray, rng) -> dict:
    b = rng.choice(d, size=(4000, len(d)), replace=True).mean(axis=1)
    return {"mean": float(d.mean()), "lo": float(np.quantile(b, 0.025)), "hi": float(np.quantile(b, 0.975)),
            "better": int((d > 0).sum()), "worse": int((d < 0).sum()), "n": int(len(d))}


def scorecard(path: Path, rng, title: str, note: str) -> dict | None:
    if not path.exists():
        return None
    df = pd.read_csv(path)
    df = df[df["strategy"].isin(CORE)].copy()
    real = df["condition"].str.contains("/").any()
    df["kind"] = df["condition"].str.split("/").str[-1]
    df["place"] = df["condition"].str.split("/").str[0] if real else "generated"
    rows = []
    for kind, part in df.groupby("kind", sort=False):
        w = part.pivot_table(index=["place", "seed"], columns="strategy", values="final_ha")
        by = part.groupby("strategy")
        row = {"condition": kind, "condition_text": CONDITION_TEXT.get(kind, kind), "n": int(len(w)),
               "ha": {s: float(w[s].mean()) for s in CORE},
               "actions": {s: float(by["actions"].mean()[s]) for s in CORE[1:]},
               "travel_km": {s: float(by["travel_km"].mean()[s]) for s in CORE[1:]},
               "contained_pct": {s: float(100 * by["contained"].mean()[s]) for s in CORE},
               "containment_min": {s: float(by["containment_min"].mean()[s]) for s in CORE[1:]},
               "value_lost": {s: float(by["value_lost"].mean()[s]) for s in CORE},
               "mincut_vs_nearest": paired((w["nearest flame"] - w["min-cut containment"]).to_numpy(), rng)}
        saved = {s: (w["no intervention"] - w[s]).sum() for s in CORE[1:]}
        row["ha_saved_per_action"] = {s: float(saved[s] / max(by["actions"].sum()[s], 1)) for s in CORE[1:]}
        rows.append(row)
    return {"title": title, "note": note, "source": f"outputs/{path.name}", "runs": int(len(df)), "rows": rows}


RIVALS = ["nearest flame", "head attack", "protect values", "greedy line"]


MEASURES = ["final_ha", "actions", "containment_min", "travel_km", "value_lost"]


def pooled(df: pd.DataFrame, rng, names: list, ours: str = "min-cut containment") -> dict:
    """Every fire of a run together: each response's means, and our planner against each of the others on the
    same fires, for area and for work. Needs the columns 'place' and 'kind'."""
    by = df.groupby("strategy")
    wide = {m: df.pivot_table(index=["place", "kind", "seed"], columns="strategy", values=m) for m in MEASURES}
    out = {"n": int(len(wide["final_ha"])), "strategies": {}, "ours_vs": {}, "by_place": {}}
    for s in names:
        g = by.get_group(s)
        out["strategies"][s] = {"ha": float(g["final_ha"].mean()), "contained_pct": float(100 * g["contained"].mean()),
                                "containment_min": float(g["containment_min"].mean()), "actions": float(g["actions"].mean()),
                                "travel_km": float(g["travel_km"].mean()), "value_lost": float(g["value_lost"].mean())}
    rivals = [s for s in names if s not in (ours, "no intervention")]
    for r in rivals:                                         # positive: the other response burns, does or takes more than ours
        out["ours_vs"][r] = {m: paired((wide[m][r] - wide[m][ours]).dropna().to_numpy(), rng) for m in MEASURES}
    for place, part in df.groupby("place", sort=False):
        w = part.pivot_table(index=["kind", "seed"], columns="strategy", values="final_ha")
        out["by_place"][place] = {"n": int(len(w)), "ha": {s: float(w[s].mean()) for s in names},
                                  "ours_vs": {r: paired((w[r] - w[ours]).to_numpy(), rng) for r in rivals}}
    return out


def everyone_pooled(path: Path) -> dict | None:
    """pooled() for a run file, when it holds all six responses."""
    if not path.exists():
        return None
    df = pd.read_csv(path)
    names = ["no intervention", *RIVALS, "min-cut containment"]
    if not set(names) <= set(df["strategy"]):
        return None
    df["kind"] = df["condition"].str.split("/").str[-1]
    df["place"] = df["condition"].str.split("/").str[0]
    return pooled(df, np.random.default_rng(2), names)


def baselines(path: Path) -> dict | None:
    """Our planner against four baselines on the same fires. Its own random numbers, so that adding this
    table leaves every interval elsewhere in the file as it was."""
    if not path.exists():
        return None
    rng = np.random.default_rng(1)
    df = pd.read_csv(path)
    ours, everyone = "min-cut containment", ["no intervention", *RIVALS, "min-cut containment"]
    if not set(everyone) <= set(df["strategy"]):
        return None
    df["kind"] = df["condition"].str.split("/").str[-1]
    df["place"] = df["condition"].str.split("/").str[0]
    rows = []
    for kind, part in df.groupby("kind", sort=False):
        by = part.groupby("strategy")
        w = part.pivot_table(index=["place", "seed"], columns="strategy", values="final_ha")
        row = {"condition": kind, "condition_text": CONDITION_TEXT.get(kind, kind), "n": int(len(w)), "strategies": {}}
        for s in everyone:
            g = by.get_group(s)
            row["strategies"][s] = {"ha": float(g["final_ha"].mean()), "contained_pct": float(100 * g["contained"].mean()),
                                    "containment_min": float(g["containment_min"].mean()), "actions": float(g["actions"].mean()),
                                    "travel_km": float(g["travel_km"].mean()), "value_lost": float(g["value_lost"].mean())}
        row["mincut_vs"] = {r: paired((w[r] - w[ours]).to_numpy(), rng) for r in RIVALS}
        row["strongest_baseline_on_area"] = min(RIVALS, key=lambda r: row["strategies"][r]["ha"])
        rows.append(row)
    return {"title": "Real terrain, four baselines", "source": f"outputs/{path.name}", "runs": int(len(df)), "rows": rows,
            "pooled": pooled(df[df["strategy"].isin(everyone)], rng, everyone),
            "note": "The same 80 fires per condition as the main table. Nearest flame: every unit to the closest flame it can put "
                    "out. Head attack: every unit to the fastest-moving edge it can put out. Protect values: ring a valuable "
                    "place when the fire is within two hours of it, otherwise nearest flame. Greedy line: each unit builds "
                    "line on the cell the fire will reach soonest among those it can get to first, with no joint plan."}


def surprises(path: Path, rng) -> dict | None:
    """What an unplanned change costs each response: the same fires and weather with and without the surprise."""
    if not path.exists():
        return None
    df = pd.read_csv(path)
    df = df[df["strategy"].isin(CORE)].copy()
    df["kind"] = df["condition"].str.split("/").str[-1]
    df["place"] = df["condition"].str.split("/").str[0]
    w = df.pivot_table(index=["place", "seed"], columns=["kind", "strategy"], values="final_ha")
    c = df.pivot_table(index=["place", "seed"], columns=["kind", "strategy"], values="contained")
    if "worst_days" not in w.columns.get_level_values(0):
        return None
    rows = []
    for kind in ("wind_turn", "crew_lost"):
        if kind not in w.columns.get_level_values(0):
            continue
        row = {"condition": kind, "condition_text": CONDITION_TEXT[kind], "n": int(len(w))}
        for s in CORE[1:]:
            row[s] = {"ha_without": float(w[("worst_days", s)].mean()), "ha_with": float(w[(kind, s)].mean()),
                      "contained_pct_with": float(100 * c[(kind, s)].mean()),
                      "extra_ha": paired((w[(kind, s)] - w[("worst_days", s)]).to_numpy(), rng)}
        row["mincut_vs_nearest"] = paired((w[(kind, "nearest flame")] - w[(kind, "min-cut containment")]).to_numpy(), rng)
        rows.append(row)
    return {"source": f"outputs/{path.name}", "rows": rows}


def fleet(rng) -> list:
    out = []
    files = {2: OUT / "scorecard_crews2.csv", 4: OUT / "scorecard_v5_60.csv", 6: OUT / "scorecard_crews6.csv",
             8: OUT / "scorecard_crews8.csv"}
    for crews, path in files.items():
        if not path.exists():
            continue
        df = pd.read_csv(path)
        df = df[(df["condition"] == "severe") & df["strategy"].isin(CORE) & (df["seed"] < 30)]
        w = df.pivot_table(index="seed", columns="strategy", values="final_ha")
        c = df.groupby("strategy")["contained"].mean()
        out.append({"crews": crews, "n": int(len(w)), "nearest_ha": float(w["nearest flame"].mean()),
                    "mincut_ha": float(w["min-cut containment"].mean()),
                    "nearest_contained_pct": float(100 * c["nearest flame"]), "mincut_contained_pct": float(100 * c["min-cut containment"]),
                    "mincut_vs_nearest": paired((w["nearest flame"] - w["min-cut containment"]).to_numpy(), rng)})
    return out


def quality() -> dict | None:
    path = ROOT / "docs" / "DATA_QUALITY.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    real, planted = text.split("## Fault-injection test", 1) if "## Fault-injection test" in text else (text, "")
    sets = [{"name": n.strip(), "rows_in": int(a.replace(",", "")), "rows_out": int(b.replace(",", "")), "problems": int(c.replace(",", ""))}
            for n, a, b, c in re.findall(r"### (.+?)\n\nRows in: ([\d,]+)\. Rows out: ([\d,]+)\. Problems found: ([\d,]+)\.", real)]
    found = [{"check": a.strip(), "column": b.strip(), "failed": int(c.replace(",", "")), "action": d.strip()}
             for a, b, c, d in re.findall(r"\| ([^|\n]+) \| ([^|\n]+) \| ([\d,]+) \| ([^|\n]+) \|", planted)]
    return {"datasets": sets, "planted_findings": found}


def report(ev: dict, key: str, filename: str) -> dict | None:
    """Prefer a real refresh. Only the three non-default reports have archived inputs."""
    path = OUT / filename
    if not path.is_file() and key in {"growth", "risk", "copilot"}:
        path = ROOT / "data/results/inputs" / filename
    if not path.is_file():
        ev["missing"].append(str(path.relative_to(ROOT)))
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "copilot": {"rows", "situations"}, "link": {"used", "pooled"},
        "growth": {"all", "test", "with_weather"}, "risk": {"pooled", "by_year", "spatial_block"},
    }
    if not isinstance(data, dict) or not required[key] <= data.keys():
        raise ValueError(f"Incomplete {key} report in {path}")
    ev["sources"][key] = path.relative_to(ROOT).as_posix()
    return data


def main() -> int:
    rng = np.random.default_rng(0)
    ev: dict = {"written": time.strftime("%d %b %Y, %H:%M"), "missing": [], "sources": {}}
    cards = [scorecard(OUT / "scorecard_real_v4.csv", rng, "Real Nilgiris terrain and recorded weather",
                       "Four sites, 20 fires per site and condition. Fires start anywhere with fuel."),
             scorecard(OUT / "scorecard_real_riskign_v2.csv", rng, "Real terrain, fires started by predicted risk",
                       "The same four sites and weather; ignition points drawn in proportion to predicted risk."),
             scorecard(OUT / "scorecard_v5_60.csv", rng, "Generated terrain",
                       "60 fires per condition on stand-in terrain, used before the real data was fetched.")]
    ev["scorecards"] = [c for c in cards if c]
    if len(ev["scorecards"]) < len(cards):
        ev["missing"].append("one or more scorecard runs (python scripts/scorecard.py ...)")
    sur = surprises(OUT / "scorecard_real_v4.csv", rng)
    if sur:
        ev["surprises"] = sur
    else:
        ev["missing"].append("worst-day surprise comparisons")
    # The growth check against satellite records, and the scorecard repeated at the fast end of what it supports.
    # Kept out of "scorecards": it is a sensitivity run, not a fifth set of results.
    fast = scorecard(OUT / "scorecard_real_spread2.csv", rng, "Real terrain, every spread rate doubled",
                     "The same fires as the first table, with fire travelling twice as fast.")
    slow = scorecard(OUT / "scorecard_real_spread05.csv", rng, "Real terrain, every spread rate halved",
                     "The same fires as the first table, with fire travelling half as fast.")
    g = report(ev, "growth", "growth_validation.json")
    if g:
        ev["growth"] = {k: v for k, v in g.items() if k != "rings_by_year"}
        if fast:
            ev["growth"]["doubled"] = fast
        if slow:
            ev["growth"]["halved"] = slow
        for key, name in (("doubled_all", "scorecard_real_spread2.csv"), ("halved_all", "scorecard_real_spread05.csv")):
            everyone = everyone_pooled(OUT / name)           # all six responses, where the run has them
            if everyone:
                ev["growth"][key] = everyone
            else:
                ev["missing"].append(f"outputs/{name} with six strategies")
    ev["fleet"] = fleet(rng)
    if len(ev["fleet"]) != 4:
        ev["missing"].append("one or more crew-count runs")
    timing = OUT / "scorecard_timing.csv"
    if timing.exists():
        t = pd.read_csv(timing)
        mc = t[t["strategy"] == "min-cut containment"]
        ev["timing"] = {"plan_ms_mean": float(mc["plan_ms"].mean()), "plan_ms_max": float(mc["plan_ms_max"].max()),
                        "run_s": {s: float(t[t["strategy"] == s]["run_s"].mean()) for s in CORE}, "runs": int(len(t))}
    else:
        ev["missing"].append("outputs/scorecard_timing.csv")
    for name, key in (("risk_metrics.json", "risk"), ("risk_link.json", "link")):
        data = report(ev, key, name)
        if data:
            ev[key] = data
    if "risk" in ev:                                        # keep what the interface shows; drop the bulky parts
        r = ev["risk"]
        ev["risk"] = {k: r[k] for k in ("pooled", "by_year", "calibration", "siting", "sensors", "fire_detections_used",
                                        "fire_cell_days", "per_year", "importance_gain_share", "shap_mean_abs_share",
                                        "spatial_block", "fault_injection", "grid")
                      if k in r}
        for row in ev["risk"].get("siting", {}).get("rows", []):
            for v in row.values():
                if isinstance(v, dict):
                    v.pop("cells", None)
    cp = report(ev, "copilot", "copilot_eval.json")
    if cp:
        ev["copilot"] = {k: v for k, v in cp.items() if k != "rules"}
    q = quality()
    if q:
        ev["quality"] = q
    else:
        ev["missing"].append("docs/DATA_QUALITY.md")
    out = ROOT / "data" / "results" / "evidence.json"
    six = baselines(OUT / "scorecard_real_six.csv")
    if six:
        ev["baselines"] = six
    else:
        ev["missing"].append("the six-strategy run (python scripts/scorecard.py --sites masinagudi ooty coonoor mukurthi "
                             "--seeds 20 --out outputs/scorecard_real_six.csv)")
    if ev["missing"]:
        print("Evidence unchanged. Missing inputs:", *ev["missing"], sep="\n  ")
        print("Run python scripts/reproduce.py to rebuild the local scorecards.")
        return 1
    print("Report sources:", ev["sources"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(ev, indent=1, default=float), encoding="utf-8")
    print(out, f"{out.stat().st_size / 1024:.0f} KB", "missing:", ev["missing"])
    for c in ev["scorecards"]:
        for r in c["rows"]:
            d = r["mincut_vs_nearest"]
            print(f"  {c['title'][:28]:28s} {r['condition']:16s} n={r['n']:3d} none {r['ha']['no intervention']:6.1f} NF {r['ha']['nearest flame']:5.1f} "
                  f"MC {r['ha']['min-cut containment']:5.1f} | {d['mean']:+.1f} ({d['lo']:+.1f} to {d['hi']:+.1f})")
    for r in ev.get("surprises", {}).get("rows", []):
        for s in CORE[1:]:
            e = r[s]["extra_ha"]
            print(f"  surprise {r['condition']:10s} {s:20s} {r[s]['ha_without']:5.1f} -> {r[s]['ha_with']:5.1f}  "
                  f"extra {e['mean']:+.1f} ({e['lo']:+.1f} to {e['hi']:+.1f})  contained {r[s]['contained_pct_with']:.0f} %")
    for f in ev["fleet"]:
        print("  fleet", f["crews"], round(f["nearest_ha"], 1), round(f["mincut_ha"], 1), round(f["mincut_vs_nearest"]["mean"], 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
