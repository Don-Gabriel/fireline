"""Regression checks on the public-data experiment, independent of the official evaluation."""
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_probability_bands_count_every_cell_once_and_handle_empty_bands():
    from scripts.calibration import reliability
    bands = reliability(np.array([0, 0, 1, 1]), np.array([0, .009, .011, 1.]))
    assert sum(b["cell_days"] for b in bands) == 4
    assert sum(b["observed"] for b in bands) == 2
    near = next(b for b in bands if b["lo"] < .01 < b["hi"])
    assert near["cell_days"] == 2 and near["observed"] == 1
    assert near["mean_prediction"] == pytest.approx(.01)
    assert near["observed_rate"] == .5
    assert all(b["observed_rate"] is None for b in bands if not b["cell_days"])


def test_combination_respects_last_seen_and_breaks_ties_with_model():
    from scripts.calibration import combined
    scores = combined(np.array([0., 1., 1., 2.]), np.array([.999, .4, .7, .001]))
    assert scores[3] > scores[2] > scores[1] > scores[0]


def test_recorded_results_match_published_folds_and_document():
    from scripts.calibration import markdown
    result = json.loads((ROOT / "data/results/calibration.json").read_text(encoding="utf-8"))
    evidence = json.loads((ROOT / "data/results/evidence.json").read_text(encoding="utf-8"))["risk"]
    assert result["calibration_years"] == [2018, 2019]
    for year, fold in result["years"].items():
        assert max(fold["train_years"] + result["calibration_years"]) < int(year)
        assert fold["observed"] == evidence["by_year"][year]["gradient boosting"]["fire_cell_days"]
    pooled = result["pooled"]
    assert pooled["predicted"] == pytest.approx(evidence["calibration"]["predicted_total"])
    assert pooled["observed"] == evidence["calibration"]["observed_total"]
    for key, method in (("model", "gradient boosting"), ("persistence", "yesterday's fires only")):
        assert pooled["ap"][key] == pytest.approx(evidence["pooled"][method]["average_precision"])
    assert markdown(result) in (ROOT / "docs/RISK_MODEL.md").read_text(encoding="utf-8")
