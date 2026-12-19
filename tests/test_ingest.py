"""Reading a dataset we did not make: the stand-in with planted faults, from raw files to a report."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fireline import ingest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def mock(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("organisers_mock")
    spec = importlib.util.spec_from_file_location("make_mock", ROOT / "scripts" / "make_mock_organisers_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    argv, sys.argv = sys.argv, ["make_mock", "--out", str(out)]
    try:
        module.main()
    finally:
        sys.argv = argv
    return out


@pytest.fixture(scope="module")
def loaded(mock):
    return ingest.load(mock, ingest.propose_mapping(mock))


def findings(loaded, name: str) -> dict:
    out = {}
    for rep in loaded.reports:
        if name in rep.name:
            for f in rep.findings:
                out[f["check"]] = out.get(f["check"], 0) + f["failed"]
    return out


def test_every_file_is_recognised(mock):
    inv = {rec["file"]: rec for rec in ingest.inventory(mock)}
    assert not any(name.startswith("_") for name in inv), "files that hold the truth must be ignored"
    assert inv["terrain/elevation_dem.tif"]["kind"] == "grid" and inv["terrain/elevation_dem.tif"]["guess"] == "elevation"
    assert inv["terrain/vegetation_density_pct.csv"]["kind"] == "grid"
    assert inv["terrain/fuel_moisture.json"]["kind"] == "grids"
    assert inv["resources/units.xlsx"]["kind"] == "table" and inv["resources/units.xlsx"]["guess"] == "units"
    assert inv["README_dataset.txt"]["kind"] == "other"
    assert all(len(rec["sha256"]) == 64 for rec in inv.values())


def test_the_proposed_mapping_finds_files_and_units(mock):
    m = ingest.propose_mapping(mock)
    assert m["layers"]["elevation"]["file"] == "terrain/elevation_dem.tif"
    assert m["layers"]["density"] == {"file": "terrain/vegetation_density_pct.csv", "scale": 0.01}
    assert m["layers"]["moisture"]["scale"] == 0.01 and m["layers"]["moisture"]["key"] == "grid"
    assert m["weather"]["wind_speed"]["unit_column"] == "unit"
    assert m["units"]["speed"]["scale"] == pytest.approx(1.66667)
    assert m["units"]["cooldown"]["scale"] == pytest.approx(0.1)


def test_planted_faults_in_the_layers_are_found_and_repaired(mock, loaded):
    planted = json.loads((mock / "_planted.json").read_text())
    truth = np.load(mock / "_truth_layers.npz")
    for name in ("elevation", "density", "moisture"):
        found = findings(loaded, f"layer: {name}")
        assert found["missing cell"] == planted[name]["missing"]
        if "impossible" in planted[name]:
            assert sum(v for k, v in found.items() if k.startswith("outside")) == planted[name]["impossible"]
    assert np.isfinite(loaded.land.elevation).all()
    assert np.sqrt(((loaded.land.elevation - truth["elevation"]) ** 2).mean()) < 2.0          # metres
    assert np.abs(loaded.land.density - truth["density"]).max() < 0.1
    assert np.abs(loaded.land.moisture - truth["moisture"]).max() < 0.01


def test_mixed_wind_units_and_date_formats_are_untangled(mock, loaded):
    found = findings(loaded, "weather")
    assert found["mixed units in one column"] == 5            # six rows in m/s were planted; one is the missing hour
    assert found["duplicate row"] == 3 and found["direction outside 0 to 360"] == 2
    truth = pd.read_csv(mock / "_truth_weather.csv")
    got = loaded.weather.wind_speed[::6][:16]                 # hourly rows, 10-minute steps
    assert np.sqrt(((got - truth["wind_speed"].to_numpy()[:16]) ** 2).mean()) < 0.5
    assert loaded.weather.wind_speed.max() < 20.0, "the 400 km/h spike must not survive"
    assert np.all((loaded.weather.wind_from >= 0) & (loaded.weather.wind_from < 360))


def test_units_and_scenarios_come_out_in_simulator_terms(loaded):
    kinds = [u.kind for u, _ in loaded.units]
    assert kinds.count("ground crew") == 4 and kinds.count("helicopter") == 1      # the repeat and the one off the map are gone
    crew = next(u for u, _ in loaded.units if not u.air)
    heli = next(u for u, _ in loaded.units if u.air)
    assert crew.speed == pytest.approx(3.0, abs=1e-3) and crew.capacity == 12 and crew.cooldown_steps == 2
    assert heli.speed == pytest.approx(15.0, abs=1e-3) and heli.cooldown_steps == 4
    assert sorted(loaded.scenarios) == ["S1", "S2", "S3", "S4", "S5", "S6"]
    first, later = loaded.scenarios["S3"]
    assert len(first) == 1 and later[0][0] == 24 and later[0][1] == "ignite"       # the second fire, four hours in
    assert all(not later for name, (_, later) in loaded.scenarios.items() if name != "S3")


def test_a_layer_in_the_wrong_unit_is_refused(mock):
    m = ingest.propose_mapping(mock)
    del m["layers"]["density"]["scale"]                       # per cent read as a fraction
    with pytest.raises(ValueError, match="Check the unit"):
        ingest.load(mock, m)


def test_the_whole_test_run_repeats_exactly(mock, tmp_path):
    script = str(ROOT / "scripts" / "evaluate_on_organisers.py")
    common = [sys.executable, script, "--data", str(mock), "--steps", "30"]
    assert subprocess.run(common + ["--propose"], capture_output=True, text=True).returncode == 0
    texts = []
    for name in ("a", "b"):
        out = tmp_path / name
        done = subprocess.run(common + ["--out", str(out), "--report", str(out / "REPORT.md")], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr[-800:]
        texts.append(((out / "results.json").read_text(encoding="utf-8"), (out / "REPORT.md").read_text(encoding="utf-8")))
    assert texts[0][0] == texts[1][0], "results differ between two runs on the same files"
    res = json.loads(texts[0][0])
    assert res["matches_the_freeze"] and not res["is_the_organisers_dataset"]
    assert len(res["simulation"]) == 4 and res["simulation"]["as given"]["summary"]["scenarios"] == 6
    assert res["risk_model"]["chosen"] == "no_rain"
    assert "This is not the organisers' data" in texts[0][1]
