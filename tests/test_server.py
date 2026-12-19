"""The local API returns what the interface draws, and what-if events reach the simulator."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from fireline import risklink  # noqa: E402
from fireline.realdata import SITES, have  # noqa: E402
from fireline.server import app  # noqa: E402

pytestmark = pytest.mark.skipif(not (all(have(s) for s in SITES) and risklink.have_risk_map()),
                                reason="run scripts/fetch_real_data.py and scripts/build_risk_model.py first")
client = TestClient(app)
BASE = {"site": "masinagudi", "condition": "worst_days", "seed": 5}


def test_meta_and_site_layers():
    meta = client.get("/api/meta").json()
    assert [s["id"] for s in meta["sites"]] == list(SITES) and meta["defaults"]["crews"] == 4
    site = client.get("/api/site/mukurthi").json()
    assert len(site["elevation"]) == site["rows"] * site["cols"] == 4096
    assert set(site["stations"]) == {"built", "risk", "even"} and len(site["risk_per_1000_days"]) == 4096
    assert client.get("/api/site/nowhere").status_code == 404


def test_run_gives_three_like_for_like_timelines():
    d = client.post("/api/run", json=BASE).json()
    runs = {r["key"]: r for r in d["runs"]}
    assert list(runs) == ["none", "nearest", "mincut"]
    for r in runs.values():
        n = len(r["burned_ha"])
        assert len(r["burn_step"]) == 4096 and len(r["track"]) == n and r["burned_ha"][0] == 1.0     # one cell alight
        assert all(b >= a for a, b in zip(r["burned_ha"], r["burned_ha"][1:]))                    # fire never un-burns
        assert r["burned_ha"][-1] == r["metrics"]["burned_ha"]
        assert sum(1 for b in r["burn_step"] if b >= 0) == round(r["metrics"]["burned_ha"])        # map matches the count
    assert runs["none"]["metrics"]["actions"] == 0 and not runs["none"]["briefings"]
    assert runs["mincut"]["metrics"]["final_ha"] < runs["nearest"]["metrics"]["final_ha"] < runs["none"]["metrics"]["final_ha"]
    # every dispatch passes the number check
    assert all(not b["unsupported_numbers"] for r in runs.values() for b in r["briefings"].values())
    # the same request gives the same answer
    assert client.post("/api/run", json=BASE).json()["runs"][2]["metrics"] == runs["mincut"]["metrics"]


def test_what_if_events_reach_the_simulator():
    plain = client.post("/api/run", json=BASE).json()
    hard = client.post("/api/run", json={**BASE, "wind_shift_hour": 2, "lose_crew_hour": 3, "second_fire_hour": 4,
                                         "second_fire_cell": [10, 10]}).json()
    kinds = [n["kind"] for n in hard["scenario"]["notes"]]
    assert kinds == ["wind", "unit", "fire"] and [n["step"] for n in hard["scenario"]["notes"]] == [12, 18, 24]
    assert hard["scenario"]["wind_from"][11] == plain["scenario"]["wind_from"][11]                 # unchanged before the turn
    assert abs((hard["scenario"]["wind_from"][12] - plain["scenario"]["wind_from"][12]) % 360 - 90) < 0.2
    none = hard["runs"][0]
    assert len(none["track"][0]) == 5 and len(none["track"][-1]) == 4                             # a crew was withdrawn
    fire = hard["scenario"]["notes"][2]["cell"]
    assert none["burn_step"][fire[0] * 64 + fire[1]] == 24                                        # the second fire started on time
    assert none["metrics"]["final_ha"] != plain["runs"][0]["metrics"]["final_ha"]


def test_bad_requests_are_refused():
    assert client.post("/api/run", json={"site": "atlantis"}).status_code == 422
    assert client.post("/api/run", json={**BASE, "crews": 99}).status_code == 422
    assert client.get("/api/region").status_code == 200


INCIDENT = {"site": "masinagudi", "condition": "dry_day", "seed": 5, "wind_speed": 8, "wind_from": 90,
            "dryness": "very_dry", "dispatch_min": 60}


def test_incident_uses_the_observed_weather_and_returns_an_order():
    d = client.post("/api/run", json=INCIDENT).json()
    sc = d["scenario"]
    assert sc["observed_weather"] and sc["dispatch_delay"] == 6
    assert set(sc["wind_speed"]) == {8.0} and set(sc["wind_from"]) == {90.0} and len(set(sc["moisture_shift"])) == 1
    assert sc["moisture_shift"][0] < client.post("/api/run", json={**INCIDENT, "dryness": "typical"}).json()["scenario"]["moisture_shift"][0]
    order = d["runs"][2]["order"]
    assert d["runs"][0]["order"] is None and d["runs"][1]["order"] is None            # only the planner gives orders
    assert order["step"] >= sc["dispatch_delay"] and not order["unsupported_numbers"]
    jobs = [j for u in order["units"] for j in u["jobs"]]
    assert len(jobs) > 0 and len(order["units"]) == 5
    assert sum(1 for j in jobs if j[2] == "line") <= order["line_cells"]              # jobs come from the plan
    for u in order["units"]:
        if u["jobs"]:
            assert u["first_cell"] == u["jobs"][0][:2] and u["start_min"] >= order["minute"] and u["travel_km"] >= 0
    assert order["prompt"].startswith("INCIDENT STATE") and str(order["minute"]) in order["text"]


def test_forecast_is_a_probability_that_only_grows_with_time():
    f = client.post("/api/run", json=INCIDENT).json()["forecast"]
    assert f["hours"] == [1, 2, 4, 8] and len(f["burn_chance_pct"]) == 4
    for a, b in zip(f["burn_chance_pct"], f["burn_chance_pct"][1:]):
        assert len(a) == 4096 and all(0 <= x <= y <= 100 for x, y in zip(a, b))        # later horizon, never less likely
    assert max(f["burn_chance_pct"][0]) == 100                                         # the burning cell itself
    s = f["settlement"]
    assert s["chance_within_pct"] == sorted(s["chance_within_pct"])


def test_a_marked_fire_starts_where_it_was_marked_or_is_refused():
    d = client.post("/api/run", json={**INCIDENT, "ignition_cell": [20, 40]}).json()
    r, c = d["scenario"]["ignition"]
    assert max(abs(r - 20), abs(c - 40)) <= 5 and d["scenario"]["reported_cell"] == [20, 40]
    assert d["runs"][0]["burn_step"][r * 64 + c] == 0
    station = d["scenario"]["station"]
    bad = client.post("/api/run", json={**INCIDENT, "ignition_cell": station})
    assert bad.status_code == 422 and "Mark the fire somewhere else" in bad.json()["detail"]
    assert client.post("/api/run", json={**INCIDENT, "dryness": "soggy"}).status_code == 422


def test_copilot_never_passes_an_unchecked_answer(monkeypatch):
    from fireline import copilot
    prompt = client.post("/api/run", json=INCIDENT).json()["runs"][2]["order"]["prompt"]
    # no key on the machine: a plain "no", and the page keeps the template text
    monkeypatch.setattr(copilot, "_key", lambda: None)
    assert client.post("/api/copilot", json={"prompt": prompt}).json() == {"ok": False, "reason": "no key on this machine"}

    class Fake:                                           # stands in for the hosted model
        text = ""

        def __init__(self, **kw):
            self.responses = self

        def create(self, **kw):
            if Fake.text is None:
                raise TimeoutError("offline")
            return type("R", (), {"output_text": Fake.text, "usage": type("U", (), {"cost": 0.0001})()})()

    import adaption
    monkeypatch.setattr(copilot, "_key", lambda: "test-key")
    monkeypatch.setattr(adaption, "Adaption", Fake)
    Fake.text = "Wind is 8.0 m/s from the east. The fire has burned 9999 ha."      # 9999 is not in the state
    bad = client.post("/api/copilot", json={"prompt": prompt}).json()
    assert bad["ok"] is False and bad["unsupported_numbers"] == ["9999"]
    Fake.text = "Wind is 8.0 m/s from the east."
    assert client.post("/api/copilot", json={"prompt": prompt, "language": "ta"}).json()["ok"] is True
    Fake.text = None                                                                # the connection drops
    off = client.post("/api/copilot", json={"prompt": prompt}).json()
    assert off["ok"] is False and "TimeoutError" in off["reason"]
    assert client.post("/api/copilot", json={"prompt": prompt, "language": "xx"}).json()["ok"] is False
