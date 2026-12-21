"""The weather experiment is chronological and may not fill gaps with invented dry days."""
import numpy as np
import pandas as pd
import pytest


def test_history_contains_only_complete_days_before_the_fire():
    from scripts.spread_correction import history
    t = pd.Timestamp("2021-03-15")
    index = pd.date_range(end=t, periods=31, freq="D")
    daily_mm = pd.Series(0.0, index=index)
    daily_mm.loc[[index[0], index[-5], t]] = [3, 8, 25]
    assert history(daily_mm, t + pd.Timedelta(hours=15)) == (3, 11.0)
    assert history(daily_mm.drop(index[-2]), t) is None
    assert history(daily_mm, index[10]) is None


def test_changing_the_test_outcomes_cannot_change_a_prediction():
    from scripts.spread_correction import predictions
    rows = pd.DataFrame({"year": [2017, 2021, 2022, 2024], "month": [2, 3, 2, 3],
                         "dry_days": [10, 4, 11, 5], "rain_mm": [10, 20, 10, 22],
                         "observed": [400., 400., 10., 20.], "baseline": [200., 200., 200., 200.]})
    before = predictions(rows)
    rows.loc[rows.year > 2021, "observed"] = 10000
    assert predictions(rows) == pytest.approx(before)
    assert np.asarray(before) == pytest.approx([400., 400.])
