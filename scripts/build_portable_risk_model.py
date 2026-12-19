"""Train and validate the portable fire-risk models (fireline/portable.py).

    python scripts/build_portable_risk_model.py

Trained on our own Nilgiris data only. Each year from 2020 on is predicted by models trained on the
earlier years; one variant is also tested with whole blocks of the map held out. Writes

    data/model/risk_portable_<variant>.txt   one model per variant, trained on every year
    data/model/risk_portable.json            inputs, ranges seen in training, scores
    docs/RISK_PORTABLE.md                    the report
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline import realdata                                                                   # noqa: E402
from fireline.portable import DIRECTION, INPUTS, MODEL_DIR, VARIANTS                            # noqa: E402
from fireline.realdata import DATA_DIR, SITES                                                   # noqa: E402
from fireline.region import YEARS                                                               # noqa: E402
from fireline.risk import (FEATURES, build_year, clean_fires, clean_layers, clean_weather, daily_weather,  # noqa: E402
                           fire_days, nearest_site, sample_training, scores, static_features, undo_sampling)

LGBM = dict(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=40, subsample=0.8,
            subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1, n_jobs=8, random_state=0,
            deterministic=True, force_row_wise=True)
FIRST_TEST_YEAR = 2020
BLOCK_KM = 12
COVER_COLUMN = {"tree": 10, "shrub": 20, "grass": 30, "crop": 40, "built": 50, "water": 80}


def model(variant: str, constrained: bool = True):
    """A classifier for one variant. Constrained: each input may only push the risk in its physical direction."""
    import lightgbm as lgb
    extra = {"monotone_constraints": [DIRECTION[c] for c in VARIANTS[variant]]} if constrained else {}
    return lgb.LGBMClassifier(**LGBM, **extra)


def portable_matrix(X: np.ndarray) -> np.ndarray:
    """The seven portable inputs, in the order of INPUTS, from the full feature matrix."""
    cols = []
    for name, (_, _, source) in INPUTS.items():
        if source is not None:
            cols.append(X[:, FEATURES.index(source)])
        else:                                   # vegetation density: land-cover shares times our density per class
            dens = np.zeros(len(X))
            for col, cls in COVER_COLUMN.items():
                dens += X[:, FEATURES.index(col)] * realdata.DENSITY[cls]
            cols.append(dens)
    return np.column_stack(cols)


def main() -> None:
    import lightgbm as lgb

    t0 = time.perf_counter()
    rng = np.random.default_rng(0)
    weather = {site: daily_weather(clean_weather(site)[0]) for site in SITES}
    fires = pd.concat([clean_fires(s)[0][["latitude", "longitude", "acq_date", "sensor", "frp"]]
                       for s in ("modis", "viirs") if (DATA_DIR / f"fires_{s}.csv").exists()], ignore_index=True)
    L, _ = clean_layers()
    static, site_of_cell, fd = static_features(L), nearest_site(L), fire_days(fires, L)
    years = list(range(YEARS[0], YEARS[1] + 1))
    data = {}
    for y in years:
        X, target, dates, cells = build_year(y, weather, static, site_of_cell, fd, L)
        data[y] = (portable_matrix(X), target, cells)
    names = list(INPUTS)
    idx = {v: [names.index(c) for c in cols] for v, cols in VARIANTS.items()}
    test_years = [y for y in years if y >= FIRST_TEST_YEAR]

    # ---- each test year predicted from the years before it ---------------------------------------
    preds, free, truth = {v: [] for v in VARIANTS}, {v: [] for v in VARIANTS}, []
    for ty in test_years:
        Xtr = np.concatenate([data[y][0] for y in years if y < ty])
        ytr = np.concatenate([data[y][1] for y in years if y < ty])
        Xs, ys, kept = sample_training(Xtr, ytr, rng)
        Xte, yte, _ = data[ty]
        truth.append(yte)
        for v, cols in idx.items():
            m = model(v).fit(Xs[:, cols], ys)
            preds[v].append(undo_sampling(m.predict_proba(Xte[:, cols])[:, 1], kept))
            u = model(v, constrained=False).fit(Xs[:, cols], ys)
            free[v].append(undo_sampling(u.predict_proba(Xte[:, cols])[:, 1], kept))
        print(f"test year {ty}: trained on {len(ys):,} rows ({int(ys.sum())} fires)", flush=True)
    y_all = np.concatenate(truth)
    by_year = {v: scores(y_all, np.concatenate(p)) for v, p in preds.items()}
    by_year_free = {v: scores(y_all, np.concatenate(p)) for v, p in free.items()}
    dry = scores(y_all, -np.concatenate([data[ty][0][:, names.index("fuel_moisture")] for ty in test_years]))

    # ---- the largest variant with whole blocks of the map held out as well ------------------------
    cols_n = L["meta"]["cols"]

    def group(cells):
        return ((cells // cols_n) // BLOCK_KM % 2) * 2 + ((cells % cols_n) // BLOCK_KM % 2)

    sp_truth, sp_pred = [], []
    for ty in test_years:
        Xtr = np.concatenate([data[y][0] for y in years if y < ty])
        ytr = np.concatenate([data[y][1] for y in years if y < ty])
        gtr = group(np.concatenate([data[y][2] for y in years if y < ty]))
        Xte, yte, cte = data[ty]
        gte = group(cte)
        for g in range(4):
            Xs, ys, kept = sample_training(Xtr[gtr != g], ytr[gtr != g], rng)
            m = model("all_seven").fit(Xs[:, idx["all_seven"]], ys)
            sp_truth.append(yte[gte == g])
            sp_pred.append(undo_sampling(m.predict_proba(Xte[gte == g][:, idx["all_seven"]])[:, 1], kept))
    spatial = scores(np.concatenate(sp_truth), np.concatenate(sp_pred))
    print("held out in space and time, all seven:", round(spatial["roc_auc"], 3), flush=True)

    # ---- the models to keep: trained on every year ------------------------------------------------
    Xall = np.concatenate([data[y][0] for y in years])
    yall = np.concatenate([data[y][1] for y in years])
    Xs, ys, kept = sample_training(Xall, yall, rng)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    variants = {}
    for v, cols in idx.items():
        m = model(v).fit(Xs[:, cols], ys)
        m.booster_.save_model(str(MODEL_DIR / f"risk_portable_{v}.txt"))
        gain = m.booster_.feature_importance(importance_type="gain")
        variants[v] = {"inputs": VARIANTS[v], "negatives_kept_share": float(kept),
                       "held_out_years": {k: float(by_year[v][k]) for k in by_year[v]},
                       "held_out_years_without_fixed_directions": {k: float(by_year_free[v][k]) for k in by_year_free[v]},
                       "gain_share": {c: float(g / gain.sum()) for c, g in zip(VARIANTS[v], gain)}}
    variants["all_seven"]["held_out_years_and_blocks"] = {k: float(spatial[k]) for k in spatial}

    # which way each input pushes the largest model: mean prediction with the input set low and high
    booster = lgb.Booster(model_file=str(MODEL_DIR / "risk_portable_all_seven.txt"))
    sample = Xall[rng.choice(len(Xall), 20000, replace=False)][:, idx["all_seven"]]
    direction = {}
    for j, c in enumerate(VARIANTS["all_seven"]):
        lo, hi = np.quantile(Xall[:, names.index(c)], [0.05, 0.95])
        a, b = sample.copy(), sample.copy()
        a[:, j], b[:, j] = lo, hi
        direction[c] = {"low": float(lo), "high": float(hi), "risk_at_low": float(booster.predict(a).mean()),
                        "risk_at_high": float(booster.predict(b).mean())}

    card = {
        "written": time.strftime("%Y-%m-%d %H:%M %z"),
        "trained_on": f"Nilgiris, 1 km squares, dry-season days {years[0]} to {years[-1]}; our own data only",
        "target": "a satellite fire detection (MODIS or VIIRS) in the square on that day",
        "cell_days_tested": int(len(y_all)), "fire_cell_days_tested": int(y_all.sum()),
        "test": f"each year from {FIRST_TEST_YEAR} predicted by models trained on the years before it",
        "selection_rule": "the first variant in 'order' whose inputs are all present in the dataset; "
                          "every applicable variant is reported",
        "order": list(VARIANTS),
        "direction_fixed_before_training": DIRECTION,
        "inputs": {c: {"unit": INPUTS[c][0], "meaning": INPUTS[c][1], "trained_from": INPUTS[c][2] or "land-cover shares",
                       **{f"p{q:02d}": float(np.quantile(Xall[:, j], q / 100)) for q in (1, 50, 99)}}
                   for j, c in enumerate(names)},
        "variants": variants,
        "baseline_driest_fuel_first": {k: float(dry[k]) for k in dry},
        "direction_all_seven": direction,
        "lightgbm": {k: v for k, v in LGBM.items() if k != "n_jobs"},
    }
    (MODEL_DIR / "risk_portable.json").write_text(json.dumps(card, indent=1) + "\n", encoding="utf-8")

    # ---- the report --------------------------------------------------------------------------------
    full = json.loads((ROOT / "outputs" / "risk_metrics.json").read_text())["pooled"]["gradient boosting"] \
        if (ROOT / "outputs" / "risk_metrics.json").exists() else None
    md = ["# The portable fire-risk model", "",
          f"Written by `scripts/build_portable_risk_model.py` on {card['written']}. Nothing here is typed by hand.", "",
          "## Why it exists", "",
          "Our main risk model uses 29 inputs. Several exist only in our own data: how often each square burned",
          "in earlier years, distance to farmland, rain over the last thirty days. A dataset from somebody else",
          "will not have them, and the organisers' dataset may be used for testing only. These models are trained",
          "on our own data from seven plain inputs, so they can be run on a foreign dataset without being refitted.", "",
          "## Inputs", "",
          "| Input | Unit | Meaning | 1st to 99th percentile in training |", "|---|---|---|---|"]
    for c, rec in card["inputs"].items():
        md.append(f"| `{c}` | {rec['unit']} | {rec['meaning']} | {rec['p01']:.3g} to {rec['p99']:.3g} |")
    md += ["", "## Which model is used", "",
           "The first one in this table whose inputs are all present in the dataset. The choice depends on what the",
           "dataset contains, never on how the models score on it. Every model the dataset can feed is reported.", "",
           f"Tested on {card['cell_days_tested']:,} square-days from {FIRST_TEST_YEAR} to {years[-1]}, of which "
           f"{card['fire_cell_days_tested']:,} had a fire. Each year is predicted by models trained on earlier years.", "",
           "| Model | Inputs | ROC AUC | Average precision | Fires in the riskiest 5 % | ROC AUC with directions left free |",
           "|---|---|---|---|---|---|"]
    for v, rec in variants.items():
        s, u = rec["held_out_years"], rec["held_out_years_without_fixed_directions"]
        md.append(f"| `{v}` | {len(rec['inputs'])}: {', '.join(rec['inputs'])} | {s['roc_auc']:.3f} | "
                  f"{100 * s['average_precision']:.2f} % | {100 * s['fires_in_top_5pct']:.0f} % | {u['roc_auc']:.3f} |")
    md.append(f"| Rule: driest fuel first | 1 | {dry['roc_auc']:.3f} | {100 * dry['average_precision']:.2f} % | "
              f"{100 * dry['fires_in_top_5pct']:.0f} % | |")
    if full:
        md.append(f"| Main model, for comparison | 29 | {full['roc_auc']:.3f} | {100 * full['average_precision']:.2f} % | "
                  f"{100 * full['fires_in_top_5pct']:.0f} % | |")
    md += ["", "## Directions fixed before training", "",
           "Left free, the model learns that hotter days are safer. That is true of our data and wrong in general: in",
           "the Nilgiris the cool highland grasslands burn more than the warm lowland forest, so temperature stands in",
           "for altitude. Carried to another place, that would point the wrong way. So each physical input may only",
           "push the risk in the direction physics says: hotter, windier, drier air, drier fuel and less rain can only",
           "raise it. Slope and vegetation density are left free. The last column of the table above shows what this",
           "costs on our own held-out years.", "",
           "| Input | Allowed direction |", "|---|---|"]
    words = {1: "higher means more risk", -1: "higher means less risk", 0: "free"}
    md += [f"| `{c}` | {words[d]} |" for c, d in DIRECTION.items()]
    md += ["", f"With whole {BLOCK_KM} km blocks of the map held out as well as the year, `all_seven` scores "
               f"ROC AUC {spatial['roc_auc']:.3f} and finds {100 * spatial['fires_in_top_5pct']:.0f} % of fires in the "
               "riskiest 5 %. That is the nearest thing we have to a test on a place it has not seen.", "",
           "## Does it behave sensibly", "",
           "Mean predicted risk when one input is set to its 5th and to its 95th percentile and the others are left",
           "as they were (20,000 sampled square-days, `all_seven`).", "",
           "| Input | Low value | High value | Risk at low | Risk at high | Higher input means |", "|---|---|---|---|---|---|"]
    for c, d in direction.items():
        way = "more risk" if d["risk_at_high"] > d["risk_at_low"] else "less risk"
        md.append(f"| `{c}` | {d['low']:.3g} | {d['high']:.3g} | {d['risk_at_low']:.4f} | {d['risk_at_high']:.4f} | {way} |")
    md += ["", "## What it cannot do", "",
           "- The probability is for our own setting: a 1 km square, one dry-season day, the Nilgiris, a fire",
           "  seen by satellite. On another dataset the ranking may carry over. The level will not.",
           "- It knows nothing about where fires were before. That is what the main model gains most from.",
           "- Values far outside the training ranges above are extrapolation. `fireline.portable.outside_training_range`",
           "  reports how much of a dataset that is.",
           "- A dataset from wet forest, grassland plains or another season is a different problem. We expect it to",
           "  do worse there and do not know by how much.", ""]
    (ROOT / "docs" / "RISK_PORTABLE.md").write_text("\n".join(md), encoding="utf-8")
    print(f"done in {time.perf_counter() - t0:.0f} s")
    for v, rec in variants.items():
        s = rec["held_out_years"]
        print(f"  {v:14s} auc {s['roc_auc']:.3f}  ap {100 * s['average_precision']:.2f} %  top5 {100 * s['fires_in_top_5pct']:.0f} %")


if __name__ == "__main__":
    main()
