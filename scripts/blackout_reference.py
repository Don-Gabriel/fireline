"""Run the frozen reference simulation separately from Blackout packet inference.

    python scripts/blackout_reference.py --zip PATH
    python scripts/blackout_reference.py --zip PATH --check

Reads only three core_reference members, never transitions, packet data or labels.
Converted input files, exact results and machine timings stay in ignored outputs.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import evaluate_on_organisers as protocol, freeze_models  # noqa: E402
from fireline import blackout, coordination, ingest  # noqa: E402

OUT = ROOT / "outputs" / "blackout-reference"
REPORT = ROOT / "docs" / "ORGANISERS_TEST.md"
STEPS = 96
LAYERS = ("elevation", "density", "moisture")
MAPPING = {
    "layers": {k: {"file": k + ".npy"} for k in LAYERS},
    "weather": {"file": "weather.csv", "time": "time", "wind_speed": {"column": "wind_speed"},
                "wind_from": {"column": "wind_from"}},
    "units": {"file": "units.csv", "id": "unit_id", "kind": "kind", "row": "row", "col": "col",
              "speed": {"column": "speed_m_per_min", "scale": .1},
              "capacity": "capacity_cells", "cooldown": "rest_steps"},
    "ignitions": {"file": "ignition.csv", "row": "row", "col": "col"},
}


def hourly_vectors(weather):
    """Average station wind vectors in m/s, keeping the meteorological 'from' convention."""
    w = weather.drop_duplicates()
    if w.duplicated(["station_id", "hour"]).any() or not w.speed_unit.isin(["km/h", "m/s"]).all():
        raise ValueError("Conflicting station hours or unknown wind units")
    speed = w.wind_speed / np.where(w.speed_unit == "km/h", 3.6, 1.)
    theta = np.deg2rad(w.wind_from_deg)
    xy = pd.DataFrame({"east": speed * np.sin(theta), "north": speed * np.cos(theta)})
    by_hour = xy.dropna().groupby(w.hour).mean()
    if len(by_hour) != w.hour.nunique():
        raise ValueError("No valid station for an hour")
    return pd.DataFrame({"time": pd.Timestamp("2000-01-01") + pd.to_timedelta(by_hour.index, unit="h"),
                         "wind_speed": np.hypot(by_hour.east, by_hour.north),
                         "wind_from": np.degrees(np.arctan2(by_hour.east, by_hour.north)) % 360})


def prepare(path: Path, folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    with ZipFile(path) as z:
        raw = {k: z.read(f"core_reference/{k}.csv") for k in ("terrain", "weather", "resources")}
    terrain, weather, units = [pd.read_csv(io.BytesIO(blob)) for blob in raw.values()]
    t = terrain.drop_duplicates().sort_values("cell_id")
    cells = np.arange(4096)
    if (t.cell_id.tolist() != [f"C{i:04d}" for i in cells] or not np.array_equal(t.x_m, cells % 64 * 100)
            or not np.array_equal(t.y_m, cells // 64 * 100) or not t.elevation_unit.isin(["ft", "m"]).all()):
        raise ValueError("Unexpected grid, duplicate cell conflict or unknown elevation units")
    layers = (t.elevation * np.where(t.elevation_unit == "ft", .3048, 1.), t.fuel_density, t.fuel_moisture)
    for layer, values in zip(LAYERS, layers):
        np.save(folder / (layer + ".npy"), values.to_numpy(float).reshape(64, 64))
    winds = hourly_vectors(weather)
    if len(winds) != 24:
        raise ValueError("Expected 24 hourly reference vectors")
    winds.to_csv(folder / "weather.csv", index=False)
    if (len(units) != 6 or not units.unit_id.is_unique or not units.start_cell.str.fullmatch("C[0-9]{4}").all()
            or units.isna().any().any()):
        raise ValueError("Expected six distinct resources with complete constraints")
    unit_cells = units.start_cell.str[1:].astype(int)
    if (unit_cells >= 4096).any():
        raise ValueError("Unit outside grid")
    units = units.assign(kind="crew", row=unit_cells // 64, col=unit_cells % 64,
                         rest_steps=np.ceil(units.cooldown_min / 10).astype(int))
    units.to_csv(folder / "units.csv", index=False)
    # The catalog gives the same starting cell for all bonus cases. Use it exactly once.
    pd.DataFrame([divmod(2015, 64)], columns=["row", "col"]).to_csv(folder / "ignition.csv", index=False)
    (folder / "mapping.json").write_text(json.dumps(MAPPING, indent=2) + "\n", encoding="utf-8")
    loaded = ingest.load(folder, MAPPING, steps=STEPS)
    if loaded.scenarios != {"S1": ([(31, 31)], [])} or len(loaded.units) != len(units):
        raise ValueError("Missing reference ignition or resources after cleaning")
    for raw_unit, (spec, pos) in zip(units.itertuples(), loaded.units):
        if (pos != (raw_unit.row, raw_unit.col) or not np.isclose(spec.speed * 10, raw_unit.speed_m_per_min)
                or spec.capacity != raw_unit.capacity_cells or spec.cooldown_steps != raw_unit.rest_steps):
            raise ValueError("Resource constraint changed during conversion")
    w = weather.drop_duplicates()
    audit = dict(sha256={k: hashlib.sha256(v).hexdigest() for k, v in raw.items()},
                 terrain_rows=len(terrain), terrain_duplicates=len(terrain)-len(t),
                 feet=int((t.elevation_unit == "ft").sum()), weather_rows=len(weather),
                 weather_duplicates=len(weather)-len(w), removed_speed=int(w.wind_speed.isna().sum()),
                 kmh=int((w.speed_unit == "km/h").sum()), rounded_rest=int((units.cooldown_min % 10 != 0).sum()),
                 burnable=int(loaded.land.burnable.sum()), checks=[r.to_dict() for r in loaded.reports])
    loaded.tables["terrain"] = t
    return loaded, audit


def grid_variants(control):
    """Change one input convention per step. The original loaded grid remains intact."""
    t = control.tables["terrain"]
    if not t.land_cover.isin(["grass", "forest", "shrub", "rock"]).all():
        raise ValueError("Unknown reference cover")
    elevation, density, moisture, burnable = map(np.flipud, blackout.terrain_features(t))
    if not all(np.isfinite(a).all() for a in (density, moisture)):
        raise ValueError("Incomplete Blackout terrain after cover imputation")

    # In Blackout, +y points north. The simulator places north at row zero.
    # Rebuild the Landscape so its cached north-facing slope changes sign.
    source = control.land
    north = replace(source, **{name: np.flipud(getattr(source, name))
                               for name in (*LAYERS, "burnable", "passable", "value")})
    if not np.allclose(north.elevation, elevation, rtol=0, atol=1e-9):
        raise ValueError("Elevation conversion differs between terrain loaders")
    start, = control.scenarios["S1"][0]
    ignition = (63 - start[0], start[1])
    if not burnable[ignition]:
        raise ValueError("Reference ignition would be on rock")
    units = [(unit, (63 - row, col)) for unit, (row, col) in control.units]
    aligned = replace(control, land=north, units=units, scenarios={"S1": ([ignition], [])})
    masked = replace(north, burnable=burnable)
    shared = replace(masked, density=density, moisture=moisture)
    return {"control": control, "north": aligned, "masked": replace(aligned, land=masked),
            "blackout": replace(aligned, land=shared)}


def simulate(data):
    """Use the protocol's scenario changes and policies. Measure coordination without changing decisions."""
    base = protocol.Scenario(name="reference", land=data.land, weather=data.weather,
                             ignitions=data.scenarios["S1"][0], units=data.units, steps=STEPS, seed=0,
                             dispatch_delay=protocol.DISPATCH_DELAY, spotting=protocol.Spotting())
    scenarios = {
        "As given": base,
        "Wind turns 90 degrees at two hours":
            replace(base, weather=protocol.turn_wind(base.weather, protocol.SURPRISE_STEP, 90.)),
        "Last ground unit withdrawn at two hours":
            replace(base, events=[(protocol.SURPRISE_STEP, "lose_unit", len(base.units) - 1)]),
        "Dispatch delayed to two hours": replace(base, dispatch_delay=protocol.LATE_DISPATCH),
    }
    results, times = {}, []
    for name, scenario in scenarios.items():
        runs = {}
        for cls in (protocol.NoIntervention, *protocol.BASELINES, protocol.MinCutContainment):
            policy = cls()
            metrics = coordination.measure(scenario, policy)
            if not metrics["contained"]:
                metrics["containment_min"] = None
            runs[policy.name] = metrics
            times.extend(getattr(policy, "plan_ms", []))
        results[name] = runs
        print(f"{name} complete", flush=True)
    return results, times


def response_tables(title, groups):
    lines = [f"### {title}", ""]
    for label, runs in groups.items():
        lines += [f"#### {label}", "",
                  "| Response | Final ha | Contained | Time, min | Actions | Travel, km | Saved ha/action | Idle unit-min | Duplicate orders |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for key, m in runs.items():
            saved = runs[protocol.NONE]["final_ha"] - m["final_ha"]
            per = f"{saved / m['actions']:.2f}" if m["actions"] else "—"
            contained = "yes" if m["contained"] else "no"
            minutes = f"{m['containment_min']:.0f}" if m["contained"] else "—"
            lines.append(f"| {protocol.SHOWN[key]} | {m['final_ha']:.0f} | {contained} | {minutes} | "
                         f"{m['actions']} | {m['travel_km']:.2f} | {per} | {m['idle_min']:.0f} | {m['doubled_orders']} |")
        best = min(protocol.RIVALS, key=lambda k: runs[k]["final_ha"])
        tied = [protocol.SHOWN[k] for k in protocol.RIVALS if runs[k]["final_ha"] == runs[best]["final_ha"]]
        delta = runs[best]["final_ha"] - runs[protocol.MC]["final_ha"]
        comparison = ("Minimum cut tied that area." if delta == 0 else
                      f"Baseline minus minimum cut was {delta:+.0f} ha.")
        lines += ["", f"The lowest baseline area was {runs[best]['final_ha']:.0f} ha "
                  f"({', '.join(tied)}). {comparison}", ""]
    return lines


def markdown(result):
    a, variants = result["audit"], result["variants"]
    lines = ["# PS1 frozen simulation on Blackout reference inputs", "",
             "**Scope.** The bonus archive supplies a reference landscape, fleet and weather. "
             "The main challenge labels are unavailable. This is a synthetic scenario comparison. "
             "It cannot establish blind accuracy or field effectiveness.", "",
             "The [test protocol](TEST_PROTOCOL.md) fixes the models, planner and comparison cases. "
             f"The freeze dated {result['frozen_at']} passed before this run. No model was fitted or tuned. "
             "Only three reference files were read. Historical transitions, calibration labels and blind "
             "packets play no part. Full reference weather is isolated from checkpoint inference.", "",
             "## Input checks", "",
             "| Reference member | SHA-256 |", "|---|---|"]
    lines.extend(f"| {name}.csv | `{digest}` |" for name, digest in a["sha256"].items())
    lines += ["", f"- Terrain had {a['terrain_rows']:,} rows. Removing {a['terrain_duplicates']} exact repeats "
              "left 4,096 unique cells. Coordinates agreed with row-major IDs and 100 m spacing. "
              f"{a['feet']} elevations in feet were multiplied by 0.3048. The frozen density threshold above 0.05 "
              f"marks {a['burnable']:,} cells burnable on the original control.",
              f"- Weather had {a['weather_rows']:,} station hours including {a['weather_duplicates']} exact repeats. "
              f"After deduplication {a['kmh']} entries used km/h. Speeds were converted to m/s, omitting "
              f"{a['removed_speed']} missing measurements from the hourly vector means. The loader interpolates "
              "speed to ten minutes and holds direction until the next hour. The calendar date is a placeholder.",
              "- Six units retain the supplied start cells, speeds and capacities. A speed in m/min divided by "
              "ten gives cells per step. Cooldowns are rounded up to the next full ten-minute interval "
              f"for {a['rounded_rest']} units. All use the frozen crew action and attack rules. No roads are supplied.",
              "- There is one reference start at C2015. Each response gets the same wind, spotting settings, "
              "seed zero and 96 ten-minute steps. Units start after 60 minutes unless specified otherwise.", "",
              "### Loader findings", ""]
    for check in a["checks"]:
        for fault in check["findings"]:
            lines.append(f"- {fault['column']} · {fault['failed']} {fault['check']} · {fault['action']}.")
    lines += ["", "## Grid sensitivity", "",
              "The original control places ascending cell IDs in successive simulator rows. "
              "Blackout assumes positive y "
              "points north. The simulator counts rows south, so the aligned grid maps each cell to "
              "`(63 − y_m / 100, x_m / 100)`. C2015 moves from row 31 to row 32 and stays at column 31. "
              "The mapping applies to terrain, ignition and all six crew starts. Slopes are recomputed. "
              "Meteorological wind bearings stay unchanged. This is a coordinate convention, with no "
              "external georeferencing available to settle the north axis.", "",
              "Each step below changes one assumption. The final step uses [Blackout terrain preparation]"
              "(../fireline/blackout.py) directly. The core simulator keeps its original passability rule, "
              "so nonburnable rock can still be walked across. The density and rock masks were calculated "
              "without using CAL01 truth.", "",
              "| Mapping | Burnable cells | What changed from the previous row |",
              "|---|---:|---|",
              f"| Original control | {a['burnable']:,} | Original rows and density threshold |",
              f"| North | {variants['north']['burnable']:,} | Reflect rows, including all start cells |",
              f"| Rock | {variants['masked']['burnable']:,} | Use the non-rock mask |",
              f"| Blackout grid | {variants['blackout']['burnable']:,} | Use land-cover medians for invalid fuel "
              "and moisture, with a map median fallback |", "",
              "Each response was run on all four mappings. Each entry below shows the final hectares "
              "without a response, followed by the final hectares with minimum cut.", "",
              "| Condition | Original control | North | Rock | Blackout grid |",
              "|---|---:|---:|---:|---:|"]
    all_runs = [result["runs"], *(variants[key]["runs"] for key in ("north", "masked", "blackout"))]
    for label in result["runs"]:
        pairs = [f"{response[label][protocol.NONE]['final_ha']:.0f} / "
                 f"{response[label][protocol.MC]['final_ha']:.0f}" for response in all_runs]
        lines.append(f"| {label} | " + " | ".join(pairs) + " |")
    lines += ["", "## Paired responses", "",
              "Final area includes ground sealed inside a contained line that will still burn. A dash means "
              "containment was not reached or the response took no actions. Idle minutes and duplicate orders "
              "count from dispatch through containment or the end of the run. All mappings include actions "
              "and distance accumulated before a unit was withdrawn. Earlier reports dropped that work. "
              "No asset layer was supplied, so every value-loss total is zero.", ""]
    lines += response_tables("Original control", result["runs"])
    lines += response_tables("Blackout grid", variants["blackout"]["runs"])
    lines += ["## Interpretation and reproduction", "",
              "The wind turn and withdrawal occur at minute 120. If a response contains the fire before "
              "then, its containment time cannot demonstrate adaptation to the change. The "
              "[paired wind and outage trials](TRIALS.md) measure a separate dispatch experiment.", "",
              "One start provides no independent sample for uncertainty intervals. The four cases are "
              "stress tests on that same start. Risk AUC, average precision, top-area shares, observed "
              "burn overlap and arrival-time error require matching main challenge labels. None are "
              "available for this reference run. For checkpoint decisions see [Blackout dispatch](BLACKOUT_DISPATCH.md).",
              "", "Run these commands with the original local archive. The second run checks exact results "
              "and this report. Converted inputs, hashes, full metrics, code revision and wall-clock timings "
              "stay under ignored `outputs/blackout-reference/`. Timings vary and are excluded from comparison.",
              "", "```sh", "python scripts/blackout_reference.py --zip PATH",
              "python scripts/blackout_reference.py --zip PATH --check", "```", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--zip", type=Path, required=True)
    ap.add_argument("--check", action="store_true", help="compare with a previous run")
    args = ap.parse_args()
    start = time.perf_counter()
    frozen = json.loads(freeze_models.FROZEN.read_text(encoding="utf-8"))
    drift = freeze_models.differences(frozen, freeze_models.snapshot())
    if drift:
        raise SystemExit(f"Freeze mismatch: {drift}")
    data, audit = prepare(args.zip, OUT / "input")
    grids = grid_variants(data)
    runs, times = simulate(grids["control"])
    variants = {}
    for key in ("north", "masked", "blackout"):
        print(f"Mapping: {key}", flush=True)
        extra, timings = simulate(grids[key])
        variants[key] = dict(burnable=int(grids[key].land.burnable.sum()), runs=extra)
        times.extend(timings)
    result = freeze_models.plain(dict(frozen_at=frozen["frozen_at"], audit=audit, runs=runs,
                                      variants=variants))
    files = {OUT / "results.json": json.dumps(result, indent=2, allow_nan=False) + "\n", REPORT: markdown(result)}
    for path, content in files.items():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                raise SystemExit(f"Reference replay mismatch: {path.name}")
        else:
            path.write_text(content, encoding="utf-8", newline="\n")
    info = dict(code_commit=protocol.git("rev-parse", "HEAD"), seconds_total=time.perf_counter() - start,
                mean_plan_ms=float(np.mean(times)), plans=len(times))
    (OUT / "run_info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print("Reference replay matched" if args.check else "Reference report written", info)


if __name__ == "__main__":
    main()
