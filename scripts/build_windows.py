"""Build the Windows desk from a clean run environment with PyInstaller installed.

Generated files stay under outputs/. Package only versioned terrain, models, measurements
and the exported frontend. Never bundle a weather cache, database or private input folder.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "windows"


def main():
    if sys.platform != "win32":
        raise SystemExit("Build this program on Windows with a Windows Python installation.")
    OUT.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "PyInstaller", "--onefile", "--console", "--noconfirm",
           "--noupx", "--name", "Fireline", "--paths", str(ROOT), "--distpath", str(OUT),
           "--specpath", str(OUT), "--workpath", str(OUT / "build"),
           "--collect-binaries", "lightgbm", "--collect-all", "rasterio",
           "--collect-data", "reportlab", "--collect-submodules", "uvicorn",
           "--exclude-module", "pytest", "--exclude-module", "tkinter"]
    files = subprocess.check_output(["git", "ls-files", "-z", "data/real", "data/model",
                                     "data/results", "web/out"], cwd=ROOT).decode().split("\0")
    for rel in files:
        if rel:
            cmd.extend(["--add-data", f"{ROOT / rel};{Path(rel).parent}"])
    subprocess.run(cmd + [str(ROOT / "scripts/desktop.py")], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
