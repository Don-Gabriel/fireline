"""Small, offline checks of the replay harness. No real simulation jobs or service calls."""
import csv
import json
import os
from pathlib import Path
import shutil

import pytest

from scripts import build_evidence as evidence, reproduce

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    out = tmp_path / "outputs"
    out.mkdir()
    (tmp_path / "docs").mkdir()
    shutil.copyfile(ROOT / "docs/DATA_QUALITY.md", tmp_path / "docs/DATA_QUALITY.md")
    shutil.copytree(ROOT / "data/results/inputs", tmp_path / "data/results/inputs")
    monkeypatch.setattr(evidence, "ROOT", tmp_path)
    monkeypatch.setattr(evidence, "OUT", out)
    return tmp_path


def stage_small_tables(root):
    # One matched example per condition exercises every aggregation, including severe fleet sizes.
    for step in reproduce.steps(1):
        for name in step["writes"]:
            if not name.endswith(".csv"):
                continue
            conditions = ["severe"] if "real" not in name else [
                "ooty/worst_days", "ooty/crew_lost", "ooty/wind_turn"]
            with (root / name).open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["condition", "strategy", "seed", *evidence.MEASURES, "contained", *reproduce.CLOCK])
                for condition in conditions:
                    for policy in [*evidence.CORE, *evidence.RIVALS[1:]]:
                        writer.writerow([condition, policy, 0, 1, 1, 1, 1, 1, True, .1, .2, .3])
    (root / "outputs/risk_link.json").write_text('{"used": [], "pooled": {}}', encoding="utf-8")


def test_clean_build_keeps_historical_inputs_and_prefers_refresh(workspace):
    stage_small_tables(workspace)
    published = json.loads((ROOT / "data/results/evidence.json").read_text(encoding="utf-8"))
    assert evidence.main() == 0
    output = workspace / "data/results/evidence.json"
    result = json.loads(output.read_text(encoding="utf-8"))
    assert not result["missing"]
    for key in ("risk", "copilot"):
        assert result[key] == published[key]
    assert result["growth"]["all"] == published["growth"]["all"]
    assert result["growth"]["doubled_all"]["n"] == 3  # newly generated, not the published 400
    assert result["sources"]["copilot"] == "data/results/inputs/copilot_eval.json"
    new = {**result["copilot"], "written": "new run"}
    (workspace / "outputs/copilot_eval.json").write_text(json.dumps(new), encoding="utf-8")
    assert evidence.main() == 0
    updated = json.loads(output.read_text(encoding="utf-8"))
    assert updated["sources"]["copilot"] == "outputs/copilot_eval.json"
    assert updated["copilot"] == new
    (workspace / "outputs/copilot_eval.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Incomplete copilot report"):
        evidence.main()
    assert json.loads(output.read_text(encoding="utf-8")) == updated


def test_missing_tables_cannot_replace_published_evidence(workspace):
    output = workspace / "data/results/evidence.json"
    output.write_text('{"published": true}', encoding="utf-8")
    assert evidence.main() == 1
    assert json.loads(output.read_text(encoding="utf-8")) == {"published": True}


def test_full_check_includes_dependencies_and_avoids_online_commands():
    plan = reproduce.check_steps(2)
    keys = [s["key"] for s in plan]
    assert len(keys) == len(set(keys))
    assert {"freeze", "coordination", "gap", "district", "calibration", "robust", "bulletin",
            "spread", "growth", "risk", "portable"} <= set(keys)
    assert keys.index("double") < keys.index("robust")
    assert keys.index("baselines") < keys.index("gap")
    assert keys.index("baselines") < keys.index("coordination")
    assert keys.index("bulletin") < keys.index("risk") < keys.index("evidence")
    assert not any("copilot" in str(s["cmd"]) or "fetch_" in str(s["cmd"]) for s in plan)


def test_results_ignore_only_clock_and_source_metadata():
    old = {"written": "yesterday", "timing": {"runs": 3, "run_s": 4},
           "growth": {"seconds": 65, "all": {"n": 5}}, "copilot": {"passed": 39}}
    current = {**old, "sources": {}, "timing": {"runs": 3, "run_s": 5}, "written": "today"}
    same = reproduce.same_summary
    assert same("evidence", old, current)
    assert not same("evidence", old, {**current, "copilot": {"passed": 40}})
    assert not same("evidence", old, {**current, "missing": ["risk"]})
    assert not same("evidence", old, {**current, "growth": {"all": {"n": 4}}})
    assert not same("evidence", old, {**current, "timing": {"runs": 2, "run_s": 5}})


def test_machine_roundoff_is_distinct_from_a_changed_score():
    same = reproduce.same_summary
    assert same("calibration", {"scores": [.12345]}, {"scores": [.12345000000001]})
    assert not same("calibration", {"scores": [.12345]}, {"scores": [.123451]})
    assert not same("district", {"n": 12345678}, {"n": 12345679})


def test_check_starts_empty_and_has_the_inputs_for_a_clean_checkout(tmp_path):
    plan = reproduce.check_steps(1)
    reproduce.prepare_check(tmp_path, plan)
    assert not list((tmp_path / "outputs").iterdir())
    assert not (tmp_path / "data/results/evidence.json").exists()
    assert not (tmp_path / "data/live").exists()
    assert not (tmp_path / "data/incidents.sqlite").exists()
    assert (tmp_path / "tests/data/open_meteo_forecast.json").is_file()
    for step in plan:
        assert (tmp_path / step["cmd"][0]).is_file()


def test_replay_uses_a_disposable_copy_and_detects_changed_results(tmp_path, monkeypatch):
    # The fake experiment writes exactly where calibration.py writes on a real run.
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    results = tmp_path / "data/results"
    results.mkdir(parents=True)
    record = results / "calibration.json"
    record.write_text('{"observed": 3}', encoding="utf-8")
    (tmp_path / "outputs").mkdir()
    (tmp_path / "outputs/old").touch()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/RISK_MODEL.md").touch()
    command = scripts / "calibration.py"
    step = next(s for s in reproduce.check_steps(1) if s["key"] == "calibration")
    monkeypatch.setattr(reproduce, "ROOT", tmp_path)
    for count, expected in ((3, 0), (2, 1)):
        command.write_text(
            "from pathlib import Path\nassert not Path('outputs/old').exists()\n"
            "Path('docs/RISK_MODEL.md').write_text('changed')\n"
            f"Path('data/results/calibration.json').write_text('{{\"observed\": {count}}}')\n",
            encoding="utf-8",
        )
        assert reproduce.run_checks([step], {}) == expected
        assert record.read_text(encoding="utf-8") == '{"observed": 3}'
        assert not (tmp_path / "docs/RISK_MODEL.md").read_text(encoding="utf-8")
    command.write_text("pass\n", encoding="utf-8")
    assert reproduce.run_checks([step], {}) == 1


def test_only_risk_replay_uses_the_recorded_blas_thread_count(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    monkeypatch.setattr(reproduce, "ROOT", tmp_path)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "data/results/inputs").mkdir(parents=True)
    selected = {s["key"]: s for s in reproduce.check_steps(1)}
    for key, threads in (("risk", "16"), ("calibration", "1")):
        step = selected[key]
        name = step["writes"][0]
        reference = "data/results/inputs/risk_metrics.json" if key == "risk" else name
        (tmp_path / reference).write_text(json.dumps({"threads": threads}), encoding="utf-8")
        (tmp_path / step["cmd"][0]).write_text(
            "import os, json, pathlib\n"
            f"pathlib.Path({name!r}).write_text(json.dumps(dict(threads=os.getenv('OPENBLAS_NUM_THREADS'))))\n",
            encoding="utf-8",
        )
    assert reproduce.run_checks([selected["risk"], selected["calibration"]], {}) == 0
    assert os.environ["OPENBLAS_NUM_THREADS"] == "1"
