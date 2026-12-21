"""Synthetic paired cases exercise the complete design without fitting a model."""
import json

import pytest

from scripts.trial_report import markdown, summary


@pytest.fixture
def rows():
    cases = []
    for site in ("masinagudi", "ooty", "coonoor", "mukurthi", "hills"):
        for seed in range(3100, 3112):
            for factor in (1, 2, 4):
                for turn, outage in ((0, "none"), (90, "none"), (90, "partial"),
                                     (180, "partial"), (90, "thermal"), (90, "total")):
                    partial = outage == "partial"
                    # Within each ignition the two turns share all three effects.
                    change = {1: 6, 2: 12, 4: 0}[factor] if partial else 0
                    positives = 0 if factor == 4 else factor
                    ap = {1: 0.25, 2: 0.5, 4: None}[factor]
                    cases.append(dict(
                        site=site, seed=seed, factor=factor, turn=turn, outage=outage,
                        baseline_ha=50, previous_ha=30,
                        updated_ha=30 - change if seed < 3106 else 30 + change,
                        previous_stop=300 if seed < 3106 else None,
                        updated_stop=480 if partial else (300 if seed < 3106 else None),
                        previous_attempts=7, updated_attempts=8 if partial else 7,
                        previous_lines=5, updated_lines=6 if partial else 5,
                        previous_ap=ap, updated_ap=0.75 if partial and positives else ap,
                        positives=positives,
                    ))
    return cases


def test_primary_interval_resamples_whole_ignitions(rows):
    report = summary(rows)
    primary = report["primary"]
    assert (primary["n"], primary["clusters"]) == (360, 60)
    assert (primary["wins"], primary["ties"], primary["losses"]) == (120, 120, 120)
    assert primary["delta_ha"] == 0
    # Each ignition averages +6 or -6 ha. The central 95% of Binomial(60, 0.5)
    # spans about 22 to 38 wins. Sampling 360 rows independently is too narrow.
    assert primary["ci95_ha"] == pytest.approx([-1.6, 1.6], abs=0.21)
    assert report == summary(rows[::-1])
    assert json.loads(json.dumps(report, allow_nan=False)) == report


def test_direction_and_design_splits(rows):
    for r in rows:
        if r["outage"] == "partial":
            r["updated_ha"] = 28 if r["turn"] == 90 else 31
    report = summary(rows)
    primary = report["primary"]
    assert (primary["baseline_ha"], primary["previous_ha"], primary["updated_ha"]) == (50, 30, 29.5)
    assert primary["delta_ha"] == 0.5
    assert primary["ci95_ha"] == [0.5, 0.5]
    assert report["all"]["n"] == 1080
    assert report["by_factor"]["1"]["n"] == 360
    assert report["primary_by_factor"]["1"]["n"] == 120
    assert report["primary_by_site"]["hills"]["clusters"] == 12
    assert report["primary_by_site"]["hills"]["n"] == 72
    assert report["by_condition"]["90_partial"]["wins"] == 180
    assert report["by_condition"]["180_partial"]["losses"] == 180
    assert report["by_condition"]["90_thermal"]["ties"] == 180
    assert report["by_condition"]["90_total"]["ci95_ha"] == [0, 0]


def test_unresolved_fires_and_empty_forecast_windows(rows):
    report = summary(rows)
    p = report["primary"]
    assert (p["previous_stops"], p["previous_unresolved"], p["previous_minutes"]) == (180, 180, 390)
    assert (p["updated_stops"], p["updated_unresolved"], p["updated_minutes"]) == (360, 0, 480)
    assert (p["previous_attempts"], p["updated_attempts"]) == (7, 8)
    assert (p["previous_lines"], p["updated_lines"]) == (5, 6)
    assert (p["ap_n"], p["previous_ap"], p["updated_ap"]) == (240, 0.375, 0.75)
    empty = report["primary_by_factor"]["4"]
    assert (empty["ap_n"], empty["previous_ap"], empty["updated_ap"]) == (0, None, None)
    table = markdown(json.loads(json.dumps(report, sort_keys=True)))
    assert "0.375" in table and "0.750" in table and "120 / 120 / 120" in table
    assert "None" not in table and "nan" not in table


def test_reject_duplicate_missing_or_unplanned_trials(rows):
    with pytest.raises(ValueError, match="(?i)duplicate"):
        summary(rows[:-1] + [rows[0]])
    with pytest.raises(ValueError, match="(?i)missing"):
        summary([r for r in rows if r["seed"] != 3111])
    rows[0]["seed"] = 3099
    with pytest.raises(ValueError, match="(?i)unexpected"):
        summary(rows)


@pytest.mark.parametrize("outage", ["thermal", "total"])
@pytest.mark.parametrize("field,value", [("ha", 29), ("stop", None), ("attempts", 8),
                                         ("lines", 4), ("ap", 0.5)])
def test_reject_any_difference_in_negative_controls(rows, outage, field, value):
    row = next(r for r in rows if r["outage"] == outage)
    row["updated_" + field] = value
    with pytest.raises(ValueError, match="(?i)negative control"):
        summary(rows)


@pytest.mark.parametrize("bad", [None, float("nan"), 1.01])
def test_reject_invalid_scores_when_positives_exist(rows, bad):
    rows[0]["previous_ap"] = bad
    with pytest.raises(ValueError, match="(?i)ap"):
        summary(rows)


@pytest.mark.parametrize("field,bad", [("previous_lines", 8), ("updated_stop", 490),
                                       ("baseline_ha", float("nan")), ("updated_ha", -1),
                                       ("positives", -1), ("positives", 0)])
def test_reject_impossible_measurements(rows, field, bad):
    rows[0][field] = bad
    with pytest.raises(ValueError):
        summary(rows)


@pytest.fixture
def terrain_rows(rows):
    cohort = [r for r in rows if r["outage"] != "none"]
    for r in cohort:
        r["seed"] += 100
        if r["outage"] == "total":
            for field in ("ha", "stop", "attempts", "lines", "ap"):
                r["terrain_" + field] = r["previous_" + field]
        else:
            r.update(terrain_ha=28, terrain_stop=440, terrain_attempts=10,
                     terrain_lines=7, terrain_ap=0.875 if r["positives"] else None)
    return cohort


def test_terrain_comparisons_keep_both_original_forecasts_distinct(terrain_rows):
    from scripts.trial_report import terrain_markdown, terrain_summary
    report = terrain_summary(terrain_rows)
    p, s = report["primary"], report["secondary"]
    assert (p["n"], s["n"], p["clusters"]) == (360, 360, 60)
    assert (p["previous_ha"], p["terrain_ha"], p["delta_ha"]) == (30, 28, 2)
    assert p["ci95_ha"] == [2, 2]
    assert (p["wins"], p["ties"], p["losses"]) == (360, 0, 0)
    assert (s["wins"], s["ties"], s["losses"]) == (240, 0, 120)
    assert s["ci95_ha"] == pytest.approx([0.4, 3.6], abs=0.21)
    assert (s["updated_stops"], s["terrain_stops"], s["terrain_minutes"]) == (360, 360, 440)
    assert (p["terrain_attempts"], p["terrain_lines"], p["ap_n"]) == (10, 7, 240)
    assert (p["previous_ap"], s["updated_ap"], s["terrain_ap"]) == (0.375, 0.75, 0.875)
    assert report["primary_by_factor"]["1"]["wins"] == 120
    assert report["secondary_by_factor"]["1"]["wins"] == 60
    assert report["secondary_by_factor"]["4"]["terrain_ap"] is None
    assert report["primary_by_condition"]["90_thermal"]["wins"] == 180
    assert report["secondary_by_condition"]["90_total"]["ties"] == 180
    table = terrain_markdown(json.loads(json.dumps(report, sort_keys=True, allow_nan=False)))
    assert "0.375" in table and "0.750" in table and "0.875" in table
    assert "360 / 0 / 0" in table and "240 / 0 / 120" in table


def test_terrain_cohort_requires_all_four_conditions_and_new_seeds(terrain_rows):
    from scripts.trial_report import terrain_summary
    with pytest.raises(ValueError, match="(?i)missing"):
        terrain_summary(terrain_rows[1:])
    terrain_rows[0]["seed"] = 3100
    with pytest.raises(ValueError, match="(?i)unexpected"):
        terrain_summary(terrain_rows)


@pytest.mark.parametrize("outage,arm", [("thermal", "updated"), ("total", "updated"),
                                        ("total", "terrain")])
def test_terrain_cohort_enforces_control_arms(terrain_rows, outage, arm):
    from scripts.trial_report import terrain_summary
    row = next(r for r in terrain_rows if r["outage"] == outage)
    row[arm + "_attempts"] += 1
    with pytest.raises(ValueError, match="(?i)negative control"):
        terrain_summary(terrain_rows)


@pytest.mark.parametrize("terrain", [False, True])
def test_all_published_trial_rows_reproduce_results(terrain):
    from pathlib import Path
    from scripts import trial_report as stats
    root = Path(__file__).resolve().parents[1]
    base = root / "data/results"
    name, record, analyse, render = (
        ("terrain", "terrain_trials", stats.terrain_summary, stats.terrain_markdown) if terrain else
        ("paired", "trials", stats.summary, stats.markdown))
    rows = [json.loads(line) for line in (base / f"{name}.jsonl").read_text().splitlines()]
    report = analyse(rows)
    assert report == json.loads((base / f"{record}.json").read_text())
    assert render(report) in (root / "docs/TRIALS.md").read_text(encoding="utf-8")


def test_exploratory_replication_reuses_only_validated_paired_cases():
    from pathlib import Path
    from scripts import trial_report as stats
    root = Path(__file__).resolve().parents[1]

    def load(name):
        path = root / f"data/results/{name}.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()]

    first, second = load("paired"), load("terrain")
    rendered = stats.replication_markdown(first, second)
    assert rendered in (root / "docs/TRIALS.md").read_text(encoding="utf-8")
    assert rendered == stats.replication_markdown(first[::-1], second[::-1])
    with pytest.raises(ValueError, match="Unexpected trial"):
        stats.replication_markdown(first, first)
