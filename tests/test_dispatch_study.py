"""Independent controls for the prospective dispatch experiment."""
import numpy as np
import pytest

from fireline import trials
from scripts import dispatch_study as study


def sample():
    return [dict(site=site, seed=seed, factor=factor, turn=turn, outage=outage,
                 legacy_ha=8, arrival_ha=6, legacy_stop=None, arrival_stop=None,
                 legacy_lines=4, arrival_lines=3, legacy_attempts=5, arrival_attempts=4)
            for site, seed, factor, turn, outage in study.cases()]


def test_matched_design_and_adoption():
    rows = sample()
    assert len(rows) == 720
    result = study.summary(rows)
    assert result["eligible"]
    assert result["partial"]["ci95_ha"] == [2., 2.]
    assert result["partial"]["clusters"] == 60 and result["partial"]["n"] == 360
    assert result["none"]["n"] == result["total"]["n"] == 180
    for row in rows:
        if row["outage"] == "none":
            row["arrival_ha"] = 10
    assert not study.summary(rows)["eligible"]
    rows = sample()
    next(r for r in rows if r["outage"] == "partial")["legacy_stop"] = 420
    assert not study.summary(rows)["eligible"]


def test_missing_duplicate_invalid_and_tied_results():
    rows = sample()
    for wrong in (rows[:-1], rows + rows[:1], [dict(rows[0], seed=0)] + rows[1:],
                  [dict(rows[0], arrival_lines=99)] + rows[1:]):
        with pytest.raises(ValueError):
            study.summary(wrong)
    assert not study.summary([dict(r, arrival_ha=8) for r in rows])["eligible"]


def test_replay_labels_are_classified_by_scheduled_completion():
    y = np.zeros((5, 4), dtype=int)
    y[0, :2] = 1
    y[1:3, 2:] = 1
    y[3, 3] = 1
    totals = study.classify(y, [(0, 3), (1, 2), (2, 3), (3, 6), (4, 2)])
    assert totals == dict(targets=5, burning=1, already_affected=0, new30=2,
                          new30_by_finish=1, new60_only=1, new60_only_by_finish=1, outside=1)


def test_paired_dispatch_uses_old_edge_for_control_and_repeats():
    case = ("hills", 3830, 1, 90, "partial")
    record = study.evaluate(case)
    assert record == study.evaluate(case)
    site, seed, factor, turn, outage = case
    old = trials.run_trial(site, seed, turn, outage, factor, frames=False)
    for metric in ("ha", "stop", "attempts", "lines"):
        assert record[f"legacy_{metric}"] == old[f"updated_{metric}"]


def test_first_decision_checks_all_four_maps(monkeypatch):
    # The old experimental interface returned only the 30-minute ranking.
    # A change to the 60-minute map also changes what dispatch sees.
    original = trials.Forecaster.forecast
    initial_calls = 0

    def altered(self, step, models):
        nonlocal initial_calls
        x, maps, base, diagnostics = original(self, step, models)
        if step == trials.FIRST:
            initial_calls += 1
            if initial_calls == 2:
                maps = maps.copy()
                maps[3] = maps[2]
        return x, maps, base, diagnostics

    monkeypatch.setattr(trials.Forecaster, "forecast", altered)
    with pytest.raises(ValueError, match="Different initial forecast"):
        study.evaluate(("hills", 3830, 1, 90, "partial"))


def test_study_table_includes_negative_results_and_costs():
    rows = sample()
    for row in rows:
        if row["outage"] == "total":
            row["arrival_ha"] = 10
    output = study.table(study.summary(rows))
    assert "0 / 0 / 180" in output
    assert "-2.000" in output
    assert "360 / 0 / 0" in output
    assert "5.00 / 4.00" in output
    assert "4.00 / 3.00" in output


def test_second_experiment_uses_disjoint_cases_and_a_stricter_interval():
    assert set(study.cases("front")).isdisjoint(study.cases())
    rows = [{k.replace("arrival_", "front_"): v + 100 if k == "seed" else v
             for k, v in r.items()} for r in sample()]
    report = study.summary(rows, "front")
    assert report["candidate"] == "front" and report["eligible"]
    assert report["partial"]["ci975_ha"] == [2., 2.]
    with pytest.raises(ValueError):
        study.summary(rows)


@pytest.mark.parametrize("candidate, prefix", [("arrival", "dispatch"), ("front", "front")])
def test_published_decision_follows_all_pairs_and_matches_report(candidate, prefix):
    import json
    records = study.RECORDS
    rows = [json.loads(line) for line in (records / f"{prefix}_pairs.jsonl").read_text().splitlines()]
    report = study.summary(rows, candidate)
    assert report == json.loads((records / f"{prefix}_summary.json").read_text())
    assert not report["eligible"]
    doc = (study.ROOT / "docs/DISPATCH_STUDY.md").read_text(encoding="utf-8")
    assert study.table(report) in doc
    audit = json.loads((records / f"{prefix}_calibration.json").read_text())
    assert audit["legacy"]["targets"] == 41
    assert study.audit_table(audit) in doc
