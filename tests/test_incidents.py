"""The record of incidents: rows are only ever added, units are not shared between open fires, and the plan can
be re-made from the record alone."""
import json
import sqlite3
from pathlib import Path

import numpy as np
import pytest

from fireline import incidents
from fireline.env import CREW, FirelineEnv, Order, Scenario
from fireline.landscape import Weather, flat_landscape

REQ = {"site": "masinagudi", "condition": "dry_day", "seed": 5}
OPENED = {"ignition": [30, 30], "wind_speed": [5.0], "wind_from": [90.0], "moisture_shift": [0.0]}


@pytest.fixture
def store(tmp_path):
    s = incidents.Store(tmp_path / "record.sqlite")
    assert s.seed_example_roster() == len(incidents.EXAMPLE_ROSTER)
    return s


# ---- the store ---------------------------------------------------------------------------------------------
def test_the_database_itself_refuses_to_change_or_remove_a_row(store):
    iid = store.open_incident("Test fire", REQ, [1, 2], OPENED)
    store.add_event(iid, "note", 10, {"text": "smoke seen from the road"})
    store.add_order(iid, 1, 0, {"units": []}, [])
    store.retire_unit(5)
    before = store.incident(iid), store.roster(include_retired=True)
    for sql in ("UPDATE events SET at_min = 0", "DELETE FROM events", "UPDATE incidents SET name = 'x'", "DELETE FROM incidents",
                "UPDATE units SET name = 'x'", "DELETE FROM units", "UPDATE incident_units SET slot = 9", "DELETE FROM incident_units",
                "UPDATE orders SET at_min = 1", "DELETE FROM orders", "UPDATE unit_retired SET at = 'x'", "DELETE FROM unit_retired"):
        db = sqlite3.connect(store.path)                       # any program at all, not only this one
        try:
            with pytest.raises(sqlite3.DatabaseError, match="append-only"):
                db.execute(sql)
        finally:
            db.rollback()
            db.close()
    assert (store.incident(iid), store.roster(include_retired=True)) == before


def test_the_example_roster_is_added_once_and_is_marked_as_an_example(store):
    assert store.seed_example_roster() == 0
    units = store.roster()
    assert len(units) == 8 and all(u["example"] and u["incident_id"] is None for u in units)
    assert sum(u["kind"] == "heli" for u in units) == 1
    new = store.add_unit("Naduvattam crew", "crew", "Naduvattam", 11.48, 76.55)
    assert [u for u in store.roster() if u["id"] == new][0]["example"] is False
    with pytest.raises(incidents.Refused, match="already a unit called"):
        store.add_unit("Naduvattam crew", "crew", "Naduvattam", 11.48, 76.55)
    with pytest.raises(incidents.Refused, match="ground crew or a helicopter"):
        store.add_unit("Tanker", "tanker", "Ooty", 11.4, 76.7)
    store.retire_unit(new)
    assert new not in [u["id"] for u in store.roster()] and new in [u["id"] for u in store.roster(include_retired=True)]
    with pytest.raises(incidents.Refused, match="already been taken off"):
        store.retire_unit(new)
    store.add_unit("Naduvattam crew", "crew", "Naduvattam", 11.48, 76.55)          # the name is free again


def test_a_unit_serves_one_open_incident_at_a_time_and_is_free_when_it_closes(store):
    a = store.open_incident("Fire A", REQ, [1, 2], OPENED)
    assert {u["id"]: u["incident_id"] for u in store.roster()}[1] == a
    with pytest.raises(incidents.Refused, match="Ooty crew 1 is already committed to incident 1"):
        store.open_incident("Fire B", REQ, [3, 1], OPENED)
    assert [i["name"] for i in store.incidents()] == ["Fire A"]                    # the refused one left nothing behind
    with pytest.raises(incidents.Refused, match="Close that incident first"):
        store.retire_unit(2)
    with pytest.raises(incidents.Refused, match="named twice"):
        store.open_incident("Fire B", REQ, [3, 3], OPENED)
    with pytest.raises(incidents.Refused, match="not on the roster"):
        store.open_incident("Fire B", REQ, [99], OPENED)
    b = store.open_incident("Fire B", REQ, [3], OPENED)
    store.add_event(a, "closed", 200, {"text": "out"})
    free = {u["id"]: u["incident_id"] for u in store.roster()}
    assert free[1] is None and free[2] is None and free[3] == b
    c = store.open_incident("Fire C", REQ, [1], OPENED)                            # the same unit, on a later fire
    assert {u["id"]: u["incident_id"] for u in store.roster()}[1] == c


def test_two_open_incidents_do_not_mix(store):
    a = store.open_incident("Fire A", REQ, [1, 2], OPENED)
    b = store.open_incident("Fire B", {**REQ, "site": "ooty"}, [3], OPENED)
    store.add_event(a, "wind", 60, {"speed": 9, "from": 180})
    store.add_event(b, "note", 20, {"text": "only B"})
    store.add_order(a, 1, 60, {"units": [{"name": "Ooty crew 1"}]}, [])
    A, B = store.incident(a), store.incident(b)
    assert [e["kind"] for e in A["events"]] == ["opened", "wind"] and [e["kind"] for e in B["events"]] == ["opened", "note"]
    assert len(A["orders"]) == 1 and B["orders"] == [] and A["at_min"] == 60 and B["at_min"] == 20
    assert [u["name"] for u in B["units"]] == ["Coonoor crew"] and B["request"]["site"] == "ooty"


@pytest.mark.parametrize("kind, at_min, payload, why", [
    ("wind", 30, {"speed": 9, "from": 180}, "cannot be entered before"),
    ("wind", 70, {"speed": 99, "from": 180}, "wind speed must be between 0 and 25"),
    ("wind", 70, {"speed": 9}, "wind direction is missing"),
    ("wind", 70, {"speed": "strong", "from": 180}, "not a number"),
    ("unit_delayed", 70, {"slot": 7, "minutes": 30}, "not on this incident"),
    ("unit_delayed", 70, {"minutes": 30}, "Say which unit"),
    ("unit_delayed", 70, {"slot": 0, "minutes": 5}, "between 10 and 600"),
    ("unit_lost", 70, {"slot": 1}, "already been withdrawn"),
    ("fire_seen", 70, {"cell": [70, 3]}, "Mark on the map"),
    ("fire_seen", 70, {}, "Mark on the map"),
    ("line_finished", 70, {"cells": []}, "Mark"),
    ("line_finished", 70, {"cells": [[4, 2], [4, 4]]}, "touch"),
    ("line_finished", 70, {"cells": [[4, 2], [4, 2]]}, "twice"),
    ("line_finished", 70, {"cells": [[4, 64]]}, "map"),
    ("unit_joined", 70, {"unit_id": 1}, "already committed"),
    ("unit_joined", 70, {"unit_id": 999}, "not on the roster"),
    ("note", 70, {"text": "   "}, "note is empty"),
    ("explosion", 70, {}, "not known"),
    ("note", 2000, {"text": "late"}, "planned over 16 hours"),
])
def test_a_report_that_does_not_fit_the_record_is_refused_with_the_reason(store, kind, at_min, payload, why):
    iid = store.open_incident("Fire A", REQ, [1, 2], OPENED)
    store.add_event(iid, "unit_lost", 50, {"slot": 1})
    before = store.incident(iid)
    with pytest.raises(incidents.Refused, match=why):
        store.add_event(iid, kind, at_min, payload)
    assert store.incident(iid) == before                                           # and nothing was written


def test_a_closed_incident_takes_nothing_more_and_the_file_keeps_everything(store):
    iid = store.open_incident("Fire A", REQ, [1, 2], OPENED)
    store.add_event(iid, "wind", 60, {"speed": 9, "from": 180, "text": "radio from crew 1"})
    store.add_event(iid, "unit_delayed", 60, {"slot": 0, "minutes": 40})
    store.add_event(iid, "closed", 300, {"text": "contained"})
    with pytest.raises(incidents.Refused, match="closed"):
        store.add_event(iid, "note", 310, {"text": "after the fact"})
    with pytest.raises(incidents.Refused, match="no such incident"):
        store.incident(99)
    again = incidents.Store(store.path)                                            # the program is closed and opened again
    assert again.incident(iid) == store.incident(iid) and again.seed_example_roster() == 0
    inc = again.incident(iid)
    assert inc["closed"] and inc["closed_at_min"] == 300 and inc["events"][1]["payload"] == {"speed": 9.0, "from": 180.0, "text": "radio from crew 1"}
    assert again.incidents()[0]["updates"] == 2


# ---- the engine: a unit that is delayed, or still on its way -------------------------------------------------
class GoEast:
    name = "go east"

    def reset(self, env):
        pass

    def act(self, env):
        return {u.uid: Order((u.pos[0], 60), False) for u in env.units}


def _positions(hold: int):
    land = flat_landscape()
    sc = Scenario("t", land, Weather.constant(40, 0.0, 0.0), [(5, 5)], [(CREW, (40, 10)), (CREW, (50, 10))], steps=12)
    env = FirelineEnv(sc)
    if hold:
        env.hold(0, hold)
    pol = GoEast()
    out = [[u.pos for u in env.units]]
    for _ in range(10):
        env.step(pol.act(env))
        out.append([u.pos for u in env.units])
    return out, env


def test_a_held_unit_stays_put_for_exactly_that_long_and_the_others_carry_on():
    free, _ = _positions(0)
    held, env = _positions(4)
    assert [p[0] for p in held[:5]] == [(40, 10)] * 5                              # four steps without moving
    assert held[5][0] != (40, 10)                                                   # then it sets out
    assert [p[0] for p in held[5:]] == [p[0] for p in free[1:7]]                    # and travels as it would have, four steps late
    assert [p[1] for p in held] == [p[1] for p in free]                             # the other unit is not affected
    assert env.units[0].held == 0 and env.units[0].load == CREW.capacity


def test_reports_from_outside_reach_the_engine():
    _, env = _positions(0)
    env.apply("hold_unit", (1, 3))
    assert env.units[1].held == 3 and env.units[1].cooldown >= 3                    # the planners read the cooldown
    env.apply("lose_unit", 0)
    assert [u.uid for u in env.units] == [1]
    assert not env.sim.burned[30, 30]
    env.apply("ignite", (30, 30))
    assert env.sim.burned[30, 30]


# ---- through the local API: the plan re-made from the record --------------------------------------------------
pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from fireline import district, live, risklink  # noqa: E402
from fireline.realdata import SITES, have  # noqa: E402

api = pytest.mark.skipif(not (all(have(s) for s in SITES) and risklink.have_risk_map() and district.have()),
                         reason="run scripts/fetch_real_data.py, build_risk_model.py and fetch_district_data.py first")
FIRE = {"site": "masinagudi", "condition": "dry_day", "seed": 5, "wind_speed": 7, "wind_from": 90, "dryness": "dry",
        "dispatch_min": 30}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    from fireline import server
    s = incidents.Store(tmp_path / "record.sqlite")
    s.seed_example_roster()
    monkeypatch.setattr(server, "_STORE", s)
    server._VIEWS.clear()
    yield TestClient(server.app), s, server
    server._VIEWS.clear()


def _ids(client, *names):
    by = {u["name"]: u["id"] for u in client.get("/api/roster").json()["units"]}
    return [by[n] for n in names]


def test_reinforcements_can_join_after_the_last_unit_was_withdrawn(desk):
    _, _, server = desk
    sc = Scenario("handover", flat_landscape(), Weather.constant(40, 0.0, 0.0), [(5, 5)],
                  [(CREW, (40, 10)), (CREW, (50, 10))], steps=6)
    updates = [(1, "lose_unit", 0), (4, "join_unit", (1, 0))]
    run = server.run_strategy(sc, "mincut", updates, [0, 1, 4])
    assert [[u["uid"] for u in order["units"]] for order in run["orders"]] == [[0], [], [1]]
    assert run["track"][2] == [] and run["track"][4][0][0] == 1


@api
def test_finished_line_survives_replay_and_never_extinguishes_a_burning_cell(desk):
    client, store, server = desk
    opened = client.post("/api/incidents", json={"request": FIRE, "unit_ids": _ids(client, "Masinagudi crew")}).json()
    iid = opened["incident"]["id"]
    url = f"/api/incidents/{iid}"
    land = server.incident_scenario(store.incident(iid))[0].land
    fire = opened["plan"]["scenario"]["ignition"]
    water = np.argwhere(~land.burnable)[0].tolist()
    for bad in (fire, water):
        result = client.post(url + "/reports", json={"kind": "line_finished", "at_min": 10, "cells": [bad]})
        assert result.status_code == 422
    assert len(store.incident(iid)["events"]) == 1
    # A connected pair away from ignition. At 10 minutes no response has dispatched yet.
    r, c = next((r, c) for r in range(64) for c in range(62)
                if abs(r - fire[0]) > 10 and land.burnable[r, c:c + 2].all())
    cells = [[r, c], [r, c + 1]]
    report = {"kind": "line_finished", "at_min": 10, "cells": cells, "text": "western track"}
    result = client.post(url + "/reports", json=report)
    assert result.status_code == 200, result.text[:150]
    v = result.json()
    inc = v["incident"]
    assert len(inc["orders"]) == 2 and inc["orders"][0] == opened["incident"]["orders"][0]
    assert inc["events"][-1]["kind"] == "line_finished" and inc["events"][-1]["payload"]["cells"] == cells
    assert inc["orders"][-1]["event_id"] == inc["events"][-1]["id"]
    for run in v["plan"]["runs"]:
        assert run["line_step"][64*r + c:64*r + c + 2] == [1, 1]
    assert v["plan"]["runs"][0]["metrics"]["actions"] == 0
    assert client.post(url + "/reports", json=report).status_code == 422
    server._VIEWS.clear()
    assert incidents.Store(store.path).incident(iid)["events"] == inc["events"]
    assert client.get(url).json()["plan"]["runs"][2]["line_step"] == v["plan"]["runs"][2]["line_step"]
    assert "200 m of line" in client.get(url + "/report").text


@api
def test_joining_unit_is_reserved_only_once_and_absent_from_earlier_steps(desk):
    client, store, server = desk
    local, other = _ids(client, "Masinagudi crew", "Ooty crew 1")
    opened = client.post("/api/incidents", json={"request": FIRE, "unit_ids": [local]}).json()
    iid = opened["incident"]["id"]
    url = f"/api/incidents/{iid}"
    report = {"kind": "unit_joined", "at_min": 50, "unit_id": other}
    result = client.post(url + "/reports", json=report)
    assert result.status_code == 200, result.text[:150]
    view = result.json()
    inc = view["incident"]
    assert inc["orders"][0] == opened["incident"]["orders"][0]
    assert inc["events"][-1]["kind"] == "unit_joined"
    assert inc["events"][-1]["payload"] == {"slot": 1, "unit_id": other}
    assert inc["orders"][-1]["body"]["units"][1]["name"] == "Ooty crew 1"
    assert view["plan"]["roster"][1]["free_at_min"] > 50
    for run in view["plan"]["runs"]:
        assert all(len(frame) == 1 for frame in run["track"][:5])
        assert run["track"][5][1][0] == 1
    assert client.post(url + "/reports", json=report).status_code == 422
    assert len(store.incident(iid)["events"]) == 2
    with pytest.raises(incidents.Refused, match="already committed"):
        store.open_incident("Other", REQ, [other], OPENED)
    server._VIEWS.clear()
    assert client.get(url).json()["plan"]["runs"][2]["track"] == view["plan"]["runs"][2]["track"]
    page = client.get(url + "/report").text
    assert "Ooty crew 1 joined" in page and "opened with 1 unit." in page
    store.add_event(iid, "closed", 90, {})
    assert all(u["incident_id"] is None for u in store.roster())


@api
def test_opening_an_incident_commits_the_units_and_issues_the_first_order_by_name(desk):
    client, store, _ = desk
    r = client.post("/api/incidents", json={"request": FIRE, "unit_ids": _ids(client, "Masinagudi crew", "Ooty crew 1", "Helicopter 1")})
    assert r.status_code == 200
    v = r.json()
    inc, plan = v["incident"], v["plan"]
    assert inc["name"] == "Masinagudi fire" and not inc["closed"] and [e["kind"] for e in inc["events"]] == ["opened"]
    assert len(inc["orders"]) == 1 and inc["orders"][0]["changes"] == {"lines": [], "first": True}
    order = inc["orders"][0]["body"]
    assert [u["name"] for u in order["units"]] == ["Masinagudi crew", "Ooty crew 1", "Helicopter 1"]
    assert "Crew 1" not in order["text"] and order["expect"]["nobody_acts_ha"] >= order["expect"]["final_ha"]
    assert [x["key"] for x in plan["runs"]] == ["none", "nearest", "mincut"] and plan["scenario"]["unit_names"]["0"] == "Masinagudi crew"
    by = {u["name"]: u for u in plan["roster"]}
    assert "on its way, arrives at" in by["Ooty crew 1"]["status"] and by["Ooty crew 1"]["free_at_min"] > 30   # 17 km of hill road away
    assert "on its way" not in by["Masinagudi crew"]["status"]                                         # already on the sheet
    assert "still on the way" in order["text"] and "out of action" not in order["text"]                # the briefing says so too
    assert all(0 <= u["cell"][0] < 64 and 0 <= u["cell"][1] < 64 for u in plan["roster"])
    # The crew from Ooty does not move until it has arrived; the local crew does.
    track = plan["runs"][2]["track"]
    arrive = int(by["Ooty crew 1"]["free_at_min"] // 10)
    assert len({tuple(t[1][1:3]) for t in track[:arrive]}) == 1
    assert {u["name"]: u["incident_id"] for u in client.get("/api/roster").json()["units"]}["Masinagudi crew"] == inc["id"]
    assert client.get("/api/incidents").json()["incidents"][0]["orders"] == 1


@api
def test_a_report_re_makes_the_order_and_records_what_changed(desk):
    client, store, _ = desk
    iid = client.post("/api/incidents", json={"request": FIRE, "unit_ids": _ids(client, "Masinagudi crew", "Ooty crew 1", "Gudalur crew", "Helicopter 1")}).json()["incident"]["id"]
    url = f"/api/incidents/{iid}/reports"
    v = client.post(url, json={"kind": "wind", "at_min": 80, "speed": 10, "wind_from": 0, "text": "wind has swung to the north"}).json()
    assert len(v["incident"]["orders"]) == 2
    second = v["incident"]["orders"][1]
    assert second["at_min"] == 80 and second["changes"]["first"] is False and second["changes"]["lines"]
    assert v["plan"]["scenario"]["wind_from"][7] == 90.0 and v["plan"]["scenario"]["wind_from"][8] == 0.0      # from 80 minutes on
    assert any(n["kind"] == "wind" and "north" in n["text"] for n in v["plan"]["scenario"]["notes"])
    # A note is kept and changes no order.
    v = client.post(url, json={"kind": "note", "at_min": 90, "text": "power line down on the road"}).json()
    assert len(v["incident"]["orders"]) == 2 and v["incident"]["events"][-1]["payload"]["text"] == "power line down on the road"
    # A unit withdrawn is gone from the next order and from the map.
    v = client.post(url, json={"kind": "unit_lost", "at_min": 100, "slot": 0}).json()
    third = v["incident"]["orders"][2]
    assert "Masinagudi crew" not in [u["name"] for u in third["body"]["units"]]
    assert "Masinagudi crew is no longer on this incident." in third["changes"]["lines"]
    assert all(t[0] != 0 for t in v["plan"]["runs"][2]["track"][12])
    assert {u["name"]: u["status"] for u in v["plan"]["roster"]}["Masinagudi crew"] == "withdrawn"
    # What does not fit is refused in plain words, and adds nothing.
    for bad, why in (({"kind": "wind", "at_min": 40, "speed": 5, "wind_from": 0}, "cannot be entered before"),
                     ({"kind": "unit_lost", "at_min": 110, "slot": 0}, "already been withdrawn"),
                     ({"kind": "closed", "at_min": 110}, "close action")):
        r = client.post(url, json=bad)
        assert r.status_code == 422 and why in r.json()["detail"]
    water = client.get("/api/site/masinagudi").json()["burnable"].index(0)
    r = client.post(url, json={"kind": "fire_seen", "at_min": 110, "cell": [water // 64, water % 64]})
    assert r.status_code == 422 and "can burn" in r.json()["detail"]
    assert len(store.incident(iid)["events"]) == 4


@api
def test_a_delayed_unit_stands_still_for_the_delay(desk):
    client, _, _ = desk
    iid = client.post("/api/incidents", json={"request": FIRE, "unit_ids": _ids(client, "Masinagudi crew", "Helicopter 1")}).json()["incident"]["id"]
    v = client.post(f"/api/incidents/{iid}/reports", json={"kind": "unit_delayed", "at_min": 60, "slot": 0, "minutes": 60}).json()
    track = v["plan"]["runs"][2]["track"]
    spots = {tuple(next(t for t in step if t[0] == 0)[1:3]) for step in track[6:12]}
    assert len(spots) == 1
    assert {u["name"]: u["status"] for u in v["plan"]["roster"]}["Masinagudi crew"] == "delayed, free at 2 h 00 min"
    assert any("Masinagudi crew is delayed by 60 minutes" in n["text"] for n in v["plan"]["scenario"]["notes"])


@api
def test_the_record_alone_gives_the_same_plan_after_a_restart_and_two_fires_stay_apart(desk, monkeypatch):
    client, store, server = desk
    a = client.post("/api/incidents", json={"request": FIRE, "unit_ids": _ids(client, "Masinagudi crew", "Helicopter 1")}).json()["incident"]["id"]
    b = client.post("/api/incidents", json={"name": "Second fire", "request": {**FIRE, "site": "coonoor"}, "unit_ids": _ids(client, "Coonoor crew")}).json()["incident"]["id"]
    r = client.post("/api/incidents", json={"request": FIRE, "unit_ids": _ids(client, "Coonoor crew")})
    assert r.status_code == 422 and "already committed" in r.json()["detail"]
    client.post(f"/api/incidents/{a}/reports", json={"kind": "wind", "at_min": 60, "speed": 9, "wind_from": 180})
    A, B = client.get(f"/api/incidents/{a}").json(), client.get(f"/api/incidents/{b}").json()
    assert len(A["incident"]["orders"]) == 2 and len(B["incident"]["orders"]) == 1 and B["incident"]["name"] == "Second fire"
    assert B["plan"]["scenario"]["site_name"] == "Coonoor" and [u["name"] for u in B["plan"]["roster"]] == ["Coonoor crew"]
    # Close the program and open it again: a new store on the same file, nothing cached.
    monkeypatch.setattr(server, "_STORE", incidents.Store(store.path))
    server._VIEWS.clear()
    again = client.get(f"/api/incidents/{a}").json()
    assert again["incident"] == A["incident"]
    assert again["plan"]["runs"][2]["burned_ha"] == A["plan"]["runs"][2]["burned_ha"]
    assert again["plan"]["runs"][2]["track"] == A["plan"]["runs"][2]["track"]
    # Closing frees the units and keeps the record readable.
    done = client.post(f"/api/incidents/{a}/close", json={"at_min": 240, "text": "contained"}).json()
    assert done["incident"]["closed"] and done["plan"]["runs"][2]["burned_ha"] == A["plan"]["runs"][2]["burned_ha"]
    assert client.post(f"/api/incidents/{a}/reports", json={"kind": "note", "at_min": 250, "text": "x"}).status_code == 422
    free = {u["name"]: u["incident_id"] for u in client.get("/api/roster").json()["units"]}
    assert free["Masinagudi crew"] is None and free["Coonoor crew"] == b
    assert client.get("/api/incidents/99").status_code == 404


@api
def test_an_incident_opened_on_a_forecast_keeps_that_weather_when_the_forecast_is_gone(desk, tmp_path, monkeypatch):
    from datetime import datetime
    client, _, server = desk
    saved = json.loads((Path(__file__).parent / "data" / "open_meteo_forecast.json").read_text(encoding="utf-8"))
    pts = [tuple(p) for p in saved["points"]]
    monkeypatch.setattr(live, "CACHE", tmp_path / "forecast.json")
    monkeypatch.setattr(live, "points", lambda: pts)
    live._load.cache_clear()
    live._table.cache_clear()
    live.save(live.check(saved["raw"], pts), datetime(2026, 12, 20, 3, 47))
    q = {"site": "masinagudi", "condition": "dry_day", "seed": 5, "forecast_start": "2026-12-20T14:00", "dispatch_min": 30}
    v = client.post("/api/incidents", json={"request": q, "unit_ids": _ids(client, "Masinagudi crew")}).json()
    assert v["plan"]["scenario"]["weather_source"] == "forecast" and v["plan"]["scenario"]["forecast"]["start"] == "2026-12-20T14:00"
    (tmp_path / "forecast.json").unlink()                                          # the stored forecast is lost
    live._load.cache_clear()
    server._VIEWS.clear()
    again = client.get(f"/api/incidents/{v['incident']['id']}").json()
    assert again["plan"]["scenario"]["wind_speed"] == v["plan"]["scenario"]["wind_speed"]
    assert again["plan"]["runs"][0]["burned_ha"] == v["plan"]["runs"][0]["burned_ha"]
    live._load.cache_clear()
    live._table.cache_clear()


@api
def test_the_roster_can_be_changed_through_the_api(desk):
    client, _, _ = desk
    r = client.post("/api/roster", json={"name": "Naduvattam crew", "kind": "crew", "lat": 11.48, "lon": 76.55}).json()
    new = [u for u in r["units"] if u["name"] == "Naduvattam crew"][0]
    assert new["example"] is False and new["home_name"] and r["example"] is True and "30 km/h" in r["assumptions"]
    assert client.post("/api/roster", json={"name": "Far crew", "kind": "crew", "lat": 13.0, "lon": 76.55}).status_code == 422
    assert client.post("/api/roster", json={"name": "Naduvattam crew", "kind": "crew", "lat": 11.48, "lon": 76.55}).status_code == 422
    gone = client.post(f"/api/roster/{new['id']}/retire").json()
    assert "Naduvattam crew" not in [u["name"] for u in gone["units"]]
    assert client.post("/api/roster/999/retire").status_code == 404


@api
def test_an_order_leaves_the_desk_as_text_pdf_and_map_lines_and_the_incident_as_a_report(desk):
    import xml.etree.ElementTree as ET
    client, _, _ = desk
    q = {**FIRE, "lat": 11.36, "lon": 76.77, "dispatch_min": 30}
    iid = client.post("/api/incidents", json={"request": q, "unit_ids": _ids(client, "Coonoor crew", "Ooty crew 1", "Helicopter 1")}).json()["incident"]["id"]
    client.post(f"/api/incidents/{iid}/reports", json={"kind": "wind", "at_min": 60, "speed": 9, "wind_from": 180, "text": "radio from Coonoor crew"})
    base = f"/api/incidents/{iid}"
    text = client.get(f"{base}/order.txt").text                                    # the latest order by default
    assert text.startswith("FIRE ORDER 2\n") and "Coonoor crew:" in text and "What changed from order 1:" in text
    assert "With this order:" in text and "not a survey" in text
    first = client.get(f"{base}/order.txt", params={"n": 1}).text
    assert first.startswith("FIRE ORDER 1\n") and "What changed" not in first
    pdf = client.get(f"{base}/order.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf" and pdf.content[:5] == b"%PDF-" and len(pdf.content) > 5000
    assert client.get(f"{base}/order.pdf", params={"n": 1}).content != pdf.content
    geo = client.get(f"{base}/lines.geojson").json()
    kinds = [f["properties"]["kind"] for f in geo["features"]]
    assert kinds[0] == "fire edge" and kinds[-1] == "fire first reported" and "line to build" in kinds
    b = client.get("/api/district").json()["bounds"]

    def points(g):
        c = g["coordinates"]
        return [c] if g["type"] == "Point" else c if g["type"] == "LineString" else [p for ring in c for p in ring]

    for f in geo["features"]:                                                       # longitude first, and all of it near the fire
        for lon, lat in points(f["geometry"]):
            assert b["lon_min"] < lon < b["lon_max"] and b["lat_min"] < lat < b["lat_max"]
            assert abs(lat - 11.36) < 0.04 and abs(lon - 76.77) < 0.04
    edge = geo["features"][0]["geometry"]["coordinates"][0]
    assert edge[0] == edge[-1] and len(edge) >= 5                                   # a closed ring
    lines = [f for f in geo["features"] if f["properties"]["kind"] == "line to build"]
    assert {f["properties"]["unit"] for f in lines} <= {"Coonoor crew", "Ooty crew 1", "Helicopter 1"}
    kml = ET.fromstring(client.get(f"{base}/lines.kml").text)
    ns = "{http://www.opengis.net/kml/2.2}"
    assert len(kml.findall(f".//{ns}Placemark")) == len(geo["features"]) and kml.find(f".//{ns}Polygon") is not None
    client.post(f"{base}/close", json={"at_min": 300, "text": "contained <b>by</b> the east road"})
    page = client.get(f"{base}/report").text
    assert page.startswith("<!doctype html>") and "After-action report" in page and "Order 2 issued" in page and "radio from Coonoor crew" in page
    assert "&lt;b&gt;by&lt;/b&gt;" in page and "<b>by</b>" not in page                # what was typed is shown, never run
    assert "Closed 5 h 00 min after the first report." in page and "If nobody had acted" in page
    assert client.get(f"{base}/order.txt", params={"n": 5}).status_code == 404 and client.get("/api/incidents/99/report").status_code == 404
