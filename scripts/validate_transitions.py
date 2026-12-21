"""Score frozen one-step spread rankings on the participant transition table."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline.config import FuelBed, GridSpec  # noqa: E402
from fireline.physics import directional_spread  # noqa: E402
from scripts import freeze_models  # noqa: E402

MEMBER = "core_reference/historical_transitions.csv"
RECORD = ROOT / "data/results/transitions.json"
SEED, DRAWS = 167, 2000
LABEL = "ignited_next_step"
FIELDS = ["fuel_density", "moisture", "slope_deg", "wind_toward_target_ms", "distance_m", LABEL]


def clean(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Collapse identical records before complete-case exclusion. Never repair a label."""
    if not frame.columns.is_unique or set(frame.columns) != {"scenario_id", *FIELDS}:
        raise ValueError("Unexpected transition columns")
    data = frame.copy()
    data["scenario_id"] = data.scenario_id.astype("string").str.strip().replace("", pd.NA)
    for field in FIELDS:
        data[field] = pd.to_numeric(data[field], errors="raise")
        if not np.isfinite(data[field].dropna()).all():
            raise ValueError(f"Non-finite value in {field}")
    if not data[LABEL].dropna().isin([0, 1]).all():
        raise ValueError("Ignition labels must be binary")
    if ((data.distance_m <= 0).any() or (data.slope_deg.abs() >= 90).any()
            or any(not data[f].dropna().between(0, 1).all() for f in ("fuel_density", "moisture"))):
        raise ValueError("Invalid distance, slope or fuel fractions")
    unique = data.drop_duplicates()
    complete = unique.dropna()
    audit = dict(input_rows=len(frame), duplicates=len(data) - len(unique),
                 incomplete=len(unique) - len(complete), missing_by_column=unique.isna().sum().to_dict(),
                 scenarios_before_exclusion=int(unique.scenario_id.nunique()),
                 excluded_positives=int(unique.loc[unique.isna().any(axis=1), LABEL].sum()))
    return complete.reset_index(drop=True), audit


def scores(d: pd.DataFrame) -> dict[str, np.ndarray]:
    """Rotate each edge to point north. Use the one supplied fuel bed for both endpoints."""
    fuel = FuelBed()
    density, moisture, slope, wind, distance = (d[f].to_numpy(float) for f in FIELDS[:-1])
    rates = directional_spread(
        density=density, moisture=moisture, burnable=density > .05,
        tan_slope=np.tan(np.deg2rad(np.abs(slope))), up_east=np.zeros_like(slope),
        up_north=np.sign(slope), wind_speed_ms=np.abs(wind),
        wind_from_deg=np.where(wind >= 0, 180., 0.), fuel=fuel,
    )
    progress = rates[0] * GridSpec().dt_min / distance
    if not np.isfinite(progress).all():
        raise ValueError("Non-finite spread score")
    # Floating-point cancellation in frozen moisture damping can leave a tiny residue.
    # Keep that arithmetic intact in the primary result and disclose its ranking effect.
    return {"frozen": progress, "fuel_only": density,
            "extinction_ties": np.where(moisture >= fuel.m_ext, 0., progress)}


def _rank_metrics(y, ranks, weight):
    """Pooled AP and AUC at distinct thresholds, with whole-scenario multiplicities.

    The ranks are precomputed once for the bootstrap. Each threshold admits all
    rows tied there together. A positive and negative tied in AUC get half credit.
    """
    pos = np.bincount(ranks, weights=weight * y)
    neg = np.bincount(ranks, weights=weight * (1 - y))
    tp, fp = pos.cumsum(), neg.cumsum()
    ap = (pos * tp / np.maximum(tp + fp, 1)).sum() / tp[-1]
    auc = (neg * (tp - .5 * pos)).sum() / (tp[-1] * fp[-1])
    return np.array([ap, auc])


def evaluate(frame: pd.DataFrame, draws: int = DRAWS) -> dict:
    data, audit = clean(frame)
    y = data[LABEL].to_numpy(int)
    groups, ids = pd.factorize(data.scenario_id, sort=True)
    if len(np.unique(y)) != 2:
        raise ValueError("Evaluation needs both classes after cleaning")
    if len(ids) < 2 or draws < 1:
        raise ValueError("A scenario bootstrap needs at least two scenarios and one draw")
    ranks = {name: np.unique(-values, return_inverse=True)[1] for name, values in scores(data).items()}

    def measure(weight):
        values = {k: _rank_metrics(y, r, weight) for k, r in ranks.items()}
        values["frozen_minus_fuel"] = values["frozen"] - values["fuel_only"]
        return np.stack(list(values.values()))

    estimate = measure(np.ones(len(y), dtype=int))
    rng = np.random.default_rng(SEED)
    boot = []
    positives = np.bincount(groups, weights=y)
    negatives = np.bincount(groups, weights=1 - y)
    for _ in range(draws):
        counts = np.bincount(rng.integers(len(ids), size=len(ids)), minlength=len(ids))
        if counts @ positives and counts @ negatives:
            boot.append(measure(counts[groups]))
    if not boot:
        raise ValueError("No bootstrap draw retained both classes")
    interval = np.quantile(boot, [.025, .975], axis=0)
    metrics = {}
    for i, name in enumerate([*ranks, "frozen_minus_fuel"]):
        metrics[name] = {
            key: {"estimate": round(float(estimate[i, j]), 8),
                  "interval95": interval[:, i, j].round(8).tolist()} for j, key in enumerate(("ap", "auc"))
        }
    wet = data.moisture >= FuelBed().m_ext
    return dict(cleaning=audit, rows=len(y), scenarios=len(ids), positives=int(y.sum()),
                prevalence=round(float(y.mean()), 8), at_or_above_extinction=int(wet.sum()),
                positives_at_or_above_extinction=int(y[wet].sum()), metrics=metrics,
                bootstrap=dict(seed=SEED, draws=draws, valid=len(boot), unit="scenario"))


def from_archive(path: Path, draws: int = DRAWS) -> dict:
    with ZipFile(path) as z:
        if z.namelist().count(MEMBER) != 1:
            raise ValueError(f"Expected one {MEMBER}")
        raw = z.read(MEMBER)
    frame = pd.read_csv(io.BytesIO(raw), dtype={"scenario_id": "string"})
    return {**evaluate(frame, draws), "member_sha256": hashlib.sha256(raw).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare with committed aggregate results")
    mode.add_argument("--out", type=Path, help="save aggregate JSON")
    args = parser.parse_args()
    frozen = json.loads(freeze_models.FROZEN.read_text(encoding="utf-8"))
    now = freeze_models.snapshot()
    drift = freeze_models.differences(frozen, now)
    for file in ("fireline/physics.py", "fireline/config.py"):
        if now["code_files"][file] != frozen["code_files"][file]:
            drift.append(f"Changed frozen spread code in {file}")
    if drift:
        raise SystemExit(f"Freeze mismatch: {drift}")
    report = {**from_archive(args.zip), "frozen_at": frozen["frozen_at"]}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.check:
        if json.loads(RECORD.read_text(encoding="utf-8")) != report:
            raise SystemExit("Transition results differ from the published record")
        print("All aggregate transition results match.")
    else:
        if args.out:
            if args.out.resolve() == args.zip.resolve():
                parser.error("Choose a separate JSON output file.")
            args.out.write_text(text, encoding="utf-8", newline="\n")
        print(text, end="")


if __name__ == "__main__":
    main()
