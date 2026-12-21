"""Report age, empty results and disconnection must be unambiguous on the desk."""
from datetime import datetime, timezone, timedelta
import pytest

from fireline import detections as d

NOW = datetime(2026, 12, 21, 8, tzinfo=timezone.utc)
COLUMNS = "latitude,longitude,acq_date,acq_time,confidence\n"
ONE = "11.41,76.70,2026-12-21,0612,h\n"


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("FIRELINE_FIRMS_CACHE", str(tmp_path / "reports.json"))
    monkeypatch.delenv("FIRELINE_FIRMS_CSV", raising=False)
    monkeypatch.delenv("FIRMS_MAP_KEY", raising=False)
    monkeypatch.setenv("FIRELINE_OFFLINE", "1")


def test_location_time_duplicates_and_unconfirmed_origin(tmp_path, monkeypatch):
    path = tmp_path / "firms.csv"
    path.write_text(COLUMNS + ONE * 2 + "0,0,2026-12-21,620,n\n11.41,76.7,2026-12-10,0200,h\n")
    monkeypatch.setenv("FIRELINE_FIRMS_CSV", str(path))
    result = d.refresh(NOW)
    assert result["have"] and result["ok"] and len(result["points"]) == 1
    hit = result["points"][0]
    assert hit["lat"] == 11.41 and hit["lon"] == 76.70 and hit["confidence"] == "high"
    assert hit["time"] == "2026-12-21T11:42+05:30"
    assert 0 < hit["x"] < 1 and 0 < hit["y"] < 1
    path.write_text("<html>unavailable</html>")
    previous = d.refresh(NOW + timedelta(hours=7))
    assert not previous["ok"] and previous["points"] == [hit] and previous["stale"]
    assert not d.status(NOW + timedelta(days=2))["points"]


def test_no_service_is_distinct_from_no_alerts(monkeypatch, tmp_path):
    assert not d.refresh(NOW)["have"]
    path = tmp_path / "blank.csv"
    path.write_text(COLUMNS)
    monkeypatch.setenv("FIRELINE_FIRMS_CSV", str(path))
    data = d.refresh(NOW)
    assert data["ok"] and data["have"] and not data["points"]
    assert "clear" not in data["text"].lower()


@pytest.mark.parametrize("bad", ["<html>failure</html>", "denied", COLUMNS+"0,NaN,2026-12-21,0212,l", COLUMNS+"11,76,2026-12-21,2701,n"])
def test_bad_responses_rejected(bad):
    with pytest.raises(ValueError):
        d.parse(bad, NOW)


def test_offline_does_not_call_service_or_echo_secret(monkeypatch):
    monkeypatch.setenv("FIRMS_MAP_KEY", "local-secret")
    monkeypatch.setattr(d, "_download", lambda *_: pytest.fail("offline must not contact FIRMS"))
    result = d.refresh(NOW)
    assert not result["ok"] and "local-secret" not in str(result)
    assert "offline" in result["reason"].lower()


def test_api_without_feed():
    from fastapi.testclient import TestClient
    from fireline.server import app
    client = TestClient(app)
    assert client.get("/api/detections").json()["points"] == []
    assert client.post("/api/detections/refresh").json()["ok"] is False
