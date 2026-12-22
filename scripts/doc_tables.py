"""Keep the result tables in the documents equal to data/results/evidence.json.

    python scripts/doc_tables.py            # check; exit code 1 if a table in a document differs
    python scripts/doc_tables.py --write    # rewrite the tables from the evidence file

A table sits between two marker lines in a Markdown file:

    <!-- table: worst_days -->
    ...
    <!-- /table -->

Everything between the markers is made by this script. Nobody types a result into those tables.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", ROOT / "docs" / "ROUND1.md", ROOT / "docs" / "TECHNICAL.md", ROOT / "docs/BLACKOUT.md",
        ROOT / "docs/ROBUST.md"]
OURS, NEAREST, GREEDY = "min-cut containment", "nearest flame", "greedy line"
ORDER = ["dry_day", "worst_days", "two_fires", "wind_turn", "crew_lost"]
BLOCK = re.compile(r"(<!-- table: (\w+) -->\n)(.*?)(<!-- /table -->)", re.S)


def minus(v: float, digits: int = 1) -> str:
    """A number with a true minus sign, and no '-0.0'."""
    text = f"{v:.{digits}f}"
    if float(text) == 0:
        text = f"{0:.{digits}f}"
    return text.replace("-", "−")


def by_condition(rows: list) -> dict:
    return {r["condition"]: r for r in rows}


def worst_days(ev: dict) -> str:
    """The headline: nearest flame against minimum cut on the worst days."""
    s = by_condition(ev["baselines"]["rows"])["worst_days"]["strategies"]
    a, b = s[NEAREST], s[OURS]
    pct = lambda x, y: f"{100 * (x - y) / x:.0f} %"
    return "\n".join([
        "| | Nearest flame | Minimum cut (ours) | Change |", "|---|---|---|---|",
        f"| Area burned | {a['ha']:.1f} ha | **{b['ha']:.1f} ha** | {pct(a['ha'], b['ha'])} less |",
        f"| Firefighting actions | {a['actions']:.1f} | **{b['actions']:.1f}** | {pct(a['actions'], b['actions'])} fewer |",
        f"| Distance travelled by units | {a['travel_km']:.1f} km | **{b['travel_km']:.1f} km** | {pct(a['travel_km'], b['travel_km'])} less |",
        f"| Time to containment | {a['containment_min']:.0f} min | **{b['containment_min']:.0f} min** | "
        f"{a['containment_min'] - b['containment_min']:.0f} min sooner |"])


def real(ev: dict) -> str:
    """Real terrain, the three core responses, with the interval on the saving."""
    rows = by_condition(ev["scorecards"][0]["rows"])
    out = ["| Condition | Left alone | Nearest flame | Minimum cut | Saved, 95 % interval |", "|---|---|---|---|---|"]
    for key in ORDER:
        r = rows[key]
        d = r["mincut_vs_nearest"]
        out.append(f"| {r['condition_text']} | {r['ha']['no intervention']:.1f} | {r['ha'][NEAREST]:.1f} | **{r['ha'][OURS]:.1f}** | "
                   f"{minus(d['mean'])} ({minus(d['lo'])} to {minus(d['hi'])}) |")
    return "\n".join(out)


def baselines(ev: dict) -> str:
    """Hectares burned, then actions in brackets, for the four baselines and ours. The best of each is bold."""
    names = [NEAREST, "head attack", "protect values", GREEDY, OURS]
    rows = by_condition(ev["baselines"]["rows"])
    out = ["| Condition | Nearest flame | Head attack | Protect values | Greedy line | Minimum cut |", "|---|---|---|---|---|---|"]
    for key in ORDER:
        s = rows[key]["strategies"]
        ha = {n: f"{s[n]['ha']:.1f}" for n in names}
        act = {n: f"{s[n]['actions']:.1f}" for n in names}
        least_ha, least_act = min(ha.values(), key=float), min(act.values(), key=float)
        cells = [f"{'**' + ha[n] + '**' if ha[n] == least_ha else ha[n]} ({'**' + act[n] + '**' if act[n] == least_act else act[n]})"
                 for n in names]
        out.append(f"| {rows[key]['condition_text']} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def against_greedy(ev: dict) -> str:
    """Minimum cut against the strongest baseline, condition by condition: area, actions, minutes, distance."""
    rows = by_condition(ev["baselines"]["rows"])
    out = ["| Condition | Area: greedy line, ours | Difference, 95 % interval | Actions | Minutes to containment | Distance, km |",
           "|---|---|---|---|---|---|"]
    for key in ORDER:
        s, d = rows[key]["strategies"], rows[key]["mincut_vs"][GREEDY]
        g, m = s[GREEDY], s[OURS]
        out.append(f"| {rows[key]['condition_text']} | {g['ha']:.1f}, {m['ha']:.1f} | {minus(d['mean'])} ({minus(d['lo'])} to {minus(d['hi'])}) | "
                   f"{g['actions']:.1f}, **{m['actions']:.1f}** | {g['containment_min']:.0f}, **{m['containment_min']:.0f}** | "
                   f"{g['travel_km']:.1f}, **{m['travel_km']:.1f}** |")
    return "\n".join(out)


LABEL = {"no intervention": "Left alone", NEAREST: "Nearest flame", "head attack": "Head attack", "protect values": "Protect values",
         GREEDY: "Greedy line", OURS: "Minimum cut (ours)"}


def every_response(p: dict) -> str:
    out = ["| Response | Area burned, ha | Fires contained | Actions | Distance, km | Minutes to containment, where contained |",
           "|---|---|---|---|---|---|"]
    for name, label in LABEL.items():
        s = p["strategies"][name]
        minutes = s["containment_min"]
        out.append(f"| {label} | {s['ha']:.1f} | {s['contained_pct']:.0f} % | {s['actions']:.1f} | {s['travel_km']:.1f} | "
                   f"{'none' if minutes is None or minutes != minutes else format(minutes, '.0f')} |")
    return "\n".join(out)


def pooled(ev: dict) -> str:
    """All 400 fires on real terrain, every response."""
    return every_response(ev["baselines"]["pooled"])


def doubled(ev: dict) -> str:
    """The same 400 fires with every spread rate doubled."""
    return every_response(ev["growth"]["doubled_all"])


def district(_ev: dict) -> str:
    record = json.loads((ROOT / "data/results/district.json").read_text(encoding="utf-8"))
    cases = {(r["speed"], r["strategy"]): r for r in record["table"] if r["condition"] == "all"}
    rows = ["| Spread rate | Minimum cut (ha) | Greedy line (ha) | Minimum cut contained | Greedy line contained |",
            "|---|---:|---:|---:|---:|"]
    for speed, label in ((0.5, "Half"), (1, "Expected"), (2, "Double")):
        cut, greedy = (cases[speed, strategy] for strategy in ("min-cut containment", "greedy line"))
        rows.append(f"| {label} | {cut['ha']:.2f} | {greedy['ha']:.2f} | "
                    f"{cut['contained']:.0%} | {greedy['contained']:.0%} |")
    return "\n".join(rows)


def timing(ev: dict) -> str:
    record = json.loads((ROOT / "data/results/bulletin_timing.json").read_text(encoding="utf-8"))
    times = ev["timing"]
    return "\n".join([
        "| Operation on the test laptop | Measurement |",
        "|---|---:|",
        f"| One re-plan, mean | {times['plan_ms_mean']:.2f} ms |",
        f"| One 16-hour simulation with minimum cut | {times['run_s']['min-cut containment']:.3f} s |",
        f"| Bulletin from a stored forecast, median | {record['forecast']['median_ms']:.1f} ms |",
        f"| Bulletin from recorded weather, median | {record['replay']['median_ms']:.1f} ms |",
    ])


def blackout(_ev: dict) -> str:
    record = json.loads((ROOT / "data/results/blackout.json").read_text(encoding="utf-8"))
    rows = ["| Target | ROC AUC | AP | Previous AP | Wind AP | Brier | Previous Brier | Wind Brier |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for key, name in (("burning_now", "Burning now"), ("affected_now", "Affected so far"),
                      ("new_affected_3", "New by 30 min"), ("new_affected_6", "New by 60 min")):
        a, b, c = (record[method][key] for method in ("model", "previous", "radial"))
        rows.append(f"| {name} | {a['auc']:.3f} | {a['ap']:.3f} | {b['ap']:.3f} | {c['ap']:.3f} | "
                    f"{a['brier']:.4f} | {b['brier']:.4f} | {c['brier']:.4f} |")
    return "\n".join(rows)


def blackout_hits(_ev: dict) -> str:
    record = json.loads((ROOT / "data/results/blackout.json").read_text(encoding="utf-8"))
    rows = ["| Step | Elapsed | All new cells | Fireline hits | Previous hits | Wind hits | AP | Previous AP |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for step in record["steps"]:
        h = record["top100"][str(step)]["new_affected_3"]
        ap = record["checkpoint_ap_30"][str(step)]
        rows.append(f"| {step} | {step // 6} h | {h['total']} | {h['model']} | {h['previous']} | {h['radial']} | "
                    f"{ap['model']:.3f} | {ap['previous']:.3f} |")
    return "\n".join(rows)


def blackout_stress(_ev: dict) -> str:
    record = json.loads((ROOT / "data/results/blackout.json").read_text(encoding="utf-8"))
    rows = ["| Packet stream | AP | Previous AP | Brier | Previous Brier |", "|---|---:|---:|---:|---:|"]
    for key, pair in record["stress"].items():
        label = {"as_received": "As received", "delay_30min": "All arrivals 30 min late",
                 "without_both": "No thermal or weather reports"}.get(key, key.replace("without_", "No "))
        a, b = pair["model"], pair["previous"]
        rows.append(f"| {label} | {a['ap']:.3f} | {b['ap']:.3f} | {a['brier']:.4f} | {b['brier']:.4f} |")
    return "\n".join(rows)


def coordination(_ev: dict) -> str:
    record = json.loads((ROOT / "data/results/coordination.json").read_text(encoding="utf-8"))
    rows = ["| Response | Doubled orders a fire | Idle unit-minutes a fire (share of unit time) | Actions | Hectares saved per action | Hectares saved per unit-hour |",
            "|---|---|---|---|---|---|"]
    for key in (NEAREST, "head attack", "protect values", GREEDY, OURS):
        metrics = record["responses"][key]
        label = "Minimum cut (ours)" if key == OURS else key.capitalize()
        rows.append(f"| {label} | {metrics['doubled_orders']:g} | {metrics['idle_min']:.0f} "
                    f"({metrics['idle_share_pct']:.0f} %) | {metrics['actions']:.1f} | "
                    f"{metrics['saved_ha_per_action']:.1f} | {metrics['saved_ha_per_unit_hour']:.1f} |")
    return "\n".join(rows)


def robust_work(_ev: dict) -> str:
    record = json.loads((ROOT / "data/results/robust.json").read_text(encoding="utf-8"))
    rows = ["| Response | Mean final area (ha) | Contained out of 400 | Mean actions | Total simulated burnovers |",
            "|---|---:|---:|---:|---:|"]
    for key in ("expected first order", "checked first order", OURS, GREEDY,
                "protect values", "head attack", NEAREST, "no intervention"):
        metrics = record["all"]["strategies"][key]
        label = {OURS: "Minimum cut with the actual rate", "no intervention": "Left alone"}.get(key, key.capitalize())
        rows.append(f"| {label} | {metrics['area_ha']:.2f} | {metrics['contained']} | "
                    f"{metrics['actions']:.2f} | {metrics['burnovers']} |")
    return "\n".join(rows)


def robust_conditions(_ev: dict) -> str:
    record = json.loads((ROOT / "data/results/robust.json").read_text(encoding="utf-8"))
    labels = {"dry_day": "Dry afternoon", "worst_days": "Worst days", "two_fires": "Two ignitions",
              "wind_turn": "Wind turn", "crew_lost": "Crew lost"}
    rows = ["| Condition | Cases | Replaced | Expected (ha) | Checked (ha) | Saved (ha), 95% interval | Checked contained |",
            "|---|---:|---:|---:|---:|---:|---:|"]
    for key in ORDER:
        result = record[key]
        expected = result["strategies"]["expected first order"]
        checked = result["strategies"]["checked first order"]
        low, high = result["interval_95_ha"]
        rows.append(f"| {labels[key]} | {result['fires']} | {result['changed']} | {expected['area_ha']:.2f} | "
                    f"{checked['area_ha']:.2f} | {minus(result['saved_ha'], 2)} "
                    f"({minus(low, 2)} to {minus(high, 2)}) | {checked['contained']} |")
    return "\n".join(rows)


TABLES = {"coordination": coordination, "robust_work": robust_work, "robust_conditions": robust_conditions,
          "blackout": blackout, "blackout_hits": blackout_hits, "blackout_stress": blackout_stress,
          "district": district, "timing": timing, "worst_days": worst_days,
          "real": real, "baselines": baselines, "against_greedy": against_greedy,
          "pooled": pooled, "doubled": doubled}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="rewrite the tables instead of checking them")
    args = ap.parse_args()
    ev = json.loads((ROOT / "data" / "results" / "evidence.json").read_text(encoding="utf-8"))
    wrong = found = 0
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8").replace("\r\n", "\n")

        def fill(m):
            nonlocal wrong, found
            found += 1
            if m.group(2) not in TABLES:
                wrong += 1
                print(f"{doc.relative_to(ROOT).as_posix()}: no table is called {m.group(2)}")
                return m.group(0)
            made = TABLES[m.group(2)](ev) + "\n"
            if made != m.group(3):
                wrong += 1
                if not args.write:
                    print(f"{doc.relative_to(ROOT).as_posix()}: the table '{m.group(2)}' differs from data/results")
            return m.group(1) + made + m.group(4)

        new = BLOCK.sub(fill, text)
        if args.write and new != text:
            doc.write_text(new, encoding="utf-8", newline="\n")
    if args.write:
        print(f"Tables in the documents: {found}. Rewritten: {wrong}.")
        return 0
    print(f"Tables in the documents: {found}. Different from the evidence file: {wrong}."
          + (" Run python scripts/doc_tables.py --write." if wrong else ""))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
