"""Record, or check, the frozen state of every trained model and every tuned value.

    python scripts/freeze_models.py            # check the working tree against data/model/FROZEN.json
    python scripts/freeze_models.py --write    # write a new freeze (only before the organisers' data is opened)

The organisers' dataset is for testing only. This file is how we show that nothing was fitted to it:
the freeze is committed and tagged before the data is released, and tests/test_frozen.py fails if a
model file or a tuned value later differs from it. See docs/TEST_PROTOCOL.md.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import inspect
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FROZEN = ROOT / "data" / "model" / "FROZEN.json"
MODEL_DIR = ROOT / "data" / "model"
TRAINING_DIR = ROOT / "data" / "real"


TEXT = {".txt", ".json", ".csv", ".md", ".py", ".yaml", ".yml"}


def sha256(path: Path) -> str:
    """SHA-256 of a file. Text files are hashed with Unix line endings, so that a Windows working copy
    and a fresh clone (git stores them with LF) give the same value."""
    data = path.read_bytes()
    if path.suffix.lower() in TEXT:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def plain(v):
    """A JSON-safe copy: tuples become lists, NumPy numbers become Python numbers."""
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        return {k: plain(x) for k, x in dataclasses.asdict(v).items()}
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        return v.item()
    return v


def defaults(fn) -> dict:
    """The default value of every keyword of a constructor."""
    return {name: plain(p.default) for name, p in inspect.signature(fn).parameters.items()
            if name != "self" and p.default is not inspect.Parameter.empty}


def files(folder: Path, skip=("FROZEN.json",)) -> dict:
    out = {}
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.name not in skip and "_parts" not in p.parts:
            out[p.relative_to(ROOT).as_posix()] = {"sha256": sha256(p), "bytes": p.stat().st_size}
    return out


def parameters() -> dict:
    """Every value that was chosen or tuned by us and that changes a result."""
    from fireline import realdata, risk
    from fireline.config import FuelBed, GridSpec, Spotting
    from fireline.env import CREW, HELI, ROAD_KMH
    from fireline.mincut import MinCutContainment

    return {
        "units": {"crew": plain(CREW), "helicopter": plain(HELI)},
        "road_speed_kmh": plain(ROAD_KMH),
        "grid": plain(GridSpec()),
        "fuel_bed": plain(FuelBed()),
        "spotting": plain(Spotting()),
        "planner": defaults(MinCutContainment.__init__),
        "land_cover_to_fuel": {"density": plain(realdata.DENSITY), "moisture": plain(realdata.MOISTURE),
                               "settlement_value": plain(realdata.SETTLEMENT_VALUE),
                               "sun_drying": plain(realdata.SUN_DRYING)},
        "risk_model_inputs": plain(list(risk.FEATURES)),
    }


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return ""


def snapshot() -> dict:
    return {
        "rule": "The organisers' dataset is for testing only. Nothing in 'model_files' or 'parameters' may "
                "change after that dataset is opened. See docs/TEST_PROTOCOL.md.",
        "frozen_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "code_commit_before_freeze": git("rev-parse", "HEAD"),
        "model_files": files(MODEL_DIR),
        "parameters": parameters(),
        "training_data_files": files(TRAINING_DIR),
        "code_files": {p.relative_to(ROOT).as_posix(): sha256(p) for p in sorted((ROOT / "fireline").glob("*.py"))},
    }


def differences(frozen: dict, now: dict) -> list[str]:
    """What differs in the parts that must not change. Code and training files are recorded, not enforced."""
    out = []
    for path, rec in frozen["model_files"].items():
        got = now["model_files"].get(path)
        if got is None:
            out.append(f"model file missing: {path}")
        elif got["sha256"] != rec["sha256"]:
            out.append(f"model file changed: {path}")
    for path in now["model_files"]:
        if path not in frozen["model_files"]:
            out.append(f"model file added after the freeze: {path}")

    def walk(a, b, where):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                if k not in a:
                    out.append(f"parameter added after the freeze: {where}{k}")
                elif k not in b:
                    out.append(f"parameter removed: {where}{k}")
                else:
                    walk(a[k], b[k], f"{where}{k}.")
        elif a != b:
            out.append(f"parameter changed: {where.rstrip('.')}: frozen {a!r}, now {b!r}")

    walk(frozen["parameters"], now["parameters"], "")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="write a new freeze instead of checking")
    args = ap.parse_args()
    now = snapshot()
    if args.write:
        FROZEN.write_text(json.dumps(now, indent=1) + "\n", encoding="utf-8")
        print(f"frozen {len(now['model_files'])} model files and {len(now['parameters'])} parameter groups -> {FROZEN.relative_to(ROOT)}")
        return 0
    if not FROZEN.exists():
        print("no freeze recorded; run with --write")
        return 1
    diff = differences(json.loads(FROZEN.read_text(encoding="utf-8")), now)
    for line in diff:
        print(line)
    print("matches the freeze" if not diff else f"{len(diff)} differences from the freeze")
    return 1 if diff else 0


if __name__ == "__main__":
    raise SystemExit(main())
