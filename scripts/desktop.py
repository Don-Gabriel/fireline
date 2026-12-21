"""Entry point for the optional Windows bundle. Preserve local records between launches."""
import multiprocessing
import os
import sys
from pathlib import Path


def main():
    multiprocessing.freeze_support()
    profile = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Fireline"
    profile.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("FIRELINE_DB", str(profile / "incidents.sqlite"))
    os.environ.setdefault("FIRELINE_LIVE_CACHE", str(profile / "forecast.json"))
    os.environ.setdefault("FIRELINE_FIRMS_CACHE", str(profile / "firms.json"))
    os.environ.setdefault("FIRELINE_BLACKOUT_DIR", str(Path(sys.executable).parent / "blackout"))
    from fireline.__main__ import main as serve
    serve()


if __name__ == "__main__":
    main()
