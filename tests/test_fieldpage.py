"""The order on a crew leader's phone: readable in sunlight, the same numbers in both languages, and nothing
else of the desk shown to another device."""
import re

import numpy as np
import pytest
from fastapi.testclient import TestClient

from fireline import district, fieldpage, incidents, risklink
from fireline.realdata import SITES, have

api = pytest.mark.skipif(not (all(have(s) for s in SITES) and risklink.have_risk_map() and district.have()),
                         reason="run scripts/fetch_real_data.py, build_risk_model.py and fetch_district_data.py first")
FIRE = {"site": "masinagudi", "condition": "dry_day", "seed": 5, "wind_speed": 7, "wind_from": 90, "dryness": "dry",
        "dispatch_min": 30, "lat": 11.36, "lon": 76.77}


def test_text_on_the_page_is_dark_enough_for_sunlight():
    # WCAG asks 4.5 for body text and 7 for its stricter level; the page is read outdoors, so 7 is the floor here.
    assert fieldpage.contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert fieldpage.contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)
    assert fieldpage.contrast(fieldpage.INK, fieldpage.PAPER) >= 15
    assert fieldpage.contrast(fieldpage.SOFT, fieldpage.PAPER) >= 7
    assert fieldpage.contrast(fieldpage.LINE, fieldpage.PAPER) >= 4.5      # the focus ring and the line on the map, not text


def test_the_number_check_reads_what_a_reader_sees():
    page = '<html><style>p { margin: 12px }</style><p data-n="99">Build 700 m, 2.5 km away</p><script>var have = 3;</script></html>'
    assert fieldpage.numbers_in(page) == ["2.5", "700"]
    assert fieldpage.numbers_in(page.replace("700", "800")) != fieldpage.numbers_in(page)


def test_every_sentence_exists_in_both_languages_with_the_same_blanks():
    en, ta = fieldpage.STRINGS["en"], fieldpage.STRINGS["ta"]
    assert set(en) == set(ta)
    for key in en:
        assert sorted(re.findall(r"\{(\w+)\}", en[key])) == sorted(re.findall(r"\{(\w+)\}", ta[key])), key
        if key not in ("other_lang", "lang"):
            assert re.findall(r"\d+", en[key]) == re.findall(r"\d+", ta[key]), key                 # 16 h, 100 m
    assert set(fieldpage.BEARING_TA) == {"north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"}
    assert all(re.search(r"[\u0B80-\u0BFF]", v) for k, v in ta.items() if k not in ("lang", "other_lang", "and"))   # really Tamil


def test_the_code_to_scan_reads_back_as_the_address():
    cv2 = pytest.importorskip("cv2")
    address = "http://192.168.1.23:8000/order/12/3?lang=ta"
    svg = fieldpage.qr_svg(address)
    size = int(re.search(r'viewBox="0 0 (\d+) ', svg).group(1))
    picture = np.full((size, size), 255, np.uint8)
    for c, r in re.findall(r"M(\d+),(\d+)h1", svg):
        picture[int(r), int(c)] = 0
    picture = np.kron(picture, np.ones((10, 10), np.uint8))
    read, *_ = cv2.QRCodeDetector().detectAndDecode(picture)
    assert read == address
    assert fieldpage.qr_svg(address + "x" * 80).count("h1v1") > svg.count("h1v1")


@pytest.fixture
def desk(tmp_path, monkeypatch):
    from fireline import server
    s = incidents.Store(tmp_path / "record.sqlite")
    s.seed_example_roster()
    monkeypatch.setattr(server, "_STORE", s)
    monkeypatch.delenv("FIRELINE_PUBLIC_URL", raising=False)
    server._VIEWS.clear()
    server._LAN.clear()
    yield TestClient(server.app), server
    server._VIEWS.clear()
    server._LAN.clear()


def _open(client, *names):
    by = {u["name"]: u["id"] for u in client.get("/api/roster").json()["units"]}
    return client.post("/api/incidents", json={"request": FIRE, "unit_ids": [by[n] for n in names]}).json()["incident"]["id"]


def _seen(page: str) -> str:
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))


@pytest.mark.parametrize("fire,reason,leave,cross,review", [
    (0, "clear", None, None, True), (30, "clear", None, None, True), (40, "clear", None, None, False),
    (None, "way", 30, None, True), (None, "crossed", None, 20, True), (None, None, None, None, False),
    (None, "way", 46, 20, True),
])
def test_timing_conflict_precedes_task_in_both_languages(fire, reason, leave, cross, review):
    f = dict(incident_name="Exercise", name="Crew", order=1, issued_min=0,
             opened_at="2026-12-20T09:00:00+05:30", closed=False, withdrawn=False,
             has_task=True, line_m=300, attack=0, travel_km=1, bearing="east", latlon=(11, 76),
             start_min=30, fire_min=fire, fire_there=fire == 0, leave_why=reason,
             leave_min=leave, cross_min=cross, wind=(2, "east"), others=[])
    pages = [fieldpage.page(f, lang, None, 6.4, "/order") for lang in ("en", "ta")]
    assert fieldpage.numbers_in(pages[0]) == fieldpage.numbers_in(pages[1])
    for page, marker in zip(pages, ["Review required", "மறுபரிசீலனை தேவை"]):
        assert (marker in page) == review
        assert ("geo:" in page) != review
        if review:
            assert page.index(marker) < page.index("300")
            assert "Build 300" not in page and "அமைக்கவும்" not in page
    if fire is not None and fire <= 30:
        assert "neighbour" in pages[0] and "Already there" not in pages[0]
    if leave and cross:
        assert "Fire across your way in" in pages[0] and "Leave your line by" in pages[0]


@api
def test_each_unit_gets_its_own_page_with_task_place_and_times_in_both_languages(desk):
    client, _ = desk
    iid = _open(client, "Coonoor crew", "Ooty crew 1", "Helicopter 1")
    order = client.get(f"/api/incidents/{iid}").json()["incident"]["orders"][-1]["body"]
    for unit in (1, 2, 3):
        mine = order["units"][unit - 1]
        en = client.get(f"/order/{iid}/{unit}")
        ta = client.get(f"/order/{iid}/{unit}", params={"lang": "ta"})
        assert en.status_code == ta.status_code == 200 and en.headers["content-language"] == "en" and ta.headers["content-language"] == "ta"
        text = _seen(en.text)
        assert mine["name"] in text and "Order 1, issued" in text
        if mine.get("first_cell"):
            line = sum(1 for j in mine["jobs"] if j[2] == "line")
            assert (f"{line * 100} m of fire line" in text) == (line > 0)
            assert f"{mine['travel_km']} km {mine['bearing']} of where you were" in text
            assert "On task by" in text and "Simulated fire nearby" in text and "data:image/png;base64," in en.text
            lat, lon = map(float, re.search(r"Start of the line (\d+\.\d+), (\d+\.\d+)", text).groups())
            assert abs(lat - 11.36) < 0.04 and abs(lon - 76.77) < 0.04
            assert (f"geo:{lat:.5f},{lon:.5f}" in en.text) == ("Review required" not in text)
        assert re.search(r"[\u0B80-\u0BFF]", _seen(ta.text)) and mine["name"] in _seen(ta.text)      # Tamil, with the unit's name kept
        assert fieldpage.numbers_in(ta.text) == fieldpage.numbers_in(en.text) and len(fieldpage.numbers_in(en.text)) >= 4
        assert "<script src" not in en.text and "<link" not in en.text and "http" not in re.sub(r"xmlns=\S+", "", en.text)   # one file, nothing fetched
    assert client.get(f"/order/{iid}/4").status_code == 404 and client.get("/order/99/1").status_code == 404


@api
def test_tamil_that_does_not_carry_the_same_numbers_is_not_shown(desk, monkeypatch):
    client, _ = desk
    iid = _open(client, "Coonoor crew", "Helicopter 1")
    monkeypatch.setitem(fieldpage.STRINGS["ta"], "legend", fieldpage.STRINGS["ta"]["legend"].replace("100", "200"))
    r = client.get(f"/order/{iid}/1", params={"lang": "ta"})
    assert r.headers["content-language"] == "en" and "North is up" in r.text


@api
def test_an_open_page_can_tell_that_its_order_was_replaced_and_what_was_typed_is_never_run(desk):
    client, _ = desk
    iid = _open(client, "Coonoor crew", "Ooty crew 1", "Helicopter 1")
    assert client.get(f"/order/{iid}/1/version").json() == {"order": 1, "closed": False}
    client.post(f"/api/incidents/{iid}/reports", json={"kind": "wind", "at_min": 60, "speed": 9, "wind_from": 180})
    assert client.get(f"/order/{iid}/1/version").json() == {"order": 2, "closed": False}
    page = client.get(f"/order/{iid}/1").text
    assert "Order 2, issued 1 h 00 min after the first report" in _seen(page) and "It replaces order 1." in _seen(page)
    assert "from the south" in _seen(page) and "var have = 2" in page
    client.post(f"/api/incidents/{iid}/reports", json={"kind": "unit_lost", "at_min": 70, "slot": 1})
    assert "Withdrawn from this fire" in _seen(client.get(f"/order/{iid}/2").text)
    client.post(f"/api/incidents/{iid}/close", json={"at_min": 300, "text": ""})
    assert client.get(f"/order/{iid}/1/version").json()["closed"] is True
    assert "This incident is closed." in _seen(client.get(f"/order/{iid}/1").text)


@api
def test_another_device_gets_its_order_page_and_nothing_else(desk):
    client, server = desk
    iid = _open(client, "Coonoor crew", "Helicopter 1")
    phone = TestClient(server.app, client=("192.168.1.50", 50123))
    assert phone.get(f"/order/{iid}/1").status_code == 200 and phone.get(f"/order/{iid}/1/version").status_code == 200
    for path in ("/", "/api/incidents", f"/api/incidents/{iid}", "/api/roster", f"/api/incidents/{iid}/report", "/api/meta"):
        r = phone.get(path)
        assert r.status_code == 403 and "order page only" in r.text, path
    assert phone.post(f"/api/incidents/{iid}/reports", json={"kind": "note", "at_min": 10, "text": "x"}).status_code == 403
    assert phone.post(f"/api/incidents/{iid}/close", json={"at_min": 10}).status_code == 403
    assert phone.post(f"/order/{iid}/1").status_code == 403
    assert len(client.get(f"/api/incidents/{iid}").json()["incident"]["events"]) == 1          # nothing was entered


@api
def test_a_container_or_hosted_copy_can_share_the_desk_on_purpose(desk, monkeypatch):
    client, server = desk
    far = TestClient(server.app, client=("172.17.0.1", 40000))
    assert far.get("/api/roster").status_code == 403
    monkeypatch.setenv("FIRELINE_SHARE_DESK", "1")
    assert far.get("/api/roster").status_code == 200 and far.get("/api/meta").status_code == 200


@api
def test_the_code_is_offered_only_when_phones_can_reach_the_desk(desk, monkeypatch):
    client, server = desk
    iid = _open(client, "Coonoor crew", "Helicopter 1")
    monkeypatch.setattr(server, "lan_address", lambda: None)                                   # not on any network
    assert client.get("/api/lan").json() == {"address": None, "phones": False}
    r = client.get(f"/api/incidents/{iid}/qr/1.svg")
    assert r.status_code == 409 and "--host 0.0.0.0" in r.json()["detail"]
    server._LAN.clear()
    monkeypatch.setenv("FIRELINE_PUBLIC_URL", "http://192.168.43.1:8000/")                    # the desk's address, named outright
    assert client.get("/api/lan").json() == {"address": "http://192.168.43.1:8000", "phones": True}
    svg = client.get(f"/api/incidents/{iid}/qr/2.svg", params={"lang": "ta"})
    assert svg.status_code == 200 and svg.headers["content-type"].startswith("image/svg+xml")
    assert svg.text == fieldpage.qr_svg(f"http://192.168.43.1:8000/order/{iid}/2?lang=ta")
    assert client.get(f"/api/incidents/{iid}/qr/7.svg").status_code == 404
