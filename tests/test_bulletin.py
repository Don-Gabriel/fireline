"""Offline coverage, weather features and ranking of real regional squares."""
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from fireline import live, risk
from fireline.server import app

SAVED = json.loads((Path(__file__).parent / "data/open_meteo_forecast.json").read_text(encoding="utf-8"))
FETCHED = datetime(2026, 12, 20, 3, 47)


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("FIRELINE_OFFLINE", "1")
    monkeypatch.setattr(live, "CACHE", tmp_path / "forecast.json")
    monkeypatch.setattr(live, "now", lambda: datetime(2026, 12, 20, 12, 30))
    return live.check(SAVED["raw"], SAVED["points"])


def read():
    with TestClient(app) as client:
        response = client.get("/api/bulletin")
        assert response.status_code == 200
        return response.json()


def test_offline_forecast_drives_two_dated_maps_and_ten_distinct_blocks(cache):
    live.save(cache, FETCHED)
    result = read()
    assert result["mode"] == "forecast" and result["stale"]
    assert result["fetched_at"] == "2026-12-20T03:47:00"
    assert [day["date"] for day in result["days"]] == ["2026-12-20", "2026-12-21"]
    for day in result["days"]:
        assert not day["in_season"] and day["history_days"] < 30
        grid = day["percentiles"]
        assert len(grid) == 79 * 72 and 0 <= min(grid) < max(grid) <= 100
        top = day["blocks"]
        assert len({(b["row"] // 5, b["col"] // 5) for b in top}) == 10
        ranks = [grid[b["row"] * result["cols"] + b["col"]] for b in top]
        assert ranks == sorted(ranks, reverse=True) and ranks[0] == max(grid)
        assert all(b["reasons"] and b["place"] and 11 < b["lat"] < 12 for b in top)
    assert result["days"][0]["percentiles"] != result["days"][1]["percentiles"]
    # Same timestamp, different inputs. The forecast cache must still invalidate the map.
    for pt in cache["points"]:
        pt["precipitation"][72:96] = [8.] * 24
    live.save(cache, FETCHED)
    assert read()["days"][1]["percentiles"] != result["days"][1]["percentiles"]


@pytest.mark.parametrize("state", ["absent", "ended", "damaged"])
def test_no_current_forecast_means_a_clearly_dated_replay(cache, state):
    if state == "ended":
        cache["time"] = [t.replace("2026", "2025") for t in cache["time"]]
        live.save(cache, datetime(2025, 12, 20))
    if state == "damaged":
        cache["time"][0] = "bad"
        live.save(cache, FETCHED)
    result = read()
    assert result["mode"] == "replay" and result["fetched_at"] is None
    assert [day["date"] for day in result["days"]] == ["2024-04-29", "2024-04-30"]
    assert all(day["blocks"] and day["in_season"] for day in result["days"])


def test_cache_last_day_never_splices_in_a_historical_tomorrow(cache, monkeypatch):
    live.save(cache, FETCHED)
    monkeypatch.setattr(live, "now", lambda: datetime(2026, 12, 22, 23))
    result = read()
    assert result["mode"] == "forecast"
    assert [day["date"] for day in result["days"]] == ["2026-12-22"]


def test_weather_features_match_training_and_do_not_use_later_rain():
    from fireline.bulletin import weather_features
    hourly = risk.clean_weather("ooty")[0]
    series = hourly[hourly.time.dt.year == 2024]
    day = pd.Timestamp("2024-04-19")
    expected = risk.daily_weather(series).loc[day, risk.WEATHER_FEATURES].to_numpy()
    data = {key: series[key].to_numpy(copy=True) for key in live.LIMITS}
    offset = 24 * (day.dayofyear - 1)
    data["precipitation"][offset + 24:] = 100.
    actual = weather_features(data, offset, day)
    np.testing.assert_allclose(actual, expected, atol=1e-6)


def test_refresh_requests_enough_history_for_the_thirty_day_rain_feature(monkeypatch):
    import requests
    monkeypatch.delenv("FIRELINE_OFFLINE", raising=False)

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return params

    params = {}
    monkeypatch.setattr(requests, "get", lambda url, **kw: (params.update(kw["params"]), Response())[1])
    assert live.fetch([(11.4, 76.7)])["past_days"] >= 30


def test_benchmark_covers_both_modes_and_matches_the_document():
    from scripts.benchmark_bulletin import markdown
    root = Path(__file__).resolve().parents[1]
    results = json.loads((root / "data/results/bulletin_timing.json").read_text(encoding="utf-8"))
    assert results["forecast"]["dates"] == ["2026-12-20", "2026-12-21"]
    assert results["replay"]["dates"] == ["2024-04-29", "2024-04-30"]
    for mode in ("forecast", "replay"):
        assert results[mode]["median_ms"] == np.median(results[mode]["times_ms"])
    assert markdown(results) in (root / "docs/RISK_MODEL.md").read_text(encoding="utf-8")
