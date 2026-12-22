"""The pull-back time: the last minute a ground unit can leave its line and stay ahead of the fire on its way out."""
import copy

import numpy as np
import pytest
from fastapi.testclient import TestClient

from fireline import exports, server
from fireline.env import CREW, FirelineEnv
from fireline.scenarios import make_scenario
from fireline.server import LEAVE_MARGIN_MIN, add_leave


def never():
    return np.full((64, 64), -1)


def order(units, minute=60):
    return {"minute": minute, "units": units}


def crew(jobs, way, start_min=80):
    return {"uid": 0, "name": "Crew 1", "kind": "crew", "jobs": jobs, "first_cell": list(jobs[0][:2]), "start_min": start_min,
            "travel_km": 1.0, "bearing": "north", "way": way}


WAY = [[40, 30, 60.0], [38, 30, 55.0], [35, 30, 45.0], [20, 30, 0.0]]       # order at 60: passes these at 60, 65, 75, 120


def test_fire_behind_the_unit_sets_the_time_to_leave_by():
    burn = never()
    burn[35, 30] = 24                                        # 240 min, after the unit passed at 75; that cell is 45 min back from the line
    burn[38, 30] = 30                                        # 300 min and 55 min back: 245, which is later
    o = order([crew([[20, 30, "line"]], WAY, start_min=120)])
    add_leave(o, burn, 10.0)
    u = o["units"][0]
    assert u["leave_why"] == "way" and u["leave_min"] == 240 - 45 - LEAVE_MARGIN_MIN
    assert u["back_min"] == 60 and "cross_min" not in u
    assert exports.leave(u) == "leave the line by 3 h 05 min"


def test_fire_across_the_way_in_before_the_unit_gets_there_is_a_warning_not_a_time():
    burn = never()
    burn[35, 30] = 7                                         # 70 min: after the order at 60, before the unit passes at 75
    o = order([crew([[20, 30, "line"]], WAY, start_min=120)])
    add_leave(o, burn, 10.0)
    u = o["units"][0]
    assert u["leave_why"] == "crossed" and u["leave_min"] is None and u["cross_min"] == 70
    assert exports.leave(u) == "fire expected across its way in at 1 h 10 min, before it gets there"


def test_a_way_that_does_not_burn_stays_open():
    burn = never()
    burn[20, 31] = 30                                        # the fire beside the line is not on the way
    o = order([crew([[20, 30, "line"]], WAY, start_min=120)])
    add_leave(o, burn, 10.0)
    u = o["units"][0]
    assert u["leave_why"] == "clear" and u["leave_min"] is None and u["back_min"] == 60
    assert exports.leave(u) == ""


def test_ground_that_burned_before_the_order_does_not_count():
    burn = never()
    burn[35, 30] = 2                                         # burned at 20 min; the order is given at 60
    o = order([crew([[20, 30, "line"]], WAY, start_min=120)])
    add_leave(o, burn, 10.0)
    assert o["units"][0]["leave_why"] == "clear"


def test_a_time_before_the_unit_can_start_is_said_plainly():
    burn = never()
    burn[35, 30] = 13                                        # 130 min, 45 min back: leave by 75, but it is on task at 120
    o = order([crew([[20, 30, "line"]], WAY, start_min=120)])
    add_leave(o, burn, 10.0)
    u = o["units"][0]
    assert u["leave_min"] == 75 and "BEFORE IT CAN START" in exports.leave(u)

def test_helicopters_and_idle_units_are_left_alone():
    heli = {"uid": 4, "name": "Helicopter 5", "kind": "heli", "jobs": [[20, 30, "attack"]], "first_cell": [20, 30], "start_min": 70}
    idle = {"uid": 1, "name": "Crew 2", "kind": "crew", "jobs": []}
    o = order([heli, idle])
    add_leave(o, never(), 10.0)
    assert "leave_why" not in heli and "leave_why" not in idle and exports.leave(heli) == ""
    add_leave(None, never(), 10.0)                           # a response with no order


def test_a_change_of_order_says_when_a_way_out_is_now_cut():
    was = {"units": [{**crew([[20, 30, "line"]], []), "leave_min": None, "leave_why": "clear"}], "expect": {"final_ha": 5, "contained": True, "containment_min": 200}, "line_cells": 4}
    now = {"units": [{**crew([[20, 30, "line"]], []), "leave_min": 150, "leave_why": "way"}], "expect": {"final_ha": 5, "contained": True, "containment_min": 200}, "line_cells": 4}
    lines = server.order_changes(was, now)["lines"]
    assert any("expected across its way out" in t and "2 h 30 min" in t for t in lines)
    sooner = {"units": [{**crew([[20, 30, "line"]], []), "leave_min": 120, "leave_why": "way"}], "expect": {"final_ha": 5, "contained": True, "containment_min": 200}, "line_cells": 4}
    assert any("30 min sooner" in t for t in server.order_changes(now, sooner)["lines"])

def test_the_way_starts_at_the_unit_and_counts_down_to_the_line():
    sc = make_scenario(3)
    land = copy.copy(sc.land)
    land.passable = np.ones(land.grid.shape, dtype=bool)
    sc = copy.copy(sc)
    sc.land, sc.units = land, [(CREW, (40, 5))]
    env = FirelineEnv(sc)
    way = env.route(0, (40, 30))
    assert way[0][:2] == (40, 5) and max(abs(way[-1][0] - 40), abs(way[-1][1] - 30)) <= 1
    assert way[-1][2] == 0.0 and way[0][2] == pytest.approx(24.0)                       # 24 cells of walking to within one cell
    assert all(a[2] > b[2] for a, b in zip(way, way[1:]))
    assert all(max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1 for a, b in zip(way, way[1:]))
    assert env.route_cells(0, (40, 30)) == pytest.approx(24.0)


def test_every_order_from_the_desk_carries_it():
    client = TestClient(server.app)
    res = client.post("/api/run", json={"site": "masinagudi", "condition": "worst_days", "seed": 5})
    assert res.status_code == 200
    runs = res.json()["runs"]
    o = runs[2]["order"]
    burn = np.array(runs[2]["burn_step"]).reshape(64, 64)   # the fire as it runs with this order carried out
    seen = 0
    for u in o["units"]:
        if u["kind"] == "heli" or not u.get("first_cell"):
            assert "leave_why" not in u
            continue
        seen += 1
        assert u["way"] and u["back_min"] >= 0
        total, cut, crossed = u["way"][0][2], [], []
        for r, c, back in u["way"]:
            t = burn[r, c] * 10
            if t > o["minute"]:
                (crossed if t <= o["minute"] + total - back else cut).append(t - back if t > o["minute"] + total - back else t)
        assert u["leave_why"] == ("way" if cut else "crossed" if crossed else "clear")
        if cut:
            assert u["leave_min"] == int(np.floor(min(cut) - LEAVE_MARGIN_MIN))
        if crossed:
            assert u["cross_min"] == int(min(crossed))
    assert seen > 0

FIRE = {"site": "ooty", "condition": "worst_days", "seed": 2, "hour": 14, "name": "Pull-back test"}


def test_the_phone_page_says_it_in_both_languages_with_the_same_numbers(tmp_path, monkeypatch):
    import re

    from fireline import fieldpage, incidents
    s = incidents.Store(tmp_path / "record.sqlite")
    s.seed_example_roster()
    monkeypatch.setattr(server, "_STORE", s)
    server._VIEWS.clear()
    client = TestClient(server.app)
    by = {u["name"]: u["id"] for u in client.get("/api/roster").json()["units"]}
    made = client.post("/api/incidents", json={"request": FIRE, "unit_ids": [by["Coonoor crew"], by["Ooty crew 1"]]})
    if made.status_code != 200:
        pytest.skip("the district store is not on this machine")
    iid = made.json()["incident"]["id"]
    inc, _, plan, layers, _ = server._for_export(iid, None)
    units = inc["orders"][-1]["body"]["units"]
    slot = next(u["uid"] for u in units if u["kind"] == "crew" and u.get("first_cell"))
    mine = next(u for u in units if u["uid"] == slot)
    assert mine["leave_why"] in ("way", "crossed", "clear")              # every order the desk issues carries it

    def seen(lang):
        page, used = fieldpage.unit_page(inc, plan, slot, lang, layers, None, f"/order/{iid}/{slot + 1}")
        assert used == lang                                              # Tamil is only served when its numbers match the English
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)))

    start = mine["start_min"]
    mine.update(leave_why="way", leave_min=start + 40, back_min=25)
    en = seen("en")
    assert "Leave your line by" in en and exports.clock(start + 40) in en and "Getting back to where you set out takes about 25 min" in en
    assert "Do not go in by this way" not in en and re.search(r"[\u0B80-\u0BFF]", seen("ta"))
    mine.update(leave_min=start - 5)
    assert "Do not go in by this way" in seen("en") and seen("ta")
    mine.update(leave_why="crossed", leave_min=None, cross_min=start - 10)
    en = seen("en")
    assert "Fire across your way in from" in en and "Do not go through flame" in en and "Leave your line by" not in en and seen("ta")
    mine.update(leave_why="clear", cross_min=None)
    en = seen("en")
    assert "Your way out" in en and "Expected to stay open" in en and seen("ta")
    for key in ("leave_why", "leave_min", "back_min", "cross_min"):      # an order made before pull-back times existed
        mine.pop(key, None)
    assert "Your way out" not in seen("en") and "Leave your line by" not in seen("en")
    server._VIEWS.clear()
