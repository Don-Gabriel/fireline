"""No participant rows are needed to test the frozen transition check."""
import json
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score, roc_auc_score

from fireline.config import FuelBed, GridSpec
from fireline.physics import head_rate
from scripts import validate_transitions as vt


def examples():
    return pd.DataFrame({
        "scenario_id": ["a", "a", "b", "b"],
        "fuel_density": [.7, .7, .7, .7],
        "moisture": [.1] * 4, "slope_deg": [5., -5., 5., -5.],
        "wind_toward_target_ms": [4., -4., 4., -4.],
        "distance_m": [100., 100., 200., 200.], "ignited_next_step": [1, 0, 1, 0],
    })


def test_deduplicates_before_counting_missing_and_keeps_other_scenarios():
    d = examples()
    d.loc[0, "moisture"] = np.nan
    d.loc[3, "distance_m"] = 100.
    clean, audit = vt.clean(pd.concat([d, d], ignore_index=True))
    assert audit["input_rows"] == 8
    assert audit["duplicates"] == 4
    assert audit["incomplete"] == 1
    assert audit["missing_by_column"]["moisture"] == 1
    assert len(clean) == 3
    assert clean.ignited_next_step.sum() == 1


@pytest.mark.parametrize("field,value", [
    ("distance_m", 0), ("slope_deg", -90), ("fuel_density", 1.1),
    ("wind_toward_target_ms", np.inf), ("moisture", -1), ("ignited_next_step", 2),
    ("ignited_next_step", "maybe"),
])
def test_rejects_invalid_present_values(field, value):
    with pytest.raises(ValueError):
        vt.clean(examples().assign(**{field: value}))


def test_no_silent_omission_of_missing_schema_or_single_class_sample():
    with pytest.raises(ValueError, match="columns"):
        vt.clean(examples().drop(columns="moisture"))
    with pytest.raises(ValueError, match="both classes"):
        vt.evaluate(examples().assign(ignited_next_step=0), draws=10)
    with pytest.raises(ValueError, match="scenario"):
        vt.evaluate(examples().assign(scenario_id="one"), draws=10)


def test_frozen_direction_distance_and_label_independence():
    d = examples()
    score = vt.scores(d)
    expected = head_rate(.7, .1, 4., FuelBed(), np.tan(np.deg2rad(5))) * GridSpec().dt_min / 100
    assert score["frozen"][0] == pytest.approx(expected)
    assert score["frozen"][0] == pytest.approx(2 * score["frozen"][2])
    for column in ["wind_toward_target_ms", "slope_deg"]:
        flipped = d.copy()
        flipped.loc[0, column] *= -1
        assert vt.scores(flipped)["frozen"][0] < expected
    np.testing.assert_array_equal(vt.scores(d.drop(columns="ignited_next_step"))["frozen"], score["frozen"])
    assert (vt.scores(d.assign(fuel_density=.05))["frozen"] == 0).all()
    assert (vt.scores(d.assign(moisture=FuelBed().m_ext))["extinction_ties"] == 0).all()


def test_ties_and_paired_scenario_resampling():
    d = examples()
    d.loc[[2, 3], "ignited_next_step"] = [0, 1]
    report = vt.evaluate(d, draws=200)
    assert report == vt.evaluate(d.sample(frac=1, random_state=3), draws=200)
    y, scores = d.ignited_next_step, vt.scores(d)["frozen"]
    assert report["metrics"]["frozen"]["ap"]["estimate"] == pytest.approx(average_precision_score(y, scores))
    assert report["metrics"]["frozen"]["auc"]["estimate"] == pytest.approx(roc_auc_score(y, scores))
    assert report["metrics"]["fuel_only"]["ap"]["estimate"] == .5
    # Both groups are balanced. Whole-scenario resampling leaves prevalence fixed,
    # and resampling a single group twice gives the extrema of the paired AUC gain.
    assert report["metrics"]["fuel_only"]["ap"]["interval95"] == [.5, .5]
    assert report["metrics"]["frozen_minus_fuel"]["auc"]["interval95"] == [-.5, .5]
    assert report["bootstrap"]["valid"] == 200


def test_weighted_ranking_with_ties_and_omitted_groups_matches_sklearn():
    y = np.array([0, 1, 1, 0, 1, 0, 0])
    scores = np.array([6., 6., 3., 3., 5., 5., 1.])
    weights = np.array([0, 0, 1, 1, 2, 2, 2])
    ranks = np.unique(-scores, return_inverse=True)[1]
    expected = (average_precision_score(y, scores, sample_weight=weights),
                roc_auc_score(y, scores, sample_weight=weights))
    np.testing.assert_allclose(vt._rank_metrics(y, ranks, weights), expected)


def test_counts_out_one_class_bootstraps():
    d = examples().assign(ignited_next_step=[0, 0, 1, 1])
    b = vt.evaluate(d, draws=100)["bootstrap"]
    assert 0 < b["valid"] < b["draws"]


def test_reads_only_named_member_and_keeps_rows_out_of_evidence(tmp_path):
    archive = tmp_path / "test.zip"
    with ZipFile(archive, "w") as source:
        source.writestr(vt.MEMBER, examples().replace({"a": "PRIVATE_GROUP"}).to_csv(index=False))
        source.writestr("calibration_truth.csv", "never read")
    report = vt.from_archive(archive, draws=10)
    assert report["metrics"]["frozen"]["ap"]["estimate"] == 1.
    assert "PRIVATE_GROUP" not in json.dumps(report, allow_nan=False)
    assert len(report["member_sha256"]) == 64
