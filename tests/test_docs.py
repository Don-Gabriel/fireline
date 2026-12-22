"""The documents: every link to a file leads somewhere, and every result table equals the evidence file."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(script: str):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / script)], capture_output=True, text=True, cwd=ROOT)


def test_every_link_in_the_documents_leads_to_a_file():
    done = run("check_docs.py")
    assert done.returncode == 0, done.stdout[-1500:]


def test_result_tables_in_the_documents_equal_the_evidence_file():
    done = run("doc_tables.py")
    assert done.returncode == 0, done.stdout[-1500:]
    assert "Different from the evidence file: 0" in done.stdout


def test_effort_and_burnover_tables_are_generated_from_records():
    for path, key in (("README.md", "coordination"), ("docs/ROBUST.md", "robust_work")):
        assert f"<!-- table: {key} -->" in (ROOT / path).read_text(encoding="utf-8")
    from scripts import doc_tables
    assert "Idle unit-minutes" in doc_tables.TABLES["coordination"]({})
    assert "Total simulated burnovers" in doc_tables.TABLES["robust_work"]({})
    conditions = doc_tables.TABLES["robust_conditions"]({})
    assert "95% interval" in conditions
    assert len(conditions.strip().splitlines()) == len(doc_tables.ORDER) + 2
