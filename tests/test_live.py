"""Today's forecast: a saved answer from the weather service is replayed; a bad answer, a damaged copy or no
connection never breaks anything, and the screen is told how old the weather is."""
import copy
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from fireline import live

SAVED = json.loads((Path(__file__).parent / "data" / "open_meteo_forecast.json").read_text(encoding="utf-8"))
PTS = [tuple(p) for p in SAVED["points"]]
RAW = SAVED["raw"]                                   # the service's answer on 20 Dec 2026, four points, 18 to 22 Dec
FETCHED = datetime(2026, 12, 20, 3, 47)
NOON = datetime(2026, 12, 20, 12, 30)


@pytest.fixture
def store(tmp_path, monkeypatch):
    """An empty place for the stored copy, and the four saved points in place of the region grid."""
    monkeypatch.setattr(live, "CACHE", tmp_path / "forecast.json")
    monkeypatch.setattr(live, "points", lambda: PTS)
    live._load.cache_clear()
    live._table.cache_clear()
    yield tmp_path / "forecast.json"
    live._load.cache_clear()
    live._table.cache_clear()


def test_a_saved_answer_is_accepted_and_reaches_the_simulator_unchanged(store):
    data = live.check(RAW, PTS)
    assert len(data["points"]) == 4 and len(data["time"]) == 120 and data["time"][0] == "2026-12-18T00:00"
    live.save(data, FETCHED)
    lat, lon = PTS[1]
    a = live.at(lat, lon, NOON)
    assert a["hour"] == "2026-12-20T12:00" and a["point"]["km"] < 0.1 and len(a["next"]) == 17
    i = RAW[1]["hourly"]["time"].index("2026-12-20T12:00")
    assert a["now"]["wind_speed"] == pytest.approx(RAW[1]["hourly"]["wind_speed_10m"][i], abs=0.06)
    assert a["now"]["humidity"] == round(RAW[1]["hourly"]["relative_humidity_2m"][i])
    assert 0.03 <= a["now"]["fuel_moisture"] <= 0.8
    w = live.weather(lat, lon, NOON, 97, reference_moisture=0.2)
    assert len(w.wind_speed) == len(w.wind_from) == len(w.moisture_shift) == 97
    assert w.wind_speed[0] == pytest.approx(RAW[1]["hourly"]["wind_speed_10m"][i], abs=0.01)
    assert w.wind_speed[6] == pytest.approx(RAW[1]["hourly"]["wind_speed_10m"][i + 1], abs=0.01)     # one hour on
    assert np.isfinite(w.wind_speed).all() and (w.wind_speed >= 0).all() and ((w.wind_from >= 0) & (w.wind_from < 360)).all()
    assert w.moisture_shift[0] == pytest.approx(a["now"]["fuel_moisture"] - 0.2, abs=0.001)
    assert np.ptp(w.wind_speed) > 0.3                 # it changes through the run; it is not one number held


def test_the_screen_is_told_fresh_from_old_from_ended(store):
    assert live.status(NOON) == {"have": False, "source": live.SOURCE, "fetched_at": None, "age_min": None, "stale": True,
                                 "usable": False, "covers_from": None, "covers_until": None, "points": 0}
    assert live.at(*PTS[0], NOON) is None
    live.save(live.check(RAW, PTS), FETCHED)
    s = live.status(datetime(2026, 12, 20, 4, 17))
    assert s["have"] and s["usable"] and s["age_min"] == 30 and not s["stale"] and s["covers_until"] == "2026-12-22T23:00"
    s = live.status(NOON)
    assert s["usable"] and s["age_min"] == 523 and s["stale"]                 # eight hours old: said so
    s = live.status(datetime(2026, 12, 25, 9, 0))
    assert s["have"] and not s["usable"]                                      # it ended; it is not used
    assert live.at(*PTS[0], datetime(2026, 12, 25, 9, 0)) is None
    with pytest.raises(live.NoForecast, match="does not cover 2026-12-25"):
        live.weather(*PTS[0], datetime(2026, 12, 25, 9, 0), 97, 0.2)


def _changed(change):
    raw = copy.deepcopy(RAW)
    change(raw)
    return raw


BAD = {
    "nothing": None,
    "text": "Service Unavailable",
    "empty list": [],
    "empty dict": {},
    "error": {"error": True, "reason": "Daily API request limit exceeded."},
    "too few points": RAW[:2],
    "no hourly": _changed(lambda r: r[2].pop("hourly")),
    "a variable gone": _changed(lambda r: r[0]["hourly"].pop("wind_direction_10m")),
    "short": _changed(lambda r: [h.update({k: v[:20] for k, v in h.items()}) for h in (p["hourly"] for p in r)]),
    "hours out of order": _changed(lambda r: r[1]["hourly"]["time"].reverse()),
    "an unreadable time": _changed(lambda r: r[1]["hourly"]["time"].__setitem__(5, "soon")),
    "different hours": _changed(lambda r: r[3]["hourly"].update(time=["2027" + t[4:] for t in r[3]["hourly"]["time"]])),
    "mostly missing": _changed(lambda r: r[0]["hourly"].update(relative_humidity_2m=[None] * 60 + r[0]["hourly"]["relative_humidity_2m"][60:])),
    "impossible wind": _changed(lambda r: r[0]["hourly"]["wind_speed_10m"].__setitem__(7, 500.0)),
    "negative humidity": _changed(lambda r: r[0]["hourly"]["relative_humidity_2m"].__setitem__(7, -4)),
    "not a number": _changed(lambda r: r[0]["hourly"]["temperature_2m"].__setitem__(7, "warm")),
}


@pytest.mark.parametrize("name", list(BAD))
def test_a_bad_answer_is_refused_with_a_reason_and_the_copy_stays(store, monkeypatch, name):
    with pytest.raises(live.BadForecast) as e:
        live.check(BAD[name], PTS)
    assert len(str(e.value)) > 10
    live.save(live.check(RAW, PTS), FETCHED)
    monkeypatch.setattr(live, "fetch", lambda pts, timeout=10.0: BAD[name])
    r = live.refresh()
    assert r["ok"] is False and "could not use" in r["reason"]
    assert live.load()["fetched_at"] == "2026-12-20T03:47:00"                 # the good copy is still there


def test_a_short_gap_is_bridged_and_missing_rain_counts_as_none(store):
    def gap(r):
        r[0]["hourly"]["wind_speed_10m"][10] = None
        r[0]["hourly"]["wind_speed_10m"][11] = None
        r[0]["hourly"]["precipitation"][30] = None
    data = live.check(_changed(gap), PTS)
    speed = data["points"][0]["wind_speed_10m"]
    assert speed[10] == pytest.approx(RAW[0]["hourly"]["wind_speed_10m"][9], abs=0.01)
    assert speed[11] == pytest.approx(RAW[0]["hourly"]["wind_speed_10m"][12], abs=0.01)
    assert data["points"][0]["precipitation"][30] == 0.0


def test_with_no_connection_the_stored_copy_is_used_and_nothing_is_raised(store, monkeypatch):
    def down(pts, timeout=10.0):
        raise ConnectionError("cable pulled")
    monkeypatch.setattr(live, "fetch", down)
    assert live.refresh() == {"ok": False, "reason": "No connection to the weather service."}
    assert live.status(NOON)["have"] is False                                 # nothing stored yet: said so, no crash
    live.save(live.check(RAW, PTS), FETCHED)
    assert live.refresh()["ok"] is False
    assert live.status(NOON)["usable"] and live.at(*PTS[0], NOON)["hour"] == "2026-12-20T12:00"
    monkeypatch.setattr(live, "fetch", lambda pts, timeout=10.0: RAW)       # the connection is back
    assert live.refresh() == {"ok": True, "reason": None}
    assert live.load()["fetched_at"] != "2026-12-20T03:47:00"


def test_the_offline_switch_stops_every_attempt(monkeypatch):
    monkeypatch.setenv("FIRELINE_OFFLINE", "1")
    with pytest.raises(ConnectionError, match="offline"):
        live.fetch(PTS)


@pytest.mark.parametrize("damage", ["{not json", "[]", json.dumps({"fetched_at": "2026-12-20T03:47:00", "time": [], "points": []}),
                                    json.dumps({"fetched_at": "never", "time": ["x"] * 60, "points": [{}]})])
def test_a_damaged_copy_is_the_same_as_no_copy(store, damage):
    store.write_text(damage, encoding="utf-8")
    assert live.load() is None and live.status(NOON)["have"] is False and live.at(*PTS[0], NOON) is None
    with pytest.raises(live.NoForecast, match="No forecast is stored"):
        live.weather(*PTS[0], NOON, 97, 0.2)


# ---- through the local API ---------------------------------------------------------------------------------
pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from fireline import risklink  # noqa: E402
from fireline.realdata import SITES, have  # noqa: E402

api = pytest.mark.skipif(not (all(have(s) for s in SITES) and risklink.have_risk_map()),
                         reason="run scripts/fetch_real_data.py and scripts/build_risk_model.py first")
RUN = {"site": "ooty", "condition": "dry_day", "seed": 5, "forecast_start": "2026-12-20T14:00"}


@pytest.fixture
def client(store, monkeypatch):
    from fireline.server import app
    monkeypatch.setattr(live, "now", lambda: NOON)
    return TestClient(app)


@api
def test_the_api_reports_the_forecast_and_never_goes_online_to_do_it(client, monkeypatch):
    def down(pts, timeout=10.0):
        raise AssertionError("reading the status must not fetch")
    monkeypatch.setattr(live, "fetch", down)
    s = client.get("/api/live").json()
    assert s["have"] is False and s["at"] is None and s["detections"]["have"] is False
    live.save(live.check(RAW, PTS), FETCHED)
    s = client.get("/api/live", params={"lat": PTS[2][0], "lon": PTS[2][1]}).json()
    assert s["usable"] and s["stale"] and s["at"]["hour"] == "2026-12-20T12:00" and s["at"]["point"]["km"] < 0.1


@api
def test_a_failed_refresh_through_the_api_says_why_and_keeps_working(client, monkeypatch):
    live.save(live.check(RAW, PTS), FETCHED)
    monkeypatch.setattr(live, "fetch", lambda pts, timeout=10.0: (_ for _ in ()).throw(TimeoutError("slow")))
    r = client.post("/api/live/refresh").json()
    assert r["refreshed"] is False and r["reason"] == "No connection to the weather service." and r["usable"]
    monkeypatch.setattr(live, "fetch", lambda pts, timeout=10.0: RAW)
    r = client.post("/api/live/refresh").json()
    assert r["refreshed"] is True and r["reason"] is None and r["age_min"] == 0


@api
def test_a_fire_is_planned_on_the_forecast_hour_by_hour(client):
    live.save(live.check(RAW, PTS), FETCHED)
    d = client.post("/api/run", json=RUN).json()
    sc = d["scenario"]
    assert sc["weather_source"] == "forecast" and sc["observed_weather"] is False and sc["dryness_text"] is None
    f = sc["forecast"]
    assert f["start"] == "2026-12-20T14:00" and f["fetched_at"] == "2026-12-20T03:47:00"
    assert ("wetter than on" in f["dryness_text"] or "drier than on" in f["dryness_text"]) and "afternoons" in f["dryness_text"]
    assert sc["wind_speed"][0] == pytest.approx(f["now"]["wind_speed"], abs=0.06) and len(set(sc["wind_speed"])) > 10
    assert [x["key"] for x in d["runs"]] == ["none", "nearest", "mincut"]
    assert client.post("/api/run", json=RUN).json()["runs"][0]["burned_ha"] == d["runs"][0]["burned_ha"]
    # A typed wind is ignored when the forecast is asked for, and the forecast is not used when it is not.
    typed = client.post("/api/run", json={**RUN, "wind_speed": 12, "wind_from": 90}).json()["scenario"]
    assert typed["weather_source"] == "forecast" and typed["wind_speed"] == sc["wind_speed"]
    plain = client.post("/api/run", json={**RUN, "forecast_start": None, "wind_speed": 12, "wind_from": 90}).json()["scenario"]
    assert plain["weather_source"] == "observed" and plain["forecast"] is None and set(plain["wind_speed"]) == {12.0}


@api
def test_asking_for_a_forecast_that_is_not_there_is_refused_in_plain_words(client):
    r = client.post("/api/run", json=RUN)
    assert r.status_code == 422 and "No forecast is stored" in r.json()["detail"] and "Type the wind" in r.json()["detail"]
    live.save(live.check(RAW, PTS), FETCHED)
    r = client.post("/api/run", json={**RUN, "forecast_start": "2027-03-01T14:00"})
    assert r.status_code == 422 and "does not cover 2027-03-01" in r.json()["detail"]
    assert client.post("/api/run", json={**RUN, "forecast_start": "this afternoon"}).status_code == 422
