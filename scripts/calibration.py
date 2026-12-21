"""Re-run the public rolling-year experiment, leaving frozen files and the official test alone.

    python scripts/calibration.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.special import expit, logit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline import risk  # noqa: E402
from fireline.realdata import SITES  # noqa: E402
from fireline.region import YEARS  # noqa: E402
from scripts.build_risk_model import FIRST_TEST_YEAR, LGBM, fault_injection_test  # noqa: E402


def reliability(y, p):
    edges = [0, .0001, .0005, .001, .005, .008, .012, .02, .05, .1, 1.]
    bands = []
    for lo, hi in zip(edges, edges[1:]):
        mask = (p >= lo) & ((p <= hi) if hi == 1 else (p < hi))
        n = int(mask.sum())
        bands.append(dict(lo=lo, hi=hi, cell_days=n, observed=int(y[mask].sum()),
                          observed_rate=float(y[mask].mean()) if n else None,
                          mean_prediction=float(p[mask].mean()) if n else None))
    return bands


def combined(last_seen, model):
    """One fixed experiment. Preserve persistence counts, rank ties by model score."""
    return np.rint(last_seen) + .5 * model


def measures(y, p, last_seen, adjusted):
    from sklearn.metrics import average_precision_score, log_loss
    ap = {name: float(average_precision_score(y, pred))
          for name, pred in (("model", p), ("persistence", last_seen), ("combined", combined(last_seen, p)))}
    return dict(cell_days=len(y), observed=int(y.sum()), predicted=float(p.sum()), ap=ap,
                log_loss=float(log_loss(y, p)), adjusted_log_loss=float(log_loss(y, adjusted)),
                adjusted_predicted=float(adjusted.sum()))


def evaluate():
    import lightgbm as lgb
    import pandas as pd
    from sklearn.linear_model import LogisticRegression

    # Replay the RNG stream of build_risk_model.py, including its separate planted-fault exercise.
    # The damaged table never enters training. No model is saved by this script.
    rng = np.random.default_rng(0)
    fault_injection_test(risk.clean_weather("masinagudi")[0], rng)
    weather = {s: risk.daily_weather(risk.clean_weather(s)[0]) for s in SITES}
    layers, _ = risk.clean_layers()
    static, nearest = risk.static_features(layers), risk.nearest_site(layers)
    fires = pd.concat([risk.clean_fires(s)[0] for s in ("modis", "viirs")], ignore_index=True)
    detections = risk.fire_days(fires, layers)
    years = list(range(YEARS[0], YEARS[1] + 1))
    data = {y: risk.build_year(y, weather, static, nearest, detections, layers)[:2] for y in years}

    def predict(year, generator):
        X, y = (np.concatenate([data[t][i] for t in years if t < year]) for i in (0, 1))
        xs, ys, kept = risk.sample_training(X, y, generator)
        model = lgb.LGBMClassifier(**LGBM).fit(xs, ys)
        test, truth = data[year]
        pred = risk.undo_sampling(model.booster_.predict(test, num_threads=LGBM["n_jobs"]), kept)
        last = (test[:, risk.FEATURES.index("fires_last_3_days_nearby")] +
                10. * test[:, risk.FEATURES.index("fires_yesterday_nearby")])
        return truth, pred, last

    # Train a separate logistic adjustment on pre-2020 out-of-year predictions only.
    early = [y for y in years[1:] if y < FIRST_TEST_YEAR]
    early_rng = np.random.default_rng(0)
    y0, p0, _ = map(np.concatenate, zip(*(predict(year, early_rng) for year in early)))
    adjust = LogisticRegression(C=1., max_iter=500, tol=1e-10).fit(logit(p0)[:, None], y0)
    intercept, slope = float(adjust.intercept_[0]), float(adjust.coef_[0, 0])
    folds, arrays = {}, []
    for year in years:
        if year < FIRST_TEST_YEAR:
            continue
        y, p, last = predict(year, rng)
        adjusted = expit(intercept + slope * logit(p))
        arrays.append((y, p, last, adjusted))
        folds[str(year)] = dict(train_years=[t for t in years if t < year], **measures(*arrays[-1]))
        print(year, folds[str(year)]["ap"], flush=True)
    y, p, last, adjusted = map(np.concatenate, zip(*arrays))
    pooled = measures(y, p, last, adjusted)
    return dict(calibration_years=early, intercept=intercept, slope=slope, years=folds, pooled=pooled,
                reliability=reliability(y, p), adjusted_reliability=reliability(y, adjusted))


START = "<!-- public-calibration -->"
END = "<!-- /public-calibration -->"


def markdown(result):
    pooled = result["pooled"]
    rows = [START, "## Reliability and the last-seen rule", "",
            "Run `python scripts/calibration.py` to regenerate this section and "
            "[the public-data results](../data/results/calibration.json). The script repeats the earlier "
            "rolling-year test in memory. It leaves the frozen models and the separate official evaluation unchanged.", "",
            "### When the estimate is close to one in a hundred", "",
            "These bands use the estimated probability itself. Each includes its lower edge and excludes its upper "
            "edge, except the final band, which includes 100%. The unit is one 1 km square on one day.", "",
            "| Probability band | Cell-days | Mean estimate | Observed rate | Detections (cell-days) |",
            "|---|---:|---:|---:|---:|"]
    for b in result["reliability"]:
        if b["cell_days"]:
            rows.append(f"| {100*b['lo']:g}–{100*b['hi']:g}% | {b['cell_days']:,} | "
                        f"{b['mean_prediction']:.4%} | {b['observed_rate']:.4%} | {b['observed']} |")
    near = next(b for b in result["reliability"] if b["lo"] < .01 < b["hi"])
    better = pooled["adjusted_log_loss"] < pooled["log_loss"]
    rows.extend(["", f"In the 0.8–1.2% band, {near['observed']} of {near['cell_days']:,} cell-days had a detection "
                 f"({near['observed_rate']:.2%} against {near['mean_prediction']:.2%} predicted). "
                 "Nearby squares and consecutive days can belong to one fire. Treat sparse bands cautiously.", "",
                 "We also tried a logistic correction to the model log odds. It used only the 2018 and 2019 predictions, "
                 "each made from earlier years. The same correction was then applied throughout 2020–2024. "
                 f"Total expected detections changed from {pooled['predicted']:.1f} to {pooled['adjusted_predicted']:.1f} "
                 f"against {pooled['observed']} observed. Mean log loss changed from {pooled['log_loss']:.7f} to "
                 f"{pooled['adjusted_log_loss']:.7f} (lower is better). "
                 + ("This improved the pooled loss." if better else "The adjustment did not improve pooled loss.") +
                 " The correction is experimental and separate from all deployed scores.", "",
                 "### Can the model break ties in the last-seen rule?", "",
                 "We kept the existing persistence score (ten times yesterday’s count in a 3 × 3 neighbourhood, "
                 "plus the last three days in a 5 × 5 neighbourhood). For the combination we rounded this count "
                 "to remove floating-point noise and added half the model probability. This preserves different "
                 "counts and uses the model to order ties. We tried one rule, without fitting a weight.", "",
                 "| Test year | Fire cell-days | Model AP | Persistence AP | Combined AP |",
                 "|---|---:|---:|---:|---:|"])
    for name, metrics in [*result["years"].items(), ("Pooled", pooled)]:
        ap = metrics["ap"]
        rows.append(f"| {name} | {metrics['observed']} | {ap['model']:.3%} | {ap['persistence']:.3%} | {ap['combined']:.3%} |")
    ap = pooled["ap"]
    won = ap["combined"] > max(ap["model"], ap["persistence"])
    rows.extend(["", ("The combined rule beat both individual methods on pooled average precision (AP). "
                      "We retain it as a research result only." if won else
                      "The combination did not beat both methods on pooled average precision (AP). We discarded it."),
                 "The earlier baseline results were known when this rule was proposed. These results measure a "
                 "retrospective experiment on public records with recorded weather and recent detections. "
                 "They do not validate live forecast accuracy.", END])
    return "\n".join(rows)


def main():
    result = evaluate()
    doc = ROOT / "docs/RISK_MODEL.md"
    text = doc.read_text(encoding="utf-8")
    if START in text:
        before, after = text.split(START)[0], text.split(END)[1]
    else:
        before, after = text.rstrip() + "\n\n", "\n"
    (ROOT / "data/results/calibration.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    doc.write_text(before + markdown(result) + after, encoding="utf-8", newline="\n")
    print("Pooled:", result["pooled"])


if __name__ == "__main__":
    main()
