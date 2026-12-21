"""Out-of-sample checks keep all policies paired at each speed and event."""
import pytest
from scripts import district_benchmark as study


def test_paired_locations_and_conditions():
    jobs = study.cases(20)
    assert len(jobs) == len(set(jobs)) == 300
    assert len(set((j[0], j[1]) for j in jobs)) == 20
    assert {j[-1] for j in jobs} == {0.5, 1, 2}
    assert {j[-2] for j in jobs} == {"dry_day", "worst_days", "two_fires", "wind_turn", "crew_lost"}


def test_one_incident_has_six_responses_and_missing_pair_is_rejected():
    rows = study.run(study.cases(1)[0])
    assert len({r["strategy"] for r in rows}) == 6
    assert len({r["scenario"] for r in rows}) == 1
    assert all(r["ha"] >= 1 for r in rows)
    assert study.summary(rows)["runs"] == 6
    with pytest.raises(ValueError):
        study.summary(rows[:-1])
    with pytest.raises(ValueError):
        study.summary(rows[:-1] + [rows[0]])
