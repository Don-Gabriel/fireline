"""The bundled exercise is an extract of the actual three orders in the pitch."""
import json
from pathlib import Path


def test_demo_matches_isolated_plans(tmp_path, monkeypatch):
    from fireline import server
    from scripts.build_guided_demo import exercise

    monkeypatch.setattr(server, "_STORE", None)
    monkeypatch.setattr(server, "_VIEWS", {})
    monkeypatch.setenv("FIRELINE_DB", str(tmp_path / "exercise.sqlite"))
    recorded = json.loads((Path(__file__).resolve().parents[1] / "web/src/lib/coonoor.json").read_text())
    assert recorded == exercise()
    assert [frame["area"] for frame in recorded["frames"]] == [12, 6, 7]
    assert [len(frame["crew"]) for frame in recorded["frames"]][1:] == [5, 2]
