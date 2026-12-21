"""Generate the PS1 Blackout entries locally, including a dated, replayable desk view.

    python scripts/blackout.py PATH_TO_ZIP
    python scripts/blackout.py PATH_TO_ZIP --verify
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline.blackout_run import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT/"outputs/blackout")
    parser.add_argument("--verify", action="store_true", help="repeat in isolation and compare every output byte")
    parser.add_argument("--timing-review", action="store_true",
                        help="also audit scheduled work in a private CSV outside the submission ZIP")
    args = parser.parse_args()
    existing_review = (args.out / "dispatch_timing.csv").is_file()
    if args.verify:
        with TemporaryDirectory() as tmp:
            test = Path(tmp)
            run(args.archive, test, review_timing=args.timing_review or existing_review)
            for f in test.iterdir():
                if f.read_bytes() != (args.out/f.name).read_bytes():
                    raise ValueError(f"Different file: {f.name}")
            print("All Blackout outputs match.")
    else:
        if existing_review and not args.timing_review:
            print("Existing dispatch_timing.csv may be stale. Use --timing-review to refresh it.",
                  file=sys.stderr)
        print(json.dumps(run(args.archive, args.out, review_timing=args.timing_review), indent=2))
        print(args.out / "Fireline-Blackout.zip")


if __name__ == "__main__":
    main()
