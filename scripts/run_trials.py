"""Run the paired protocol, keeping the participant archive and model in memory only."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import itertools
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

from fireline import trials
from scripts import trial_report as stats

OUT = ROOT / "outputs/trials"


def init(calibration, supplemental):
    global model, methods
    model, methods = calibration, "all" if supplemental else "edge"


def evaluate(case):
    site, seed, factor, (turn, outage) = case
    return trials.run_trial(site, seed, turn, outage, factor, model, frames=False, method=methods)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?")
    parser.add_argument("--workers", type=int, choices=range(1, 13), default=4)
    parser.add_argument("--report-only", action="store_true", help="use the complete local JSONL file")
    parser.add_argument("--terrain", action="store_true", help="run the separate three-way comparison")
    parser.add_argument("--check", action="store_true", help="compare to the public results")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    results = ROOT / "data/results"
    if args.out.resolve() == results.resolve():
        parser.error("Choose an output directory separate from the public results.")
    args.out.mkdir(parents=True, exist_ok=True)
    record = "terrain_trials" if args.terrain else "trials"
    path = args.out / ("terrain.jsonl" if args.terrain else "paired.jsonl")
    if not args.report_only:
        if not args.archive:
            parser.error("Supply the participant ZIP or use --report-only.")
        calibration = trials.calibrate(args.archive)
        seeds = stats.TERRAIN_SEEDS if args.terrain else stats.SEEDS
        conditions = stats.TERRAIN_CONDITIONS if args.terrain else stats.CONDITIONS
        cases = list(itertools.product(trials.SITES, seeds, stats.FACTORS, conditions))
        temporary = path.with_suffix(".part")
        with ProcessPoolExecutor(args.workers, initializer=init, initargs=(calibration, args.terrain)) as pool:
            with temporary.open("w", encoding="utf-8", newline="\n") as out:
                for i, row in enumerate(pool.map(evaluate, cases), 1):
                    out.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
                    if i % 18 == 0:
                        print(f"{i}/{len(cases)} pairs", flush=True)
                        out.flush()
        temporary.replace(path)
    summary, markdown = ((stats.terrain_summary, stats.terrain_markdown) if args.terrain
                         else (stats.summary, stats.markdown))
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    report = summary(rows)
    (args.out / f"{record}.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                          encoding="utf-8", newline="\n")
    (args.out / f"{record}.md").write_text(markdown(report), encoding="utf-8", newline="\n")
    if args.check:
        expected = json.loads((results / f"{record}.json").read_text(encoding="utf-8"))
        expected_rows = [json.loads(line) for line in (results / path.name).read_text().splitlines()]
        if rows != expected_rows or report != expected:
            raise SystemExit("Results differ from the public record")
        print(f"All {len(rows)} rows and the summary match.")
    print(json.dumps(report["primary"], indent=2))


if __name__ == "__main__":
    main()
