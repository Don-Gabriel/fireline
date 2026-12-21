"""Paired analysis for the fixed design in docs/TRIAL_PROTOCOL.md."""
from collections import defaultdict
from statistics import fmean

import numpy as np


SITES = ("masinagudi", "ooty", "coonoor", "mukurthi", "hills")
SEEDS = range(3100, 3112)
TERRAIN_SEEDS = range(3200, 3212)
FACTORS = (1, 2, 4)
CONDITIONS = ((0, "none"), (90, "none"), (90, "partial"), (180, "partial"),
              (90, "thermal"), (90, "total"))
TERRAIN_CONDITIONS = tuple(c for c in CONDITIONS if c[1] != "none")
EDGE_ARMS = ("previous", "updated")
TERRAIN_ARMS = (*EDGE_ARMS, "terrain")
HORIZON = 480
RESAMPLES = 10_000
BOOTSTRAP_SEED = 167


def _validate(rows, *, terrain=False):
    seeds, conditions = (TERRAIN_SEEDS, TERRAIN_CONDITIONS) if terrain else (SEEDS, CONDITIONS)
    arms = TERRAIN_ARMS if terrain else EDGE_ARMS
    expected = {(site, seed, turn, outage, factor)
                for site in SITES for seed in seeds
                for turn, outage in conditions for factor in FACTORS}
    counts = ["positives", "baseline_ha"]
    counts.extend(f"{arm}_{field}" for arm in arms for field in ("ha", "attempts", "lines"))
    seen = set()
    for r in rows:
        key = r["site"], r["seed"], r["turn"], r["outage"], r["factor"]
        if key in seen:
            raise ValueError(f"Duplicate trial {key}")
        if key not in expected:
            raise ValueError(f"Unexpected trial {key}")
        seen.add(key)
        for field in counts:
            if type(r[field]) is not int or r[field] < 0:
                raise ValueError(f"Invalid {field} for {key}")
        for arm in arms:
            # With weather still available the travel-time candidate can differ.
            if r["outage"] == "total" or (r["outage"] == "thermal" and arm == "updated"):
                for field in ("ha", "stop", "attempts", "lines", "ap"):
                    if r["previous_" + field] != r[f"{arm}_{field}"]:
                        raise ValueError(f"Negative control differs on {arm} {field} for {key}")
            ap = r[arm + "_ap"]
            if (ap is None) != (r["positives"] == 0) or (ap is not None and not 0 <= ap <= 1):
                raise ValueError(f"Invalid {arm} AP for {key}")
            stop = r[arm + "_stop"]
            if stop is not None and not 0 <= stop <= HORIZON:
                raise ValueError(f"Invalid {arm} stop time for {key}")
            if r[arm + "_lines"] > r[arm + "_attempts"]:
                raise ValueError(f"Invalid {arm} line count for {key}")
    missing = expected - seen
    if missing:
        raise ValueError(f"Missing {len(missing)} trials including {min(missing)}")


def _sample(rows, arms=EDGE_ARMS):
    reference, candidate = arms
    n = len(rows)
    totals = defaultdict(int)
    wins = losses = 0
    for r in rows:
        delta = r[reference + "_ha"] - r[candidate + "_ha"]
        totals[r["site"], r["seed"]] += delta
        wins += delta > 0
        losses += delta < 0

    # Every split has equally many settings per ignition. Draw entire paired
    # totals in a stable order and divide by the unchanged number of trials.
    clusters = len(totals)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = rng.choice([totals[k] for k in sorted(totals)], size=(RESAMPLES, clusters))
    interval = np.percentile(draws.sum(axis=1) / n, [2.5, 97.5])
    scored = [r for r in rows if r["positives"]]
    result = dict(n=n, clusters=clusters, wins=wins, ties=n - wins - losses, losses=losses,
                  baseline_ha=fmean(r["baseline_ha"] for r in rows),
                  delta_ha=sum(totals.values()) / n, ci95_ha=interval.tolist(), ap_n=len(scored))
    for arm in arms:
        for metric in ("ha", "attempts", "lines"):
            key = f"{arm}_{metric}"
            result[key] = fmean(r[key] for r in rows)
        times = [r[arm + "_stop"] for r in rows]
        unresolved = times.count(None)
        result[arm + "_stops"] = n - unresolved
        result[arm + "_unresolved"] = unresolved
        result[arm + "_minutes"] = fmean(HORIZON if t is None else t for t in times)
        result[arm + "_ap"] = fmean(r[arm + "_ap"] for r in scored) if scored else None
    return result


def seed_interval(rows, reference, candidate):
    """Sensitivity check for sensor and spotting draws shared across the five sites."""
    groups = defaultdict(int)
    for row in rows:
        groups[row["seed"]] += row[f"{reference}_ha"] - row[f"{candidate}_ha"]
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = rng.choice([groups[k] for k in sorted(groups)], size=(RESAMPLES, len(groups)))
    return np.percentile(draws.sum(axis=1) / len(rows), [2.5, 97.5]).tolist()


def _bootstrap_info():
    return dict(seed=BOOTSTRAP_SEED, resamples=RESAMPLES, cluster=["site", "seed"])


def _by_factor(rows, arms=EDGE_ARMS):
    return {str(f): _sample([r for r in rows if r["factor"] == f], arms) for f in FACTORS}


def _by_condition(rows, conditions, arms=EDGE_ARMS):
    groups = defaultdict(list)
    for r in rows:
        groups[r["turn"], r["outage"]].append(r)
    return {f"{turn}_{outage}": _sample(groups[turn, outage], arms) for turn, outage in conditions}


def summary(rows: list[dict]) -> dict:
    """Require the full trial grid before estimating the planned contrasts."""
    _validate(rows)
    primary = [r for r in rows if r["outage"] == "partial"]

    return dict(
        bootstrap=_bootstrap_info(),
        primary=_sample(primary), all=_sample(rows),
        primary_seed_ci95_ha=seed_interval(primary, *EDGE_ARMS),
        primary_by_factor=_by_factor(primary), by_factor=_by_factor(rows),
        primary_by_site={s: _sample([r for r in primary if r["site"] == s]) for s in SITES},
        by_condition=_by_condition(rows, CONDITIONS),
    )


def terrain_summary(rows: list[dict]) -> dict:
    """Compare Terrain + edge against each frozen forecast on the new ignitions."""
    _validate(rows, terrain=True)
    partial = [r for r in rows if r["outage"] == "partial"]
    report = dict(bootstrap=_bootstrap_info())
    for name, reference in (("primary", "previous"), ("secondary", "updated")):
        arms = reference, "terrain"
        report[name] = _sample(partial, arms)
        report[name + "_seed_ci95_ha"] = seed_interval(partial, *arms)
        report[name + "_by_factor"] = _by_factor(partial, arms)
        report[name + "_by_condition"] = _by_condition(rows, TERRAIN_CONDITIONS, arms)
    return report


def _comparisons(report, name, conditions, condition_key):
    names = {"none": "ordinary coverage", "partial": "partial outage",
             "thermal": "no heat reports", "total": "no heat or weather reports"}
    main = [("**Partial outage, all rates**", report[name])]
    for f in FACTORS:
        main.append((f"Partial outage, {f}×", report[name + "_by_factor"][str(f)]))
    for turn, outage in conditions:
        main.append((f"{turn}°, {names[outage]}", report[condition_key][f"{turn}_{outage}"]))
    return main


def _interval_note(report):
    b = report["bootstrap"]
    return (f"The 95% percentile intervals use {b['resamples']:,} bootstrap draws "
            f"(seed {b['seed']}). Each draw keeps all runs for a site and seed together.")


def _area_table(samples, arms, labels):
    reference, candidate = arms
    lines = [
        f"| Comparison | Pairs | Unopposed | {labels} | Difference | 95% interval | Wins / ties / losses |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, s in samples:
        low, high = s["ci95_ha"]
        lines.append(f"| {name} | {s['n']:,} | {s['baseline_ha']:.2f} | {s[reference + '_ha']:.2f} | "
                     f"{s[candidate + '_ha']:.2f} | {s['delta_ha']:.3f} | {low:.3f} to {high:.3f} | "
                     f"{s['wins']} / {s['ties']} / {s['losses']} |")
    return lines


def _effort_table(samples, arms, order):
    lines = [
        "", "### Full stops, effort and forecast ranking", "",
        f"{order} Stops are counts. Minutes, attempts and completed lines "
        "are means per trial. Unresolved fires contribute 480 minutes. Average precision (AP) is the mean "
        "across trials with new unopposed spread in the 30 minutes after the first decision.", "",
        "| Comparison | Full stops | Unresolved | Minutes | Attempts | Lines | Trials with spread | AP |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, s in samples:
        def values(metric, spec=""):
            return " / ".join(format(s[f"{arm}_{metric}"], spec) for arm in arms)

        ap = values("ap", ".3f") if s["ap_n"] else "—"
        lines.append(f"| {name} | {values('stops')} | {values('unresolved')} | {values('minutes', '.1f')} | "
                     f"{values('attempts', '.2f')} | {values('lines', '.2f')} | {s['ap_n']} | {ap} |")
    return lines


def markdown(report: dict) -> str:
    """Render the paired outcomes from the stored summary, including zero scores."""
    main = _comparisons(report, "primary", CONDITIONS, "by_condition")
    main.append(("All conditions, all rates", report["all"]))
    for f in FACTORS:
        main.append((f"All conditions, {f}×", report["by_factor"][str(f)]))
    sites = [(f"Partial outage, {s.title() if s != 'hills' else 'synthetic hills'}",
              report["primary_by_site"][s]) for s in SITES]
    lines = [
        "### Area burned at eight hours", "",
        "Areas are means in hectares. The difference is previous minus updated. "
        "A win means the update burned fewer hectares. " + _interval_note(report), "",
    ]
    lines.extend(_area_table(main + sites, EDGE_ARMS, "Previous | Updated"))
    lines.extend(_effort_table(main, EDGE_ARMS, "Paired values show previous / updated."))
    return "\n".join(lines)


def terrain_markdown(report: dict) -> str:
    """Show both paired comparisons and all three arms' operational outcomes."""
    primary = _comparisons(report, "primary", TERRAIN_CONDITIONS, "primary_by_condition")
    secondary = _comparisons(report, "secondary", TERRAIN_CONDITIONS, "secondary_by_condition")
    lines = [
        "### Terrain + edge compared with the previous forecast", "",
        "Areas are mean hectares burned at eight hours. Each difference subtracts Terrain + edge "
        "from the comparison forecast. A win means Terrain + edge burned fewer hectares. "
        + _interval_note(report), "",
    ]
    lines.extend(_area_table(primary, ("previous", "terrain"), "Previous | Terrain + edge"))
    lines.extend(["", "### Terrain + edge compared with the edge blend", ""])
    lines.extend(_area_table(secondary, ("updated", "terrain"), "Edge | Terrain + edge"))
    combined = [(name, p | s) for (name, p), (_, s) in zip(primary, secondary, strict=True)]
    lines.extend(_effort_table(combined, TERRAIN_ARMS, "Values show previous / edge / Terrain + edge."))
    return "\n".join(lines)


def replication_markdown(first, second):
    """Exploratory repeat of the edge contrast on the second set and pooled pairs."""
    _validate(first)
    _validate(second, terrain=True)
    extra = [r for r in second if r["outage"] == "partial"]
    pooled = [r for r in first if r["outage"] == "partial"] + extra
    lines = [
        "| Edge vs previous | Pairs | Previous AP | Edge AP | Mean reduction (ha) | 95% interval | Wins / ties / losses |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for label, rows in (("Second experiment", extra), ("Both experiments", pooled)):
        r = _sample(rows)
        lo, hi = r["ci95_ha"]
        lines.append(f"| {label} | {r['n']} | {r['previous_ap']:.3f} | {r['updated_ap']:.3f} | "
                     f"{r['delta_ha']:.3f} | {lo:.3f} to {hi:.3f} | {r['wins']} / {r['ties']} / {r['losses']} |")
    scored = [r for r in pooled if r["positives"]]
    improved = [r for r in scored if r["updated_ap"] > r["previous_ap"]]
    wins = sum(r["updated_ha"] < r["previous_ha"] for r in improved)
    losses = sum(r["updated_ha"] > r["previous_ha"] for r in improved)
    lo, hi = seed_interval(pooled, *EDGE_ARMS)
    lines.extend([
        "",
        f"Resampling whole seeds across all sites gives a pooled interval of {lo:.3f} to {hi:.3f} ha less. "
        f"The edge forecast ranked new burns better on {len(improved)} of {len(scored)} scorable cases. "
        f"Of those {len(improved)} cases, {wins} burned less area, {len(improved)-wins-losses} tied and "
        f"{losses} burned more. A higher ranking score alone does not establish better containment.",
    ])
    return "\n".join(lines)
