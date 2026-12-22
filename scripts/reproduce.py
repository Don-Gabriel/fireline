"""Re-make every published result that comes from running fires, from the frozen models, with one command.

    python scripts/reproduce.py                 # every step, about a quarter of an hour on 12 processes
    python scripts/reproduce.py --list          # what the steps are
    python scripts/reproduce.py --only real baselines
    python scripts/reproduce.py --all --check  # all offline benchmarks in a disposable copy

Each step is one command with fixed arguments and fixed seeds, so the same code gives the same files. The run is
written to data/results/reproduce.json: the versions, and for each step the commit it ran on, the command, the time
it took and the SHA-256 of what it wrote. For each table of runs it also keeps a SHA-256 taken without the timing columns:
that value is the same every time the same code is run, and --check compares a new run with the record instead of
replacing it. Works offline.

Excluded from the default rebuild:
  the models in data/model/       they are frozen (scripts/freeze_models.py); re-training is a different act
  the briefing-writer check       it calls a hosted model and needs a key and a connection (scripts/copilot_eval.py)
  the growth check, by default    it takes 12 minutes and uses no units, so nothing about the response changes it;
                                  run it with --only growth
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
SITES = ["masinagudi", "ooty", "coonoor", "mukurthi"]


def steps(jobs: int) -> list[dict]:
    card = ["scripts/scorecard.py"]
    real = card + ["--sites", *SITES, "--seeds", "20", "--jobs", str(jobs)]
    made = card + ["--jobs", str(jobs)]
    return [
        {"key": "real", "what": "Real terrain: nobody acts, nearest flame, minimum cut, and the planner with a part removed",
         "cmd": real + ["--ablations", "--out", "outputs/scorecard_real_v4.csv"], "writes": ["outputs/scorecard_real_v4.csv"]},
        {"key": "baselines", "what": "Real terrain: the four baselines against minimum cut",
         "cmd": real + ["--out", "outputs/scorecard_real_six.csv"], "writes": ["outputs/scorecard_real_six.csv"]},
        {"key": "risk_ignition", "what": "Real terrain: fires started where the risk model expects them",
         "cmd": real + ["--conditions", "dry_day", "worst_days", "two_fires", "--ignition", "risk",
                        "--out", "outputs/scorecard_real_riskign_v2.csv"], "writes": ["outputs/scorecard_real_riskign_v2.csv"]},
        {"key": "double", "what": "Real terrain: every spread rate doubled",
         "cmd": real + ["--spread", "2.0", "--out", "outputs/scorecard_real_spread2.csv"], "writes": ["outputs/scorecard_real_spread2.csv"]},
        {"key": "half", "what": "Real terrain: every spread rate halved",
         "cmd": real + ["--spread", "0.5", "--out", "outputs/scorecard_real_spread05.csv"], "writes": ["outputs/scorecard_real_spread05.csv"]},
        {"key": "station", "what": "Where the units wait: the built-up block, the risk-weighted cell, an even spread",
         "cmd": ["scripts/risk_link_experiment.py", "--jobs", str(jobs)],
         "writes": ["outputs/risk_link.csv", "outputs/risk_link.json", "docs/RISK_LINK.md"]},
        {"key": "generated", "what": "Generated terrain, 60 fires per condition (no roads: must not change)",
         "cmd": made + ["--seeds", "60", "--conditions", "steady", "windshift", "second_ignition", "severe", "--ablations",
                        "--out", "outputs/scorecard_v5_60.csv"], "writes": ["outputs/scorecard_v5_60.csv"]},
        *[{"key": f"crews{n}", "what": f"Generated terrain with {n} ground crews",
           "cmd": made + ["--seeds", "30", "--conditions", "steady", "severe", "--crews", str(n),
                          "--out", f"outputs/scorecard_crews{n}.csv"], "writes": [f"outputs/scorecard_crews{n}.csv"]} for n in (2, 6, 8)],
        {"key": "timing", "what": "How long a plan takes, on one process so that the times are not shared",
         "cmd": card + ["--seeds", "10", "--conditions", "steady", "severe", "--jobs", "1", "--out", "outputs/scorecard_timing.csv"],
         "writes": ["outputs/scorecard_timing.csv"]},
        {"key": "growth", "what": "Simulated growth against 393 fires seen twice by satellite (slow; not in the default run)",
         "cmd": ["scripts/validate_growth.py", "--workers", str(jobs)], "writes": ["outputs/growth_validation.json"], "optional": True},
        {"key": "evidence", "what": "Collect everything into the file the evidence page and the documents read",
         "cmd": ["scripts/build_evidence.py"], "writes": ["data/results/evidence.json"]},
    ]


def check_steps(jobs: int) -> list[dict]:
    """The extra experiments may train models or write reports. Only run them on disposable files."""
    plan = steps(jobs)
    evidence = plan.pop()
    workers = ["--jobs", str(jobs)]

    def experiment(key, script, output, what, args=()):
        return {"key": key, "what": what, "cmd": [f"scripts/{script}.py", *args], "writes": [output]}

    return [
        {"key": "freeze", "what": "Verify frozen models and settings", "cmd": ["scripts/freeze_models.py"], "writes": []},
        *plan,
        experiment("coordination", "coordination", "data/results/coordination.json", "Unit time and duplicate orders", workers),
        experiment("gap", "gap", "data/results/gap.json", "Lower bound, exact search and action cost", workers),
        experiment("district", "district_benchmark", "data/results/district.json", "Twenty additional locations", workers),
        experiment("robust", "robust_scorecard", "data/results/robust.json", "Replay the doubled-rate first order", workers),
        experiment("spread", "spread_correction", "outputs/spread_correction.json", "Rainfall correction experiment", workers),
        experiment("bulletin", "benchmark_bulletin", "data/results/bulletin_timing.json", "Time two maps from offline fixtures"),
        experiment("calibration", "calibration", "data/results/calibration.json", "Rolling-year calibration and persistence"),
        # These builders also replace model files. Keep them after every use of the frozen models.
        experiment("risk", "build_risk_model", "outputs/risk_metrics.json", "Public risk and data quality evaluation"),
        experiment("portable", "build_portable_risk_model", "data/model/risk_portable.json", "Portable risk evaluation"),
        evidence,
    ]


def same_summary(key: str, expected: dict, actual: dict) -> bool:
    """Ignore non-reproducible clocks and provenance, retaining counts and all measurements."""
    def normalise(data):
        d = deepcopy(data)
        if key in {"growth", "portable", "evidence"}:
            d.pop("written", None)
        if key in {"growth", "risk"}:
            d.pop("seconds", None)
        if key in {"gap", "coordination"}:
            d.pop("commit", None)
        if key == "evidence":
            d.pop("sources", None)
            for field in ("seconds", "written"):
                d.get("growth", {}).pop(field, None)
            for field in ("plan_ms_mean", "plan_ms_max", "run_s"):
                d.get("timing", {}).pop(field, None)
        if key == "bulletin":
            for field in ("system", "python"):
                d.pop(field, None)
            for mode in ("forecast", "replay"):
                sample = d[mode]
                sample["n"] = len(sample.pop("times_ms"))
                sample.pop("median_ms")
        return d

    def same(a, b):
        if type(a) is not type(b):
            return False
        if isinstance(a, dict):
            return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
        if isinstance(a, list):
            return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
        if isinstance(a, float):
            # Undefined containment times in the historical records are NaN.
            return (math.isnan(a) and math.isnan(b)) or math.isclose(a, b, abs_tol=1e-9, rel_tol=0)
        return a == b

    return same(normalise(expected), normalise(actual))


def prepare_check(work: Path, todo: list[dict]) -> None:
    """Copy the public inputs only. No live caches, incident records, .env or generated reports."""
    for pattern in ("scripts/*.py", "fireline/*.py", "data/real/*", "data/model/*",
                    "data/results/inputs/*.json", "data/results/reproduce.json",
                    "docs/DATA_QUALITY.md", "docs/RISK_MODEL.md", "tests/data/open_meteo_forecast.json"):
        for src in ROOT.glob(pattern):
            if src.is_file():
                dest = work / src.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
    (work / "outputs").mkdir()
    (work / "data/results").mkdir(parents=True, exist_ok=True)
    # A partial check can consume a prior table. A full check always starts with empty outputs.
    keys = {s["key"] for s in todo}
    required = set()
    if keys & {"gap", "coordination"}:
        required.add("baselines")
    if "robust" in keys:
        required.add("double")
    if "evidence" in keys:
        required.update(s["key"] for s in steps(1) if not s.get("optional"))
    for step in steps(1):
        if step["key"] in required - keys:
            for name in step["writes"]:
                if name.startswith("outputs/") and (ROOT / name).is_file():
                    shutil.copyfile(ROOT / name, work / name)


def run_checks(todo: list[dict], record: dict) -> int:
    """Run the real programs in isolation, comparing output with the untouched published files."""
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="fireline-replay-") as tmp:
        work = Path(tmp)
        prepare_check(work, todo)
        for step in todo:
            key = step["key"]
            print(f"\n== {key}: {step['what']}", flush=True)
            start = time.perf_counter()
            before = {p: p.stat().st_mtime_ns for name in step["writes"] if (p := work / name).is_file()}
            env = {**os.environ, "PYTHONUTF8": "1", "FIRELINE_OFFLINE": "1"}
            if key == "risk":
                # The historical logistic baseline is sensitive to BLAS reduction order.
                # Match the original OpenBLAS setting in this child process only.
                env["OPENBLAS_NUM_THREADS"] = "16"
            done = subprocess.run([sys.executable, *step["cmd"]], cwd=work, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", env=env)
            if done.returncode:
                print(done.stdout[-2000:], done.stderr[-4000:])
                print(f"Step {key} failed. The published results are unchanged.")
                return 1
            for name in step["writes"]:
                fresh = work / name
                if not fresh.is_file() or fresh.stat().st_mtime_ns == before.get(fresh):
                    print(f"Missing output from {key}: {name}")
                    return 1
                if fresh.suffix == ".csv":
                    recorded = record["steps"].get(key, {}).get("results", {}).get(name)
                    same = recorded == results_sha256(fresh)
                elif fresh.suffix == ".json":
                    reference = ROOT / name
                    if key in {"risk", "growth", "spread"}:
                        reference = ROOT / "data/results/inputs" / fresh.name
                    if key == "station":
                        reference = ROOT / "data/results/evidence.json"
                    if not reference.is_file():
                        print(f"Missing reference for {key}: {reference.relative_to(ROOT)}")
                        return 1
                    expected = json.loads(reference.read_text(encoding="utf-8"))
                    actual = json.loads(fresh.read_text(encoding="utf-8"))
                    same = same_summary(key, expected["link"] if key == "station" else expected, actual)
                    if key == "evidence":
                        print("Report sources:", actual["sources"])
                        print("Measured timing:", actual["timing"])
                    if key == "bulletin":
                        print("Median ms:", {m: actual[m]["median_ms"] for m in ("forecast", "replay")})
                else:  # The accompanying Markdown is regenerated with a fresh timestamp.
                    continue
                if not same:
                    print(f"DIFFERENT from the record: {name}")
                    return 1
            print(f"   Matched in {time.perf_counter() - start:.1f} s", flush=True)
    print(f"\nMatched {len(todo)} steps in {time.perf_counter() - started:.1f} s. Published files unchanged.")
    return 0


CLOCK = ["run_s", "plan_ms", "plan_ms_max"]            # how long things took: the only columns that differ between two runs


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def results_sha256(path: Path) -> str | None:
    """SHA-256 of a table of runs without its timing columns. The same code gives the same value on every run."""
    if path.suffix != ".csv":
        return None
    import pandas as pd
    df = pd.read_csv(path)
    df = df.drop(columns=[c for c in CLOCK if c in df.columns])
    return hashlib.sha256(df.round(9).to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest()


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--jobs", type=int, default=12, help="processes for the runs that can be shared out")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--only", nargs="+", default=None, help="run these steps only, by key")
    group.add_argument("--all", action="store_true", help="include all offline experiments in an isolated check")
    ap.add_argument("--list", action="store_true", help="show the steps and stop")
    ap.add_argument("--check", action="store_true",
                    help="rerun in a temporary directory and compare CSV and JSON results with published records")
    args = ap.parse_args()
    if args.jobs < 1:
        ap.error("--jobs must be positive")
    check = args.all or args.check
    todo = check_steps(args.jobs) if args.all or (args.only and check) else steps(args.jobs)
    if args.list:
        for s in todo:
            print(f"{s['key']:14s} {s['what']}\n{'':14s} python {' '.join(s['cmd'])}")
        return 0
    known = {s["key"] for s in todo}
    if args.only and set(args.only) - known:
        print(f"No such step: {', '.join(sorted(set(args.only) - known))}. Steps: {', '.join(s['key'] for s in todo)}.")
        return 2
    todo = [s for s in todo if (s["key"] in args.only if args.only else args.all or not s.get("optional"))]
    record_path = ROOT / "data" / "results" / "reproduce.json"
    record = json.loads(record_path.read_text(encoding="utf-8")) if record_path.exists() else {"steps": {}}
    if check:
        return run_checks(todo, record)

    import numpy
    import scipy
    commit, dirty = git("rev-parse", "HEAD"), bool(git("status", "--porcelain", "--", "fireline", "scripts"))
    record.update(python=platform.python_version(), numpy=numpy.__version__, scipy=scipy.__version__,
                  machine=f"{platform.system()} {platform.machine()}", processes=args.jobs)
    OUT.mkdir(exist_ok=True)
    started = time.perf_counter()
    for s in todo:
        print(f"\n== {s['key']}: {s['what']}", flush=True)
        t0 = time.perf_counter()
        done = subprocess.run([sys.executable, *s["cmd"]], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"})
        seconds = time.perf_counter() - t0
        (OUT / f"reproduce_{s['key']}.txt").write_text(done.stdout + done.stderr, encoding="utf-8")
        if done.returncode != 0:
            print(done.stdout[-2000:], done.stderr[-4000:])
            print(f"Step {s['key']} failed after {seconds:.0f} s. Nothing later was run. Its output is in outputs/reproduce_{s['key']}.txt.")
            return 1
        first = done.stdout.strip().splitlines()[0] if done.stdout.strip() else ""
        record["steps"][s["key"]] = {"commit": commit, "uncommitted_changes": dirty, "what": s["what"], "command": "python " + " ".join(s["cmd"]), "seconds": round(seconds, 1),
                                     "finished": time.strftime("%Y-%m-%d %H:%M:%S %z"),
                                     "files": {w: sha256(ROOT / w) for w in s["writes"] if (ROOT / w).exists()},
                                     "results": {w: results_sha256(ROOT / w) for w in s["writes"]
                                                 if (ROOT / w).exists() and (ROOT / w).suffix == ".csv"}}
        print(f"   {seconds:.0f} s   {first}", flush=True)
    record["last_run"] = {"steps": [s["key"] for s in todo], "seconds": round(time.perf_counter() - started, 1),
                          "finished": time.strftime("%Y-%m-%d %H:%M:%S %z")}
    record_path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(f"\n{len(todo)} steps in {time.perf_counter() - started:.0f} s. The record is in {record_path.relative_to(ROOT).as_posix()}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
