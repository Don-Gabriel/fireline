"""Publication checks and a disconnected control room."""
from fastapi.testclient import TestClient

from fireline import server, copilot


def test_planning_evidence_on_the_desk():
    ev = TestClient(server.app).get("/api/evidence").json()
    assert ev["gap"]["floor"]["fires"] == ev["coordination"]["fires"] == 400
    assert ev["coordination"]["responses"]["min-cut containment"]["doubled_orders"] == 0
    assert ev["coordination"]["runs_compared_with_scorecard"] == 2400


def test_offline_even_with_key(monkeypatch):
    monkeypatch.setenv("FIRELINE_OFFLINE", "1")
    monkeypatch.setattr(copilot, "_key", lambda: "not-a-real-key")
    assert not copilot.configured()
    assert not copilot.rewrite("Incident record for a fictional simulation")["ok"]


def test_summary_excludes_operator_text_and_locations():
    inc = dict(closed=True, closed_at_min=180, orders=[{"at_min":0},{"at_min":80}],
               events=[{"kind":"wind","at_min":80,"text":"private content","payload":{"name":"private"}}])
    plan = dict(runs=[{"metrics":{"final_ha":20}}, {}, {"metrics":{"final_ha":5, "actions":8, "travel_km":7.3}}])
    prompt = server.simulated_summary(inc, plan)
    assert "private" not in prompt and "wind" in prompt and "180" in prompt and "simulated" in prompt.lower()
    assert "5 ha" in prompt and "20 ha" in prompt
