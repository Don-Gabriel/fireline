"""Closed-loop exercises use no organiser files in CI."""
import numpy as np
from fastapi.testclient import TestClient

from fireline import server


def test_trial_starts_on_submitted_edge_and_distinguishes_saved_replay(tmp_path, monkeypatch):
    monkeypatch.setenv("FIRELINE_BLACKOUT_DIR", str(tmp_path))
    monkeypatch.setattr(server, "_blackout_result", {})
    monkeypatch.setattr(server, "_trial_calibration", None)
    client = TestClient(server.app)
    settings = server.TrialRequest()
    assert (settings.method, settings.seed) == ("edge", 3107)
    assert client.get("/api/blackout").json()["trial_mode"] == "practice"
    (tmp_path / "index.json").write_text('{"ready": true}')
    (tmp_path / "Fireline-Blackout.zip").touch()
    saved = client.get("/api/blackout").json()
    assert saved["exportable"] and saved["trial_mode"] == "practice"
    monkeypatch.setattr(server, "_trial_calibration", object())
    assert client.get("/api/blackout").json()["trial_mode"] == "CAL01"


def test_fire_gets_first_claim_when_work_and_ignition_coincide():
    from fireline import trials
    from fireline.landscape import Weather, flat_landscape
    from fireline.sim import FireSim
    sim = FireSim(flat_landscape(), Weather.constant(48, 0, 0), [(3, 4)])
    assert not trials.build_line(sim, 3 * 64 + 4)
    assert sim.active[3, 4] and not sim.treated[3, 4]
    assert trials.build_line(sim, 5 * 64 + 9)
    assert sim.treated[5, 9] and not sim.ignite((5, 9))
    assert not trials.build_line(sim, 5 * 64 + 9)


def test_live_trial_rejects_invalid_and_unbounded_requests():
    client = TestClient(server.app)
    for fields in ({"turn": 23}, {"outage": "invented"}, {"site": "../"}, {"seed": -1},
                   {"seed": 10000}, {"factor": 10}, {"forecast": "truth"}):
        assert client.post("/api/trial", json=fields).status_code == 422


def test_loss_of_all_observations_eliminates_edge_advantage():
    from fireline import trials
    result = trials.run_trial("hills", 23, 180, "total", 2)
    assert result["source_count"] == 0 and result["mode"] == "practice"
    assert len(result["steps"]) == 49
    for i, row in enumerate(result["steps"]):
        assert row["step"] == i and row["previous"] == row["updated"]
        arm = row["updated"]
        assert len(arm["units"]) == len(arm["targets"]) == 6
        assert arm["area"] == len(arm["burned"])
        assert not set(arm["lines"]).intersection(arm["burned"])
        assert len(arm["prob30"]) == (4096 if i in (18, 19, 20, 30, 31, 32, 42, 43, 44) else 0)
        if i <= 18:
            assert not arm["lines"] and not arm["attempts"]


def test_same_fire_and_observations_until_the_intervention():
    from fireline import trials
    client = TestClient(server.app)
    default = dict(site="masinagudi", seed=167, turn=90, outage="partial", factor=2, method="edge")
    response = client.post("/api/trial", json=default)
    assert response.status_code == 200
    live = response.json()
    assert live["source_count"] == 3 and len(live["terrain"]) == 4096
    assert live["steps"] == trials.run_trial(**default)["steps"]
    rows = live["steps"]
    assert (rows[12]["wind_from"] - rows[11]["wind_from"]) % 360 == 90
    for row in rows[:18]:
        assert row["previous"] == row["updated"]
    first = rows[18]
    assert first["previous"]["burned"] == first["updated"]["burned"]
    assert first["previous"]["prob30"] != first["updated"]["prob30"]
    for key in ("previous", "updated"):
        assert np.all(np.diff([r[key]["area"] for r in rows]) >= 0)
        assert rows[-1][key]["attempts"] > 0
        assert len(rows[-1][key]["lines"]) <= rows[-1][key]["attempts"]


def test_terrain_forecast_is_independent_of_late_reports_and_hidden_speed():
    from fireline import trials, trial_forecast
    sim, cell = trials._scenario("hills", 7, 90, 4)
    observations = trials.Sensors(7, "partial", trials.SOURCES, cell, sim.weather)
    for _ in range(19):
        observations.observe(sim)
        sim.step()
    def forecast():
        return trial_forecast.estimate(observations.inputs, sim.land, cell, 18)
    p = forecast()
    assert p.shape == (4, 64, 64) and np.isfinite(p).all()
    assert p.min() >= 0 and p.max() <= 1
    assert np.all(p[0] <= p[1]) and np.all(p[1]+p[3] <= 1 + 1e-12) and np.all(p[2] <= p[3])
    assert p[1].ravel()[trials._flip(cell)] == 1
    assert not p[:, ~np.flipud(sim.land.burnable)].any()
    for key, col in (("weather_packets", "wind_from_deg"), ("thermal_packets", "thermal_value")):
        df = observations.inputs[key]
        df.loc[df.available_step > 18, col] = 0.
    np.testing.assert_array_equal(forecast(), p)
    wind = observations.inputs["weather_packets"]
    observations.inputs["weather_packets"] = wind.loc[wind.event_step < 12]
    assert forecast() is None


def test_terrain_control_and_live_match_the_three_way_experiment():
    from fireline import trials
    fields = dict(site="hills", seed=177, turn=90, outage="partial", factor=2)
    result = trials.run_trial(**fields, frames=False, method="all")
    live = trials.run_trial(**fields, method="terrain")
    assert live["method"] == "terrain"
    for key, side in (("previous", "previous"), ("terrain", "updated")):
        frame = live["steps"][-1][side]
        assert frame["area"] == result[key+"_ha"]
        assert live[side+"_ap"] == result[key+"_ap"]
        assert frame["attempts"] == result[key+"_attempts"]
    silent = trials.run_trial(**{**fields, "outage": "total"}, method="terrain")
    assert all(r["previous"] == r["updated"] for r in silent["steps"])


def test_desk_evidence_includes_only_saved_comparisons():
    import json
    client = TestClient(server.app)
    response = client.get("/api/trial/evidence")
    assert response.status_code == 200
    for method, name in (("edge", "trials"), ("terrain", "terrain_trials")):
        stored = json.loads((server.ROOT / f"data/results/{name}.json").read_text())
        assert response.json()[method] == stored["primary"]


def test_unknown_sensor_ids_cannot_silently_disable_an_outage():
    from fireline import trials
    import pytest
    with pytest.raises(ValueError, match="sensor"):
        trials.Calibration([], None, ("A", "B", "C", "D"))
