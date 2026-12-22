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

    adaption = pytest.importorskip("adaption")        # the hosted-model client is optional; without it this check is skipped
    monkeypatch.setattr(copilot, "_key", lambda: "test-key")
    monkeypatch.setattr(adaption, "Adaption", Fake)
    # Explicitly exercise the offline gate, then the fake client, regardless of the host environment.
    monkeypatch.setenv("FIRELINE_OFFLINE", "1")
    assert not client.post("/api/copilot", json={"prompt": prompt}).json()["ok"]
    monkeypatch.delenv("FIRELINE_OFFLINE")
    Fake.text = "Wind is 8.0 m/s from the east. The fire has burned 9999 ha."      # 9999 is not in the state
    bad = client.post("/api/copilot", json={"prompt": prompt}).json()
    assert bad["ok"] is False and bad["unsupported_numbers"] == ["9999"]
    Fake.text = "Wind is 8.0 m/s from the east."
    assert client.post("/api/copilot", json={"prompt": prompt, "language": "ta"}).json()["ok"] is True
    Fake.text = None                                                                # the connection drops
    off = client.post("/api/copilot", json={"prompt": prompt}).json()
    assert off["ok"] is False and "TimeoutError" in off["reason"]
    assert client.post("/api/copilot", json={"prompt": prompt, "language": "xx"}).json()["ok"] is False


# ---- a fire anywhere in the region -------------------------------------------------------------------------
from fireline import district  # noqa: E402

region = pytest.mark.skipif(not district.have(), reason="district store not fetched (scripts/fetch_district_data.py)")
GUDALUR = {"lat": 11.4762, "lon": 76.5052}


@region
def test_the_region_overview_is_what_the_locator_draws():
    d = client.get("/api/district").json()
    n = d["rows"] * d["cols"]
    assert client.get("/api/meta").json()["district"] is True
    assert all(len(d[k]) == n for k in ("elevation", "cover", "built", "main_road"))
    assert d["cell_km"] == 0.5 and d["sheet_cells"] == 12.8 and set(d["sites"]) == set(SITES)
    names = {t["name"] for t in d["towns"]}
    assert {"Ooty", "Coonoor", "Gudalur", "Kotagiri"} <= names
    for t in d["towns"]:
        assert 0 <= t["row"] < d["rows"] and 0 <= t["col"] < d["cols"]
    # The corners bracket the bounds, north at the top and west at the left.
    c, b = d["corners"], d["bounds"]
    assert c["nw"][0] > c["sw"][0] and c["ne"][1] > c["nw"][1]
    assert abs(max(c["nw"][0], c["ne"][0]) - b["lat_max"]) < 0.01 and abs(min(c["nw"][1], c["sw"][1]) - b["lon_min"]) < 0.01


@region
def test_a_sheet_anywhere_has_the_same_form_as_a_named_site_plus_roads_and_places():
    s = client.get("/api/sheet", params=GUDALUR).json()
    site = client.get("/api/site/ooty").json()
    for k in ("rows", "cols", "elevation", "cover", "density", "built", "burnable", "water", "stations"):
        assert k in s and (not isinstance(site[k], list) or len(s[k]) == len(site[k])), k
    assert s["site"] == "district" and len(s["road"]) == 4096 and set(s["road"]) <= {0, 1, 2, 3} and any(s["road"])
    assert any(p["name"] == "Gudalur" for p in s["places"])
    assert all(0 <= p["row"] < 64 and 0 <= p["col"] < 64 for p in s["places"])
    assert s["weather_site"] in SITES and 0 <= s["r0"] <= 790 - 64 and 0 <= s["c0"] <= 720 - 64
    # Two points on the same sheet give the same sheet.
    again = client.get("/api/sheet", params={"lat": GUDALUR["lat"] + 0.0002, "lon": GUDALUR["lon"]}).json()
    assert (again["r0"], again["c0"]) == (s["r0"], s["c0"]) and again["elevation"] == s["elevation"]
    assert client.get("/api/sheet", params={"lat": 12.5, "lon": 76.5}).status_code == 422


@region
def test_a_fire_marked_anywhere_is_planned_and_described_by_the_nearest_place():
    d = client.post("/api/run", json={**INCIDENT, **GUDALUR}).json()
    sc = d["scenario"]
    assert sc["site"] == "district" and "Gudalur" in sc["place_text"] and " km " in sc["place_text"]
    assert sc["weather_site_name"] in ("Masinagudi", "Ooty", "Coonoor", "Mukurthi") and sc["weather_km"] > 0
    assert len(sc["weather_start"]) == 10 and sc["weather_start"].isdigit()
    r, c = sc["ignition"]
    assert max(abs(r - sc["reported_cell"][0]), abs(c - sc["reported_cell"][1])) <= 30
    assert [x["key"] for x in d["runs"]] == ["none", "nearest", "mincut"]
    assert all(x["burn_step"][r * 64 + c] == 0 for x in d["runs"])
    assert d["runs"][2]["order"]["text"]
    # The same request gives the same answer, and a cell clicked on that sheet moves the fire there.
    assert client.post("/api/run", json={**INCIDENT, **GUDALUR}).json()["runs"][2]["burned_ha"] == d["runs"][2]["burned_ha"]
    moved = client.post("/api/run", json={**INCIDENT, **GUDALUR, "ignition_cell": [20, 40]}).json()["scenario"]
    assert moved["reported_cell"] == [20, 40] and max(abs(moved["ignition"][0] - 20), abs(moved["ignition"][1] - 40)) <= 30


@region
def test_a_point_outside_the_region_is_refused_in_plain_words():
    bad = client.post("/api/run", json={**INCIDENT, "lat": 12.5, "lon": 76.5})
    assert bad.status_code == 422 and "outside the region" in bad.json()["detail"] and "latitude" in bad.json()["detail"]
    # Only one of the two given: the named sheet is used, as before.
    assert client.post("/api/run", json={**INCIDENT, "lat": 11.5}).json()["scenario"]["site"] == INCIDENT.get("site", "masinagudi")
