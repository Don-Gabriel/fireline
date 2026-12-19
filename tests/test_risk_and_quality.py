"""Data-quality checks find planted faults, and the risk features cannot see the future."""
import numpy as np
import pandas as pd

from fireline.dataquality import check_grid, check_table
from fireline.risk import (WEATHER_RULES, choose_bases, daily_weather, history_features, km_to_nearest_base,
                           largest_towns, sample_training, scores, undo_sampling)


def clean_hours(days=40, start="2020-01-20"):
    t = pd.date_range(start, periods=days * 24, freq="1h")
    hour = t.hour.to_numpy()
    return pd.DataFrame({"time": t, "temperature_2m": 20 + 8 * np.sin((hour - 8) / 24 * 2 * np.pi),
                         "relative_humidity_2m": 55 - 25 * np.sin((hour - 8) / 24 * 2 * np.pi),
                         "wind_speed_10m": 3.0, "wind_direction_10m": 90.0, "wind_gusts_10m": 6.0,
                         "precipitation": 0.0})


def test_cleaner_finds_and_repairs_planted_faults():
    clean = clean_hours()
    dirty = clean.copy()
    dirty.loc[10, "temperature_2m"] = np.nan                      # missing
    dirty.loc[50, "relative_humidity_2m"] = 250.0                 # impossible
    dirty.loc[90, "temperature_2m"] += 18.0                       # a spike that stays inside the legal range
    dirty["wind_speed_10m"] = dirty["wind_speed_10m"].astype(object)
    dirty.loc[120, "wind_speed_10m"] = "n/a"                      # text in a number column
    dirty = pd.concat([dirty, dirty.iloc[[200, 201]]]).sample(frac=1.0, random_state=0)   # duplicates, shuffled
    fixed, rep = check_table(dirty, "planted", **WEATHER_RULES)
    found = {f["check"].split(" ")[0] for f in rep.findings}
    assert {"duplicate", "outside", "not", "isolated", "missing"} <= found
    assert len(fixed) == len(clean) and fixed["time"].is_monotonic_increasing
    assert not fixed.drop(columns="time").isna().any().any()
    assert abs(fixed.loc[90, "temperature_2m"] - clean.loc[90, "temperature_2m"]) < 3.0   # spike repaired
    assert abs(fixed.loc[50, "relative_humidity_2m"] - clean.loc[50, "relative_humidity_2m"]) < 8.0


def test_clean_table_passes_untouched():
    clean = clean_hours()
    fixed, rep = check_table(clean, "clean", **WEATHER_RULES)
    assert rep.problems == 0 and len(fixed) == len(clean)


def test_grid_holes_are_filled_from_neighbours():
    a = np.full((10, 10), 500.0)
    a[3, 3], a[7, 2] = np.nan, 99999.0
    fixed, rep = check_grid(a, "elevation", low=0, high=2700)
    assert rep.problems == 2 and np.allclose(fixed, 500.0)


def test_rain_history_excludes_the_day_itself():
    h = clean_hours(days=50)
    wet_day = pd.Timestamp("2020-02-20")
    h.loc[h["time"].dt.normalize() == wet_day, "precipitation"] = 1.0          # 24 mm on that day only
    d = daily_weather(h)
    assert d.loc[wet_day, "rain_today"] == 24.0
    assert d.loc[wet_day, "rain_3d"] == 0.0                                   # that morning, nothing had fallen yet
    assert d.loc[wet_day + pd.Timedelta(days=1), "rain_3d"] == 24.0
    assert d.loc[wet_day, "days_since_rain"] > 20 and d.loc[wet_day + pd.Timedelta(days=1), "days_since_rain"] == 0


def test_fire_history_uses_only_earlier_years():
    L = {"meta": {"rows": 4, "cols": 4}}
    fd = pd.DataFrame({"date": pd.to_datetime(["2018-03-01", "2019-03-01", "2021-03-01"]), "cell": [5, 5, 5]})
    assert np.isnan(history_features(fd, L, 2017)).all()
    assert history_features(fd, L, 2019)[5, 0] == 0.5                         # one fire in 2017-2018
    assert history_features(fd, L, 2021)[5, 0] == 0.5                         # two fires in 2017-2020; 2021 not counted
    assert history_features(fd, L, 2021)[6, 1] == 0.5 and history_features(fd, L, 2021)[15, 1] == 0.0


def test_bases_go_where_the_weight_is():
    cols = 20
    weight = np.zeros(400)
    weight[[2 * cols + 2, 17 * cols + 17]] = [3.0, 1.0]                       # two hot spots in opposite corners
    candidates = np.arange(400)
    one = choose_bases(weight, candidates, 1, cols)
    two = choose_bases(weight, candidates, 2, cols)
    assert sorted(two) == [2 * cols + 2, 17 * cols + 17]
    assert km_to_nearest_base(two, [2 * cols + 2, 17 * cols + 17], cols).max() == 0.0
    assert one == [2 * cols + 2]                                              # a single base goes to the heavier one
    towns = np.zeros(400); towns[[5, 6, 300]] = [0.9, 0.8, 0.5]
    assert largest_towns(towns, 2, cols, spacing_km=8.0) == [5, 300]         # cell 6 is too close to cell 5


def test_sampling_correction_and_scores():
    assert abs(undo_sampling(0.5, 0.01) - 0.01 / 1.01) < 1e-12
    rng = np.random.default_rng(0)
    y = (rng.random(20_000) < 0.01).astype(int)
    X = rng.random((20_000, 3))
    Xs, ys, kept = sample_training(X, y, rng, negatives_per_positive=10)
    assert ys.sum() == y.sum() and 0 < kept <= 1
    perfect, useless = scores(y, y.astype(float)), scores(y, rng.random(len(y)))
    assert perfect["roc_auc"] == 1.0 and perfect["fires_in_top_1pct"] > 0.9
    assert 0.4 < useless["roc_auc"] < 0.6
