"""Time two complete daily maps from a real saved response and from the offline archive."""
from __future__ import annotations

import json
import platform
import sys
from datetime import datetime
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline import live  # noqa: E402
from fireline.bulletin import bulletin  # noqa: E402

WHEN = datetime(2026, 12, 20, 12)
FIXTURE = "tests/data/open_meteo_forecast.json"
START = "<!-- bulletin-timing -->"
END = "<!-- /bulletin-timing -->"


def measure(mode, repeats=11):
    result = bulletin(WHEN)  # load the model, weather and static layers before timing
    if result["mode"] != mode or len(result["days"]) != 2:
        raise RuntimeError(f"Expected two days in {mode} mode")
    times = []
    for _ in range(repeats):
        start = perf_counter()
        current = bulletin(WHEN)
        times.append(round(1000 * (perf_counter() - start), 3))
        if current != result:
            raise RuntimeError("The map changed on identical inputs")
    return dict(times_ms=times, median_ms=median(times), dates=[d["date"] for d in result["days"]],
                points=result["points"])


def markdown(result):
    forecast, replay = result["forecast"], result["replay"]
    return "\n".join([START, "### Time per bulletin", "",
                      f"On {result['system']} with Python {result['python']}, the median was "
                      f"**{forecast['median_ms']:.1f} ms** from the cached {forecast['points']}-point Open-Meteo forecast "
                      f"and **{replay['median_ms']:.1f} ms** for the archived replay. Each figure covers two maps, "
                      "ten ranked blocks per day and their explanations. The measurements exclude the initial model "
                      "and file loads, HTTP, browser rendering and weather downloads.", "",
                      f"Run `python scripts/benchmark_bulletin.py` for {len(forecast['times_ms'])} warm calls per mode "
                      "using the [saved forecast](../tests/data/open_meteo_forecast.json) and an isolated empty cache. "
                      "The [timing record](../data/results/bulletin_timing.json) includes each observation. "
                      "Times depend on the machine and its other workloads.", END])


def main():
    response = json.loads((ROOT / FIXTURE).read_text(encoding="utf-8"))
    original = live.CACHE
    with TemporaryDirectory() as folder:
        try:
            live.CACHE = Path(folder) / "forecast.json"
            live.save(live.check(response["raw"], response["points"]), datetime(2026, 12, 20, 3, 47))
            forecast = measure("forecast")
            live.CACHE = Path(folder) / "missing.json"
            replay = measure("replay")
        finally:
            live.CACHE = original
    result = dict(system=f"{platform.system()} {platform.machine()}".strip(), python=platform.python_version(),
                  fixture=FIXTURE, forecast=forecast, replay=replay)
    doc = ROOT / "docs/RISK_MODEL.md"
    text = doc.read_text(encoding="utf-8")
    if START in text:
        text = text.split(START)[0] + markdown(result) + text.split(END)[1]
    else:
        text = text.rstrip() + "\n\n" + markdown(result) + "\n"
    (ROOT / "data/results/bulletin_timing.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    doc.write_text(text, encoding="utf-8", newline="\n")
    print(markdown(result))


if __name__ == "__main__":
    main()
