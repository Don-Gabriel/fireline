"""Re-make every published result that comes from running fires, from the frozen models, with one command.

    python scripts/reproduce.py                 # every step, about a quarter of an hour on 12 processes
    python scripts/reproduce.py --list          # what the steps are
    python scripts/reproduce.py --only real baselines evidence

Each step is one command with fixed arguments and fixed seeds, so the same code gives the same files. The run is
written to data/results/reproduce.json: the versions, and for each step the commit it ran on, the command, the time
it took and the SHA-256 of what it wrote. For each table of runs it also keeps a SHA-256 taken without the timing columns:
that value is the same every time the same code is run, and --check compares a new run with the record instead of
replacing it. Works offline.

Not re-made here, and why:
  the models in data/model/       they are frozen (scripts/freeze_models.py); re-training is a different act
  the briefing-writer check       it calls a hosted model and needs a key and a connection (scripts/copilot_eval.py)
  the growth check, by default    it takes 12 minutes and uses no units, so nothing about the response changes it;
                                  run it with --only growth
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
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
         "cmd": ["scripts/validate_growth.py"], "writes": ["outputs/growth_validation.json"], "optional": True},
        {"key": "evidence", "what": "Collect everything into the file the evidence page and the documents read",
         "cmd": ["scripts/build_evidence.py"], "writes": ["data/results/evidence.json"]},
    ]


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
    ap.add_argument("--only", nargs="+", default=None, help="run these steps only, by key")
    ap.add_argument("--list", action="store_true", help="show the steps and stop")
    ap.add_argument("--check", action="store_true",
                    help="compare the tables this run makes with the record, and leave the record as it is")
    args = ap.parse_args()
    todo = steps(args.jobs)
    if args.list:
        for s in todo:
            print(f"{s['key']:14s} {s['what']}\n{'':14s} python {' '.join(s['cmd'])}")
        return 0
    known = {s["key"] for s in todo}
    if args.only and set(args.only) - known:
        print(f"No such step: {', '.join(sorted(set(args.only) - known))}. Steps: {', '.join(s['key'] for s in todo)}.")
        return 2
    todo = [s for s in todo if (s["key"] in args.only if args.only else not s.get("optional"))]

    import numpy
    import scipy
    record_path = ROOT / "data" / "results" / "reproduce.json"
    record = json.loads(record_path.read_text(encoding="utf-8")) if record_path.exists() else {"steps": {}}
    commit, dirty = git("rev-parse", "HEAD"), bool(git("status", "--porcelain", "--", "fireline", "scripts"))
    record.update(python=platform.python_version(), numpy=numpy.__version__, scipy=scipy.__version__,
                  machine=f"{platform.system()} {platform.machine()}", processes=args.jobs)
    OUT.mkdir(exist_ok=True)
    started = time.perf_counter()
    differ = 0
    for s in todo:
        print(f"\n== {s['key']}: {s['what']}", flush=True)
        t0 = time.perf_counter()
        done = subprocess.run([sys.executable, *s["cmd"]], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        seconds = time.perf_counter() - t0
        (OUT / f"reproduce_{s['key']}.txt").write_text(done.stdout + done.stderr, encoding="utf-8")
        if done.returncode != 0:
            print(done.stdout[-2000:], done.stderr[-4000:])
            print(f"Step {s['key']} failed after {seconds:.0f} s. Nothing later was run. Its output is in outputs/reproduce_{s['key']}.txt.")
            return 1
        first = done.stdout.strip().splitlines()[0] if done.stdout.strip() else ""
        if args.check:
            was = record["steps"].get(s["key"], {}).get("results", {})
            for w in s["writes"]:
                if (ROOT / w).suffix == ".csv":
                    same = was.get(w) == results_sha256(ROOT / w)
                    differ += 0 if same else 1
                    print(f"   {w}: {'the same results as the record' if same else 'DIFFERENT from the record'}")
            print(f"   {seconds:.0f} s   {first}", flush=True)
            continue
        record["steps"][s["key"]] = {"commit": commit, "uncommitted_changes": dirty, "what": s["what"], "command": "python " + " ".join(s["cmd"]), "seconds": round(seconds, 1),
                                     "finished": time.strftime("%Y-%m-%d %H:%M:%S %z"),
                                     "files": {w: sha256(ROOT / w) for w in s["writes"] if (ROOT / w).exists()},
                                     "results": {w: results_sha256(ROOT / w) for w in s["writes"]
                                                 if (ROOT / w).exists() and (ROOT / w).suffix == ".csv"}}
        print(f"   {seconds:.0f} s   {first}", flush=True)
    if args.check:
        print(f"\n{len(todo)} steps in {time.perf_counter() - started:.0f} s. Tables that differ from the record: {differ}.")
        return 1 if differ else 0
    record["last_run"] = {"steps": [s["key"] for s in todo], "seconds": round(time.perf_counter() - started, 1),
                          "finished": time.strftime("%Y-%m-%d %H:%M:%S %z")}
    record_path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(f"\n{len(todo)} steps in {time.perf_counter() - started:.0f} s. The record is in {record_path.relative_to(ROOT).as_posix()}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
