"""The trained models and tuned values must stay as they were frozen. See docs/TEST_PROTOCOL.md."""
import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("freeze_models", ROOT / "scripts" / "freeze_models.py")
freeze = importlib.util.module_from_spec(spec)
spec.loader.exec_module(freeze)


def frozen() -> dict:
    return json.loads(freeze.FROZEN.read_text(encoding="utf-8"))


def test_working_tree_matches_the_freeze():
    assert freeze.differences(frozen(), freeze.snapshot()) == []


def test_a_changed_parameter_is_caught():
    now = freeze.snapshot()
    changed = copy.deepcopy(now)
    changed["parameters"]["fuel_bed"]["r_ref"] = now["parameters"]["fuel_bed"]["r_ref"] * 2
    found = freeze.differences(frozen(), changed)
    assert any("fuel_bed.r_ref" in line for line in found)


def test_a_changed_model_file_is_caught():
    now = freeze.snapshot()
    changed = copy.deepcopy(now)
    path = next(iter(changed["model_files"]))
    changed["model_files"][path]["sha256"] = "0" * 64
    assert freeze.differences(frozen(), changed) == [f"model file changed: {path}"]


def test_the_freeze_covers_the_risk_model_and_the_spread_rate():
    f = frozen()
    assert any(p.endswith("risk_lgbm.txt") for p in f["model_files"])
    assert f["parameters"]["fuel_bed"]["r_ref"] == 1.0
    assert f["parameters"]["grid"] == {"rows": 64, "cols": 64, "cell_m": 100.0, "dt_min": 10.0}
