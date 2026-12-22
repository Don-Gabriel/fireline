"""Synthetic causality, unit conversion, forecast and access checks. No participant files required."""
from copy import deepcopy
import json
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from fireline import blackout as b, server
from fireline.blackout_run import combine, prior
from fireline import blackout_run as runner


def packets():
    t = pd.DataFrame([
        ("CAL01", "1", "A", "C1300", 16, 17, 97., "pct", .7),
        ("CAL01", "2", "B", "C1300", 16, 17, .02, "fraction", .9),
        ("CAL01", "3", "A", "C2015", 18, 18, .45, "fraction", .9),
        ("CAL01", "4", "A", "C2015", 18, 18, -999., "fraction", .5),
    ], columns="scenario_id packet_id source_id cell_id event_step available_step thermal_value thermal_unit quality_hint".split())
    w = pd.DataFrame([
        ("CAL01", "1", 15, 18, 18., "km/h", 90., 24., 52.),
        ("CAL01", "2", 15, 16, 5., "m/s", 90., 23., 49.),
        ("CAL01", "3", 15, 17, 95., "m/s", 400., 24., 52.),
    ], columns="scenario_id packet_id event_step available_step wind_speed speed_unit wind_from_deg temp_c humidity_pct".split())
    return dict(thermal_packets=t, weather_packets=w, sensor_sources=pd.DataFrame({"source_id": ["A", "B"]}),
                scenario_catalog=pd.DataFrame(dict(scenario_id=["CAL01"], initial_ignition_cell=["C2015"])))


def ground():
    flat = np.zeros((64, 64))
    return flat, flat+.6, flat+.2, b.X > 0


def test_conflicts_late_duplicates_and_inconsistent_event_times():
    data = packets()
    x, diag = b.features(data, ground(), "CAL01", 18)
    assert (diag["thermal"], diag["weather"], diag["conflicts"], diag["rejected"]) == (3, 2, 1, 2)
    assert diag["wind_from_deg"] == 90 and diag["wind_ms"] == 5
    assert np.isfinite(x).all()
    extra = deepcopy(data)
    for key in ("thermal_packets", "weather_packets"):
        df = data[key]
        late = df.assign(available_step=19, event_step=1, packet_id="1")
        future = df.assign(event_step=22)
        other = df.assign(scenario_id="BLIND01", available_step=18)
        extra[key] = pd.concat([late, future, other, df], ignore_index=True)
    after, stats = b.features(extra, ground(), "CAL01", 18)
    np.testing.assert_array_equal(x, after)
    assert diag == stats


@pytest.mark.parametrize("missing", [("thermal_packets",), ("weather_packets",),
                                     ("thermal_packets", "weather_packets")])
def test_observation_outage_is_finite(missing):
    data = packets()
    for k in missing:
        data[k] = data[k].iloc[:0]
    x, diag = b.features(data, ground(), "CAL01", 18)
    assert np.isfinite(x).all()
    assert diag["thermal"] == (0 if "thermal_packets" in missing else 3)
    assert diag["weather"] == (0 if "weather_packets" in missing else 2)
    assert bool(diag["sources"]) == ("thermal_packets" not in missing)
    with pytest.raises(ValueError):
        b.features(data, ground(), "BLIND01", 17)


def test_unit_conversion_handles_empty_arrow_strings_and_bad_values():
    text = pd.Series(["5", "missing", "0.8"], dtype="string[pyarrow]")
    codes = pd.Series(["pct", "pct", "unknown"], dtype="string[pyarrow]")
    assert b.converted(text.iloc[:0], codes.iloc[:0], {"pct": .01}).dtype == np.float64
    actual = b.converted(text, codes, {"pct": .01})
    assert actual.iloc[0] == .05 and actual.iloc[1:].isna().all()


def edge_packets(value):
    data = packets()
    data["weather_packets"] = data["weather_packets"].assign(wind_speed=0.)
    # A group of observations east of C2015, beyond the nominal 8.64-cell radius.
    t = data["thermal_packets"].iloc[[0]]
    data["thermal_packets"] = pd.concat(
        [t.assign(packet_id=str(i), event_step=18, available_step=18, quality_hint=.95,
                  thermal_value=value, cell_id=f"C{cell:04d}")
         for i, cell in enumerate([2025, 2026, 1961, 1962, 2089, 2090])], ignore_index=True)
    return data


def test_hot_reports_advance_local_edge_but_never_leak_across_time_or_scenarios():
    data = edge_packets(93.)
    _, _, hot = b.snapshot(data, ground(), "CAL01", 18)
    _, _, cold = b.snapshot(edge_packets(5.), ground(), "CAL01", 18)
    assert hot[2, 31, 43] > cold[2, 31, 43]
    assert hot[1, 31, 41] > cold[1, 31, 41]
    assert hot[2, 31, 19] == pytest.approx(cold[2, 31, 19], abs=1e-6)
    assert hot[1, 31, 31] == 1 and np.all(hot[2:, 31, 31] == 0)
    assert not hot[:, :, 0].any()
    assert np.all(hot[0] <= hot[1]) and np.all(hot[2] <= hot[3])
    assert np.all(hot[1] + hot[3] <= 1 + 1e-12)
    for key in ("thermal_packets", "weather_packets"):
        df = data[key]
        noise = df.assign(packet_id="bad", event_step=17, available_step=18)
        if key == "thermal_packets":
            noise = noise.assign(thermal_value=0.)
        else:
            noise = noise.assign(wind_speed=25.)
        data[key] = pd.concat([noise.assign(available_step=19), noise.assign(event_step=22),
                               noise.assign(scenario_id="BLIND02"), df], ignore_index=True)
    np.testing.assert_array_equal(b.snapshot(data, ground(), "CAL01", 18)[2], hot)


def test_weather_outage_preserves_thermal_evidence_without_inventing_wind():
    data = edge_packets(90.)
    full = b.snapshot(data, ground(), "CAL01", 18)[2]
    data["weather_packets"] = data["weather_packets"].iloc[:0]
    _, diag, observed = b.snapshot(data, ground(), "CAL01", 18)
    assert diag["weather"] == 0 and diag["forecast"] == "thermal_only"
    np.testing.assert_array_equal(observed, full)


@pytest.mark.parametrize("missing", ["thermal_packets", "stale", "rock"])
def test_edge_falls_back_without_usable_observations(missing):
    data = edge_packets(88.)
    if missing == "stale":
        data["thermal_packets"]["event_step"] = 1
    elif missing == "rock":
        data["thermal_packets"]["cell_id"] = "C1984"
    else:
        data[missing] = data[missing].iloc[:0]
    x, diag, edge = b.snapshot(data, ground(), "CAL01", 18)
    assert edge is None and diag["forecast"] == "fallback"
    assert np.isfinite(x).all()


def test_conditional_probability_identities_and_memory():
    class Constant:
        def predict(self, x, **kwargs):
            return np.full(len(x), .5)
    land = ground()
    x, _ = b.features(packets(), land, "CAL01", 18)
    a = b.predict([Constant()] * 4, x, land[-1], "C2015")
    assert np.allclose(a[:, 2, 2], [.25, .5, .25, .375])
    base = prior(x, land[-1], "C2015")
    previous = base.copy()
    previous[1, 2, 2] = .93
    p = combine(a, base, previous)
    assert np.all(p[1] >= previous[1]) and np.all(p[0] <= p[1])
    assert np.all(p[2] <= p[3]) and np.all(p[3] + p[1] <= 1+1e-12)
    assert np.all(p[:, :, 0] == 0) and p[1, 31, 31] == 1


def test_replay_uses_edge_then_keeps_affected_mass_during_outage():
    data = edge_packets(90.)
    land = ground()
    replay = runner.Forecaster(data, land, "CAL01")
    _, p, radial, diag = replay.forecast(18, None)
    assert diag["forecast"] == "edge"
    assert p[1, 31, 42] > radial[1, 31, 42]
    np.testing.assert_array_equal(replay.fallback, radial)
    # A previously reached cell remains affected even if new reports stop.
    p[1, 31, 50] = .95
    _, after, _, diag = replay.forecast(30, None)
    assert diag["forecast"] == "fallback"
    assert after[1, 31, 50] == .95 and after[3, 31, 50] <= .05 + 1e-12
    assert np.all(after[1] >= p[1])
    with pytest.raises(ValueError):
        replay.forecast(18, None)


def test_no_thermal_history_uses_original_forecast_exactly():
    data = packets()
    data["thermal_packets"] = data["thermal_packets"].iloc[:0]
    replay = runner.Forecaster(data, ground(), "CAL01")
    _, p, radial, _ = replay.forecast(18, None)
    np.testing.assert_array_equal(p, radial)
    class Constant:
        def predict(self, x, **kwargs):
            return np.full(len(x), .5)
    _, q, base, _ = replay.forecast(30, [Constant()] * 4)
    np.testing.assert_array_equal(q, combine(replay.learned, base, p))


def test_development_hits_score_only_the_top_100_for_each_horizon():
    truth = np.zeros((4096, 4), dtype=int)
    truth[[0, 100, 101], 2:] = 1
    truth[1, 3] = 1
    current = np.zeros((4, 64, 64))
    previous = current.copy()
    radial = current.copy()
    current[2:].reshape(2, -1)[:, 100:200] = .5
    previous[2:].reshape(2, -1)[:, 300:400] = .25
    # All-zero scores in the radial forecast break ties by cell ID.
    hits = runner.development_hits(truth, current, previous, radial)
    assert hits == {
        "new_affected_3": {"model": 2, "previous": 0, "radial": 1, "total": 3},
        "new_affected_6": {"model": 2, "previous": 0, "radial": 2, "total": 4},
    }


def test_desk_only_serves_enumerated_checkpoint_files(tmp_path, monkeypatch):
    monkeypatch.setenv("FIRELINE_BLACKOUT_DIR", str(tmp_path))
    client = TestClient(server.app)
    assert not client.get("/api/blackout").json()["ready"]
    assert client.get("/api/blackout/BLIND01/18").status_code == 404
    (tmp_path / "index.json").write_text(json.dumps({"ready": True}))
    (tmp_path / "BLIND01-18.json").write_text('{"step":18}')
    assert client.get("/api/blackout").json()["ready"]
    assert client.get("/api/blackout/BLIND01/18").json() == {"step": 18}
    for invalid in ("BLIND01/12", "truth/18", "BLIND03/18"):
        assert client.get("/api/blackout/" + invalid).status_code == 404


def test_run_from_desk_keeps_last_complete_replay_on_failure(monkeypatch, tmp_path):
    from fireline import blackout_run
    monkeypatch.setenv("FIRELINE_BLACKOUT_DIR", str(tmp_path))
    monkeypatch.setattr(server, "_blackout_result", {})
    monkeypatch.setattr(server, "_trial_calibration", None)
    client = TestClient(server.app)
    headers = {"Content-Type": "application/zip"}
    assert client.get("/api/blackout/export").status_code == 404
    assert client.post("/api/blackout/run", content=b"bad").status_code == 415
    assert client.post("/api/blackout/run", headers=headers, content=b"bad").status_code == 422
    visited = []

    def run(archive, out, *, on_fit=None):
        visited.append(archive)
        on_fit([len(visited)], None, ("DRONE_A", "DRONE_B", "SAT_A", "GROUND_A"))
        if archive.read_bytes() != b"fixture":
            raise ValueError("private input")
        out.mkdir()
        (out / "index.json").write_text('{"ready": true}')
        (out / "CAL01-18.json").write_text('{"step": 18}')
        (out / "Fireline-Blackout.zip").write_bytes(b"forecast")

    monkeypatch.setattr(blackout_run, "run", run)
    response = client.post("/api/blackout/run", headers=headers, content=b"fixture")
    assert response.json() == {"ready": True, "exportable": True, "trial_mode": "CAL01"}
    result = client.post("/api/blackout/run", headers=headers, content=b"invalid")
    assert result.status_code == 422 and "private input" not in result.text
    assert server._trial_calibration.models == [1]
    assert client.get("/api/blackout/CAL01/18").json()["step"] == 18
    assert client.get("/api/blackout/export").content == b"forecast"
    assert all(not f.parent.exists() for f in visited)
    assert not list(tmp_path.iterdir())
