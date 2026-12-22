"""Clean the data, report its quality, then train and validate the fire-risk model.

    python scripts/build_risk_model.py

Writes
  docs/DATA_QUALITY.md        what was checked, what was wrong, what was done
  docs/RISK_MODEL.md          validation results, written from the numbers this run produced
  outputs/risk_metrics.json   every number
  outputs/risk_validation.png, outputs/risk_map.png
  data/model/risk_lgbm.txt    the model trained on all years, for use by the platform
Runs offline on the files cached in data/real/.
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
from fireline.dataquality import check_table, write_report                                   # noqa: E402
from fireline.realdata import DATA_DIR, SITES                                                # noqa: E402
from fireline.region import YEARS                                                            # noqa: E402
from fireline.risk import (FEATURES, HISTORY_FEATURES, RECENT_FEATURES, STATIC_FEATURES, WEATHER_FEATURES,  # noqa: E402
                           WEATHER_RULES,
                           build_year, choose_bases, clean_fires, clean_layers, clean_weather, daily_weather,
                           fire_days, km_to_nearest_base, largest_towns,
                           nearest_site, sample_training, scores, static_features, undo_sampling)

LGBM = dict(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=40, subsample=0.8,
            subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1, n_jobs=8, random_state=0)
FIRST_TEST_YEAR = 2020           # each test year is predicted by a model trained on all earlier years
SITING_TRAIN_UNTIL = 2021        # bases are chosen with data up to here and judged on the fires after it
BLOCK_KM = 12                     # side of the blocks held out together in the space-and-time test
EARLY_FOLD_FROM = 2020           # second fold for the simulator link: trained from here on, tested on fires before
ALL = "recorded weather, terrain, history and recent detections"
NEW = "boosting: without the last days' detections (new-fire risk)"


def fault_injection_test(clean: pd.DataFrame, rng) -> dict:
    """Damage a clean weather table in known ways, clean it, and measure what was recovered."""
    dirty = clean.copy()
    n = len(dirty)
    cols = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m"]
    truth = clean[cols].to_numpy().copy()
    hit = {}
    for j, col in enumerate(cols):
        i = rng.choice(n, size=n // 50, replace=False)                 # 2 % missing
        dirty.loc[i, col] = np.nan
        hit[f"missing {col}"] = len(i)
    i = rng.choice(n, size=n // 200, replace=False)                    # 0.5 % impossible values
    dirty.loc[i, "relative_humidity_2m"] = rng.choice([-5.0, 140.0, 999.0], size=len(i))
    hit["impossible humidity"] = len(i)
    i = rng.choice(n, size=n // 200, replace=False)                    # 0.5 % sensor spikes
    dirty.loc[i, "temperature_2m"] = dirty.loc[i, "temperature_2m"].fillna(20.0) + 25.0
    hit["temperature spike"] = len(i)
    dirty["wind_speed_10m"] = dirty["wind_speed_10m"].astype(object)
    i = rng.choice(n, size=n // 500, replace=False)                    # 0.2 % text in a number column
    dirty.loc[i, "wind_speed_10m"] = "n/a"
    hit["text in wind speed"] = len(i)
    dupes = dirty.sample(n // 100, random_state=1)                     # 1 % duplicated rows
    hit["duplicate rows"] = len(dupes)
    dirty = pd.concat([dirty, dupes]).sample(frac=1.0, random_state=2).reset_index(drop=True)   # and shuffled
    fixed, rep = check_table(dirty, "fault-injection test (weather with planted faults)", **WEATHER_RULES)
    err = {}
    if len(fixed) == n:
        for j, col in enumerate(cols):
            err[col] = float(np.sqrt(np.nanmean((fixed[col].to_numpy(dtype=float) - truth[:, j]) ** 2)))
    return {"planted": hit, "rows_planted_into": n, "rows_after_cleaning": len(fixed), "order_restored": bool(
        fixed["time"].is_monotonic_increasing), "values_left_missing": int(fixed[cols].isna().sum().sum()),
        "rmse_of_repaired_table_vs_truth": err, "report": rep}


def reading(R: dict) -> str:
    """Plain-language reading of the main table, decided by the numbers and not by us."""
    gb, lr, per, new = R["gradient boosting"], R["logistic regression"], R["yesterday's fires only"], R[NEW]
    out = [f"Reading. Flagging the riskiest 5 % of cell-days, the historical model catches "
           f"{gb['fires_in_top_5pct'] * 100:.0f} % of fires against {per['fires_in_top_5pct'] * 100:.0f} % for persistence "
           f"and {lr['fires_in_top_5pct'] * 100:.0f} % for logistic regression."]
    if gb["average_precision"] < max(per["average_precision"], lr["average_precision"]):
        out.append(f"At the very top of the list it is not the best: its average precision ({gb['average_precision'] * 100:.2f} %) "
                   f"is below persistence ({per['average_precision'] * 100:.2f} %) and logistic regression "
                   f"({lr['average_precision'] * 100:.2f} %). For the few cells next to yesterday's fire, the simple rule "
                   "ranks as well or better; the model earns its place further down the list, on fires that are not "
                   "next to a known one.")
    else:
        out.append(f"Its average precision ({gb['average_precision'] * 100:.2f} %) is also above persistence "
                   f"({per['average_precision'] * 100:.2f} %) and logistic regression ({lr['average_precision'] * 100:.2f} %).")
    out.append(f"The new-fire model, with no knowledge of current fires, is {new['lift_over_chance']:.0f} times better than "
               f"chance and puts {new['fires_in_top_10pct'] * 100:.0f} % of fires in the riskiest 10 % of cell-days: useful "
               "for ranking, far from a forecast of individual fires.")
    return " ".join(out)


def main() -> None:
    t0 = time.perf_counter()
    rng = np.random.default_rng(0)
    out_dir = ROOT / "outputs"
    out_dir.mkdir(exist_ok=True)

    # ---- 1. clean everything and report ---------------------------------------------------------
    reports, weather = [], {}
    for site in SITES:
        hourly, rep = clean_weather(site)
        reports.append(rep)
        weather[site] = daily_weather(hourly)
    fires, sensors = [], []
    for sensor in ("modis", "viirs"):
        if (DATA_DIR / f"fires_{sensor}.csv").exists():
            df, rep = clean_fires(sensor)
            fires.append(df[["latitude", "longitude", "acq_date", "sensor", "frp"]])
            reports.append(rep)
            sensors.append(sensor)
    fires = pd.concat(fires, ignore_index=True)
    L, layer_reports = clean_layers()
    reports += layer_reports
    fit = fault_injection_test(clean_weather("masinagudi")[0], rng)
    planted_report = fit.pop("report")                       # kept apart: its faults are ours, not the data's
    notes = ("Every dataset the platform uses is checked by `fireline/dataquality.py` before use. "
             "This file is written by `scripts/build_risk_model.py`; nothing in it is typed by hand.\n\n"
             "The public sources turned out clean, so the last section plants known faults in a copy of one "
             "weather table and shows that the checks find and repair them. That is the test that matters for "
             "the organisers' data, which may not be clean.")
    write_report(reports, ROOT / "docs" / "DATA_QUALITY.md", notes=notes)
    with open(ROOT / "docs" / "DATA_QUALITY.md", "a", encoding="utf-8") as fh:
        fh.write("\n\n## Fault-injection test: what was planted and what came back\n\n")
        fh.write(planted_report.to_markdown().replace("### ", "What the checks reported on the damaged copy: ", 1) + "\n\n")
        fh.write(f"Faults planted in a table of {fit['rows_planted_into']:,} rows: "
                 + "; ".join(f"{k}: {v:,}" for k, v in fit["planted"].items()) + ". Rows were then shuffled.\n\n")
        fh.write(f"After cleaning: {fit['rows_after_cleaning']:,} rows (the original count), time order restored: "
                 f"{fit['order_restored']}, values left missing: {fit['values_left_missing']}.\n\n")
        fh.write("Error of the repaired table against the untouched original (root mean square, over all rows): "
                 + "; ".join(f"{k} {v:.3f}" for k, v in fit["rmse_of_repaired_table_vs_truth"].items()) + ".\n")

    # ---- 2. the cell-day table ------------------------------------------------------------------
    static = static_features(L)
    site_of_cell = nearest_site(L)
    fd = fire_days(fires, L)
    years = list(range(YEARS[0], YEARS[1] + 1))
    data = {y: build_year(y, weather, static, site_of_cell, fd, L) for y in years}
    per_year = {y: {"cell_days": int(len(data[y][1])), "fire_cell_days": int(data[y][1].sum())} for y in years}
    print("fire cell-days per year:", {y: v["fire_cell_days"] for y, v in per_year.items()}, flush=True)

    # ---- 3. train on the past, test on the next year --------------------------------------------
    import lightgbm as lgb
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    w_idx = [FEATURES.index(f) for f in WEATHER_FEATURES]
    s_idx = [FEATURES.index(f) for f in STATIC_FEATURES]
    h_idx = [FEATURES.index(f) for f in HISTORY_FEATURES]
    variants = {ALL: list(range(len(FEATURES))),
                "without the last days' detections (new-fire risk)": w_idx + s_idx + h_idx,
                "weather + terrain only (no fire information at all)": w_idx + s_idx,
                "weather only": w_idx, "terrain and land cover only": s_idx}
    preds = {k: [] for k in ["gradient boosting", "logistic regression", "yesterday's fires only", "past fires only",
                             "dryness only", *[f"boosting: {v}" for v in variants if v != ALL]]}
    truth, test_year_of_row, test_dates, test_cells, calib = [], [], [], [], []
    for ty in [y for y in years if y >= FIRST_TEST_YEAR]:
        Xtr = np.concatenate([data[y][0] for y in years if y < ty])
        ytr = np.concatenate([data[y][1] for y in years if y < ty])
        Xs, ys, kept = sample_training(Xtr, ytr, rng)
        Xte, yte, dte, cte = data[ty]
        truth.append(yte); test_year_of_row.append(np.full(len(yte), ty)); test_dates.append(dte); test_cells.append(cte)
        for name, cols in variants.items():
            m = lgb.LGBMClassifier(**LGBM).fit(Xs[:, cols], ys)
            p = undo_sampling(m.predict_proba(Xte[:, cols])[:, 1], kept)
            preds["gradient boosting" if name == ALL else f"boosting: {name}"].append(p)
        logit = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, C=1.0))
        logit.fit(np.nan_to_num(Xs), ys)
        preds["logistic regression"].append(undo_sampling(logit.predict_proba(np.nan_to_num(Xte))[:, 1], kept))
        preds["past fires only"].append(np.nan_to_num(Xte[:, FEATURES.index("fires_nearby_per_year_before")]))
        preds["yesterday's fires only"].append(Xte[:, FEATURES.index("fires_last_3_days_nearby")]
                                               + 10.0 * Xte[:, FEATURES.index("fires_yesterday_nearby")])
        preds["dryness only"].append(-Xte[:, FEATURES.index("fuel_moisture_min")])
        print(f"test year {ty}: trained on {len(ys):,} rows ({int(ys.sum())} fires) from {years[0]}-{ty - 1}", flush=True)
    y_all = np.concatenate(truth)
    yr_all = np.concatenate(test_year_of_row)
    P = {k: np.concatenate(v) for k, v in preds.items()}
    results = {"pooled": {k: scores(y_all, p) for k, p in P.items()},
               "by_year": {int(ty): {k: scores(y_all[yr_all == ty], p[yr_all == ty]) for k, p in P.items()
                                     if k in ("gradient boosting", "logistic regression", "yesterday's fires only", NEW)}
                           for ty in sorted(set(yr_all))}}

    # ---- 3b. held out in space as well as time ------------------------------------------------
    # The test above holds out a year but not a place: a cell in the test year was also in the training
    # years. Here the region is cut into 12 km blocks dealt into four interleaved groups. Each group in
    # each test year is predicted by a model that saw neither that year nor any cell of that group.
    cols_n0 = L["meta"]["cols"]

    def block_group(cells):
        return ((cells // cols_n0) // BLOCK_KM % 2) * 2 + ((cells % cols_n0) // BLOCK_KM % 2)

    sp_truth, sp_pred = [], {"gradient boosting": [], NEW: []}
    new_cols0 = w_idx + s_idx + h_idx
    for ty in [y for y in years if y >= FIRST_TEST_YEAR]:
        Xtr = np.concatenate([data[y][0] for y in years if y < ty]); ytr = np.concatenate([data[y][1] for y in years if y < ty])
        gtr = block_group(np.concatenate([data[y][3] for y in years if y < ty]))
        Xte, yte, _, cte = data[ty]
        gte = block_group(cte)
        for grp in range(4):
            Xs, ys, kept = sample_training(Xtr[gtr != grp], ytr[gtr != grp], rng)
            sp_truth.append(yte[gte == grp])
            for name, cols in (("gradient boosting", list(range(len(FEATURES)))), (NEW, new_cols0)):
                m = lgb.LGBMClassifier(**LGBM).fit(Xs[:, cols], ys)
                sp_pred[name].append(undo_sampling(m.predict_proba(Xte[gte == grp][:, cols])[:, 1], kept))
    sp_y = np.concatenate(sp_truth)
    results["spatial_block"] = {"block_km": BLOCK_KM, "groups": 4,
                                "pooled": {k: scores(sp_y, np.concatenate(v)) for k, v in sp_pred.items()}}
    print("held out in space and time:", {k: round(v["roc_auc"], 3) for k, v in results["spatial_block"]["pooled"].items()}, flush=True)

    # calibration of the main model: predicted against observed fire cell-days, by risk band
    p = P["gradient boosting"]
    edges = np.quantile(p, [0, 0.5, 0.9, 0.99, 0.999, 1.0])
    bands = []
    for lo, hi, label in zip(edges[:-1], edges[1:], ["lowest half", "50-90 %", "90-99 %", "99-99.9 %", "top 0.1 %"]):
        m = (p >= lo) & (p <= hi) if label == "top 0.1 %" else (p >= lo) & (p < hi)
        bands.append({"band": label, "cell_days": int(m.sum()), "predicted_fires": float(p[m].sum()),
                      "observed_fires": int(y_all[m].sum())})
    results["calibration"] = {"bands": bands, "predicted_total": float(p.sum()), "observed_total": int(y_all.sum())}

    # ---- 4. the model for the platform: trained on every year ----------------------------------
    Xall = np.concatenate([data[y][0] for y in years]); yall = np.concatenate([data[y][1] for y in years])
    Xs, ys, kept = sample_training(Xall, yall, rng)
    final = lgb.LGBMClassifier(**LGBM).fit(Xs, ys)
    (ROOT / "data" / "model").mkdir(parents=True, exist_ok=True)
    final.booster_.save_model(str(ROOT / "data" / "model" / "risk_lgbm.txt"))
    # ---- 4b. using the model: where should units be stationed? --------------------------------
    # Decided at the end of SITING_TRAIN_UNTIL with nothing from later years, then judged on the
    # fires that actually happened afterwards.
    cols_n, km = L["meta"]["cols"], L["meta"]["cell_m"] / 1000.0
    past_years = [y for y in years if y <= SITING_TRAIN_UNTIL]
    later_years = [y for y in years if y > SITING_TRAIN_UNTIL]
    new_cols = w_idx + s_idx + h_idx
    Xp = np.concatenate([data[y][0] for y in past_years]); yp = np.concatenate([data[y][1] for y in past_years])
    cp = np.concatenate([data[y][3] for y in past_years])
    Xs, ys, kept_p = sample_training(Xp, yp, rng)
    siting_model = lgb.LGBMClassifier(**LGBM).fit(Xs[:, new_cols], ys)
    pp = undo_sampling(siting_model.predict_proba(Xp[:, new_cols])[:, 1], kept_p)
    n_cells = len(static)
    risk_map = np.bincount(cp, weights=pp, minlength=n_cells) / np.maximum(np.bincount(cp, minlength=n_cells), 1)
    burned_before = np.bincount(cp, weights=yp, minlength=n_cells).astype(float)
    built = static["built"].to_numpy()
    candidates = np.flatnonzero(built >= 0.02)                         # somewhere a crew can be housed
    later_fires = np.concatenate([data[y][3][data[y][1] == 1] for y in later_years])
    siting = {"decided_with_data_until": SITING_TRAIN_UNTIL, "judged_on_years": later_years,
              "fire_cell_days_judged": int(len(later_fires)), "candidate_cells": int(len(candidates)), "rows": []}
    for k in (1, 2, 3, 4):
        plans = {"model risk map": choose_bases(risk_map, candidates, k, cols_n, km),
                 "where it burned before": choose_bases(burned_before, candidates, k, cols_n, km),
                 "largest towns": largest_towns(built, k, cols_n, km=km),
                 "even coverage of the region": choose_bases(np.ones(n_cells), candidates, k, cols_n, km)}
        entry = {"bases": k}
        for name, bases in plans.items():
            d = km_to_nearest_base(bases, later_fires, cols_n, km)
            entry[name] = {"mean_km": float(d.mean()), "within_10_km": float((d <= 10).mean()), "cells": bases}
        siting["rows"].append(entry)
    results["siting"] = siting

    # ---- 4c. risk maps for the simulator (fireline/risklink.py reads this file) ----------------
    # held_out: new-fire risk from a model that saw nothing after SITING_TRAIN_UNTIL, so that scenarios
    #           built from later recorded fires test it fairly.
    # all_years: the same model trained on every year, for use by the platform.
    call = np.concatenate([data[y][3] for y in years])
    Xn, yn, kept_n = sample_training(Xall, yall, rng)
    newfire = lgb.LGBMClassifier(**LGBM).fit(Xn[:, new_cols], yn)
    pn = undo_sampling(newfire.predict_proba(Xall[:, new_cols])[:, 1], kept_n)
    risk_all = np.bincount(call, weights=pn, minlength=n_cells) / np.maximum(np.bincount(call, minlength=n_cells), 1)
    # held_out_early: a second fair fold, the other way round. Trained on EARLY_FOLD_FROM onwards using weather
    #           and terrain only (the fire-history inputs would carry the earlier fires into it), to be tested
    #           on the recorded fires of the years before.
    late_years = [y for y in years if y >= EARLY_FOLD_FROM]
    Xl = np.concatenate([data[y][0] for y in late_years]); yl = np.concatenate([data[y][1] for y in late_years])
    cl = np.concatenate([data[y][3] for y in late_years])
    Xs, ys, kept_l = sample_training(Xl, yl, rng)
    late_model = lgb.LGBMClassifier(**LGBM).fit(Xs[:, w_idx + s_idx], ys)
    pl = undo_sampling(late_model.predict_proba(Xl[:, w_idx + s_idx])[:, 1], kept_l)
    risk_early = np.bincount(cl, weights=pl, minlength=n_cells) / np.maximum(np.bincount(cl, minlength=n_cells), 1)
    shape = (L["meta"]["rows"], L["meta"]["cols"])
    np.savez_compressed(ROOT / "data" / "model" / "risk_map.npz",
                        held_out=risk_map.reshape(shape).astype(np.float32),
                        held_out_early=risk_early.reshape(shape).astype(np.float32),
                        all_years=risk_all.reshape(shape).astype(np.float32),
                        meta=json.dumps({"origin_xy": L["meta"]["origin_xy"], "cell_m": L["meta"]["cell_m"],
                                         "rows": shape[0], "cols": shape[1], "held_out_until": SITING_TRAIN_UNTIL,
                                         "held_out_early_from": EARLY_FOLD_FROM,
                                         "folds": {"held_out": {"trained_on": [years[0], SITING_TRAIN_UNTIL],
                                                                "test_fires": [SITING_TRAIN_UNTIL + 1, years[-1]]},
                                                   "held_out_early": {"trained_on": [EARLY_FOLD_FROM, years[-1]],
                                                                      "test_fires": [years[0], EARLY_FOLD_FROM - 1],
                                                                      "inputs": "weather and terrain only"}},
                                         "unit": "mean predicted chance of a detected fire per cell per dry-season day",
                                         "sensors": sensors}))

    # What moves the prediction, case by case: mean absolute SHAP value (LightGBM's own TreeSHAP) over every
    # fire cell-day and an equal number of other cell-days of the last test year.
    Xl_, yl_ = data[years[-1]][0], data[years[-1]][1]
    pick = np.concatenate([np.flatnonzero(yl_ == 1), rng.choice(np.flatnonzero(yl_ == 0), size=int((yl_ == 1).sum()), replace=False)])
    contrib = final.booster_.predict(Xl_[pick], pred_contrib=True)[:, :-1]
    shap_share = np.abs(contrib).mean(axis=0)
    shap_rank = sorted(zip(FEATURES, (shap_share / shap_share.sum()).round(4).tolist()), key=lambda kv: -kv[1])
    results["shap_mean_abs_share"] = shap_rank
    gain = final.booster_.feature_importance(importance_type="gain")
    importance = sorted(zip(FEATURES, (gain / gain.sum()).round(4).tolist()), key=lambda kv: -kv[1])
    results.update({"sensors": sensors, "fire_detections_used": int(len(fires)), "fire_cell_days": int(len(fd)),
                    "per_year": per_year, "features": FEATURES, "importance_gain_share": importance,
                    "negatives_kept_share_final_model": kept, "lightgbm": {k: v for k, v in LGBM.items() if k != "n_jobs"},
                    "grid": {"rows": L["meta"]["rows"], "cols": L["meta"]["cols"], "cell_m": L["meta"]["cell_m"]},
                    "fault_injection": fit, "seconds": round(time.perf_counter() - t0, 1)})
    (out_dir / "risk_metrics.json").write_text(json.dumps(results, indent=1, default=float))

    # ---- 5. pictures ---------------------------------------------------------------------------
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from sklearn.metrics import precision_recall_curve

    fig, ax = plt.subplots(1, 3, figsize=(16, 4.8), constrained_layout=True)
    n = len(y_all)
    for name, colour in (("gradient boosting", "#b2182b"), (NEW, "#f4a582"), ("logistic regression", "#2166ac"),
                         ("yesterday's fires only", "#4d9221"), ("dryness only", "#878787")):
        order = np.argsort(-P[name])
        captured = np.cumsum(y_all[order]) / y_all.sum()
        share = np.arange(1, n + 1) / n
        ax[0].plot(share * 100, captured * 100, color=colour, label=name.replace("boosting: ", ""))
        pr, rc, _ = precision_recall_curve(y_all, P[name])
        ax[1].plot(rc * 100, pr * 100, color=colour, label=name)
    xs = np.logspace(-2, 2, 50)
    ax[0].plot(xs, xs, "k:", lw=0.8, label="chance")
    ax[0].set_xscale("log"); ax[0].set_xlim(0.01, 100)
    ax[0].set_xlabel("share of cell-days flagged, highest risk first (%)"); ax[0].set_ylabel("share of fires caught (%)")
    ax[0].set_title("How many fires fall in the cells flagged"); ax[0].legend(fontsize=8)
    ax[1].axhline(100 * y_all.mean(), color="k", ls=":", lw=0.8)
    ax[1].set_yscale("log"); ax[1].set_xlabel("share of fires caught (%)"); ax[1].set_ylabel("flagged cell-days that had a fire (%)")
    ax[1].set_title("Precision against recall (dotted = chance)")
    b = results["calibration"]["bands"]
    x = np.arange(len(b))
    ax[2].bar(x - 0.2, [v["predicted_fires"] for v in b], 0.4, label="predicted", color="#fdae61")
    ax[2].bar(x + 0.2, [v["observed_fires"] for v in b], 0.4, label="observed", color="#4d4d4d")
    ax[2].set_xticks(x); ax[2].set_xticklabels([v["band"] for v in b], fontsize=8)
    ax[2].set_ylabel("fire cell-days"); ax[2].set_title("Calibration by risk band"); ax[2].legend(fontsize=8)
    fig.suptitle(f"Fire-risk model, tested on years it had not seen ({FIRST_TEST_YEAR}-{years[-1]}; each year "
                 f"predicted from earlier years only)", fontsize=11)
    fig.savefig(out_dir / "risk_validation.png", dpi=110)

    rows, cols = L["meta"]["rows"], L["meta"]["cols"]
    last = yr_all >= years[-1] - 1
    cells_all = np.concatenate(test_cells)
    mean_risk = np.bincount(cells_all[last], weights=p[last], minlength=rows * cols) / np.bincount(cells_all[last], minlength=rows * cols)
    seen = np.bincount(cells_all[last], weights=y_all[last], minlength=rows * cols)
    fig, ax = plt.subplots(1, 2, figsize=(13, 6.3), constrained_layout=True)
    im = ax[0].imshow(L["elevation"], cmap="terrain"); ax[0].set_title("Elevation (m) and our four simulation sites")
    fig.colorbar(im, ax=ax[0], shrink=0.75)
    from fireline.region import cell_index
    for s, v in SITES.items():
        r, c = cell_index([v["lat"]], [v["lon"]], L["meta"])
        ax[0].add_patch(plt.Rectangle((c[0] - 3.2, r[0] - 3.2), 6.4, 6.4, fill=False, ec="k", lw=1.2))
        ax[0].text(c[0], r[0] - 4.5, s, ha="center", fontsize=8)
    im = ax[1].imshow(mean_risk.reshape(rows, cols) * 1000, cmap="magma_r")
    fig.colorbar(im, ax=ax[1], shrink=0.75, label="predicted fires per 1,000 cell-days")
    rr, cc = np.nonzero(seen.reshape(rows, cols))
    ax[1].scatter(cc, rr, s=14, facecolors="none", edgecolors="#00b3ff", linewidths=0.9, label="cells that did burn")
    ax[1].set_title(f"Predicted risk for {years[-1] - 1}-{years[-1]} (from earlier years) and what burned")
    ax[1].legend(loc="lower right", fontsize=8)
    for a in ax:
        a.set_xticks([]); a.set_yticks([])
    fig.savefig(out_dir / "risk_map.png", dpi=110)

    # ---- 6. the write-up, from the numbers above ---------------------------------------------
    R = results["pooled"]
    main_m = R["gradient boosting"]

    def row(name, label=None):
        m = R[name]
        return (f"| {label or name} | {m['roc_auc']:.3f} | {m['average_precision'] * 100:.2f} % | {m['lift_over_chance']:.0f}x | "
                f"{m['fires_in_top_1pct'] * 100:.0f} % | {m['fires_in_top_5pct'] * 100:.0f} % | {m['fires_in_top_10pct'] * 100:.0f} % |")

    md = ["# Fire-risk model: what it is and how it was validated", "",
          "Written by `scripts/build_risk_model.py` from the numbers of its last run "
          f"({time.strftime('%d %b %Y, %H:%M')}). Every figure is in `outputs/risk_metrics.json`.", "",
          "## What it predicts", "",
          f"The chance that a 1 km cell of the Nilgiris region ({rows} x {cols} cells) has a satellite-detected fire on a "
          "given day of the dry season (31 January to 30 April).", "",
          f"- Fire records: NASA FIRMS ({' and '.join(s.upper() for s in sensors)}), {len(fires):,} detections after cleaning, "
          f"which make {len(fd):,} fire cell-days in {years[0]} to {years[-1]}.",
          f"- Fire cell-days per year: " + ", ".join(f"{y}: {per_year[y]['fire_cell_days']}" for y in years) + ".",
          f"- One fire cell-day in every {1 / main_m['base_rate']:,.0f} cell-days in the test years. The target is rare, "
          "so accuracy is meaningless here and is not reported.",
          f"- {len(FEATURES)} inputs: the day's weather and the dryness built up before it ({len(WEATHER_FEATURES)}), terrain "
          f"and land cover ({len(STATIC_FEATURES)}), how often the cell and its neighbours burned in earlier years "
          f"({len(HISTORY_FEATURES)}), and satellite detections around the cell over the previous three days "
          f"({len(RECENT_FEATURES)}).", "",
          "## How it was tested", "",
          f"Each year from {FIRST_TEST_YEAR} to {years[-1]} was predicted by a model trained only on the years before it. "
          "The retrospective test includes observed afternoon wind, daily extremes and total rain on the target day. "
          "Those values would be unavailable that morning. The live bulletin uses forecast weather and has no "
          "measured live accuracy. The settings of the model were fixed "
          "in advance and not tuned on the test years. The list of inputs was revised once after a first look at these "
          "results (the detections of the previous three days were added, with the persistence baseline to judge them "
          "against), so the scores are slightly kinder than a truly untouched test would give.", "",
          f"Pooled over the {len(set(yr_all))} test years ({main_m['cell_days']:,} cell-days, {main_m['fire_cell_days']} with fire):", "",
          "| Model | ROC AUC | Average precision | Times better than chance | Fires in the top 1 % of cell-days | top 5 % | top 10 % |",
          "|---|---|---|---|---|---|---|",
          row("gradient boosting", "**Detection ranking with recorded weather and recent fire reports**"),
          row(NEW, "**New-fire risk: the same without the last days' detections**"),
          row("logistic regression", "Logistic regression on everything"),
          row("yesterday's fires only", "Baseline: fire stays where the satellites last saw it"),
          row("past fires only", "Baseline: where it burned in earlier years"),
          row("dryness only", "Baseline: driest fuel first"), "",
          "Two questions are answered here. *Historical detection ranking* knows where fire was detected over the last three days, "
          "so much of its skill is following fires that are already burning; the fair baseline for it is the "
          "persistence row. *New-fire risk* knows nothing about current fires and was tested separately "
          "for pre-positioning in simulation.", "",
          reading(R), "",
          "What each kind of input contributes (same test, gradient boosting):", "",
          "| Inputs | ROC AUC | Average precision | Fires in the top 5 % |", "|---|---|---|---|"]
    for name in variants:
        k = "gradient boosting" if name == ALL else f"boosting: {name}"
        md.append(f"| {name} | {R[k]['roc_auc']:.3f} | {R[k]['average_precision'] * 100:.2f} % | {R[k]['fires_in_top_5pct'] * 100:.0f} % |")
    md += ["", "Year by year (historical model / new-fire model / persistence baseline):", "",
           "| Test year | Fire cell-days | ROC AUC | Average precision | Fires in the top 5 % |", "|---|---|---|---|---|"]
    for ty, m in results["by_year"].items():
        g, lg, pf = m["gradient boosting"], m[NEW], m["yesterday's fires only"]
        if "roc_auc" not in g:
            md.append(f"| {ty} | {g['fire_cell_days']} | no fires to score | | |")
            continue
        md.append(f"| {ty} | {g['fire_cell_days']} | {g['roc_auc']:.3f} / {lg['roc_auc']:.3f} / {pf['roc_auc']:.3f} | "
                  f"{g['average_precision'] * 100:.2f} / {lg['average_precision'] * 100:.2f} / {pf['average_precision'] * 100:.2f} % | "
                  f"{g['fires_in_top_5pct'] * 100:.0f} / {lg['fires_in_top_5pct'] * 100:.0f} / {pf['fires_in_top_5pct'] * 100:.0f} % |")
    sb = results["spatial_block"]["pooled"]
    drop = main_m["roc_auc"] - sb["gradient boosting"]["roc_auc"]
    drop_new = R[NEW]["roc_auc"] - sb[NEW]["roc_auc"]
    md += ["", "## Held out in space as well as time", "",
           "The test above holds out a year, not a place: every cell of a test year was also in the training years, "
           "and neighbouring cells look alike. To see how much of the skill is the model having memorised places, the "
           f"region was cut into {BLOCK_KM} km blocks dealt into four interleaved groups, and each group in each test "
           "year was predicted by a model that had seen neither that year nor any cell of that group.", "",
           "| Model | ROC AUC, year held out | ROC AUC, year and place held out | Fires in the top 5 %, year held out | year and place held out |",
           "|---|---|---|---|---|",
           f"| Historical detection ranking | {main_m['roc_auc']:.3f} | {sb['gradient boosting']['roc_auc']:.3f} | "
           f"{main_m['fires_in_top_5pct'] * 100:.0f} % | {sb['gradient boosting']['fires_in_top_5pct'] * 100:.0f} % |",
           f"| New-fire risk | {R[NEW]['roc_auc']:.3f} | {sb[NEW]['roc_auc']:.3f} | "
           f"{R[NEW]['fires_in_top_5pct'] * 100:.0f} % | {sb[NEW]['fires_in_top_5pct'] * 100:.0f} % |", "",
           (f"Reading: holding the place out as well costs {drop:.3f} of ROC AUC for the historical model and {drop_new:.3f} for "
            "the new-fire model. " + ("The skill is not just memory of places." if max(drop, drop_new) < 0.03 else
                                       "Part of the skill is knowing the place; the right-hand columns are the fairer figures "
                                       "for a place the model has no history of.")),
           "The inputs that count fires around a cell reach up to a few kilometres, so a little information still crosses "
           "block edges."]
    c = results["calibration"]
    md += ["", "## Are the probabilities right?", "",
           f"Over the test years the model predicted {c['predicted_total']:.0f} fire cell-days in total; {c['observed_total']} happened.", "",
           "| Risk band (by predicted risk) | Cell-days | Predicted fires | Observed fires |", "|---|---|---|---|"]
    md += [f"| {v['band']} | {v['cell_days']:,} | {v['predicted_fires']:.1f} | {v['observed_fires']} |" for v in c["bands"]]
    ratio = c["observed_total"] / max(c["predicted_total"], 1e-9)
    md += ["", ("The totals agree to within a quarter." if 0.8 <= ratio <= 1.25 else
                f"The model is off by a factor of {max(ratio, 1 / ratio):.1f} in total ("
                + ("too few" if ratio > 1 else "too many") + " fires predicted). Fire totals swing several-fold between "
                "years and the model only knows the average of the years it was trained on, so the ranking of cells "
                "can be trusted further than the probabilities themselves.")]
    md += ["", "## What the model leans on", "", "Share of the model's total gain, top ten inputs:", "",
           "| Input | Share |", "|---|---|"]
    md += [f"| {k} | {v * 100:.1f} % |" for k, v in importance[:10]]
    md += ["", "Gain says what the trees split on. What moves individual predictions is better shown by SHAP values "
           f"(LightGBM's TreeSHAP, over all {int((yl_ == 1).sum())} fire cell-days of {years[-1]} and as many other cell-days). "
           "Share of the mean absolute SHAP value, top ten inputs:", "", "| Input | Share |", "|---|---|"]
    md += [f"| {k} | {v * 100:.1f} % |" for k, v in shap_rank[:10]]
    s = results["siting"]
    md += ["", "## Using the model: where to station units", "",
           f"Bases were chosen using only data up to {s['decided_with_data_until']}, then judged against the "
           f"{s['fire_cell_days_judged']} fire cell-days that happened in {s['judged_on_years'][0]} to {s['judged_on_years'][-1]}. "
           f"A base may go in any of the {s['candidate_cells']} cells with buildings. Distance is straight-line "
           "(we have no road data), so this compares siting rules, it does not predict response times.", "",
           "Mean distance from a later fire to its nearest base, and the share of later fires within 10 km:", "",
           "| Bases | From the model's risk map | From where it burned before | In the largest towns | Even coverage |",
           "|---|---|---|---|---|"]
    for e in s["rows"]:
        md.append(f"| {e['bases']} | " + " | ".join(
            f"{e[n]['mean_km']:.1f} km, {e[n]['within_10_km'] * 100:.0f} %"
            for n in ("model risk map", "where it burned before", "largest towns", "even coverage of the region")) + " |")
    others = ("where it burned before", "largest towns", "even coverage of the region")
    wins = sum(e["model risk map"]["mean_km"] < min(e[n]["mean_km"] for n in others) - 0.05 for e in s["rows"])
    ties = sum(abs(e["model risk map"]["mean_km"] - min(e[n]["mean_km"] for n in others)) <= 0.05 for e in s["rows"])
    n_cases = len(s["rows"])
    near = sum(e["model risk map"]["within_10_km"] > max(e[n]["within_10_km"] for n in others) + 0.005 for e in s["rows"])
    gain = float(np.mean([min(e[n]["mean_km"] for n in others) - e["model risk map"]["mean_km"] for e in s["rows"]]))
    if wins > n_cases / 2 and near > n_cases / 2:
        verdict = "On this evidence the model's map is the better siting rule."
    elif wins + ties <= n_cases / 2 and near <= n_cases / 2:
        verdict = ("That is not evidence that the model improves siting. Its ranking of cells is real (see the tables "
                   "above) but it does not translate into better-placed bases here.")
    else:
        verdict = ("A mixed result: a modest edge for the model's map on one measure and not on the other. We would not "
                   "claim more than that it is no worse than the best simple rule.")
    md += ["", f"Reading: on mean distance the model's map gave the closest bases in {wins} of {n_cases} cases, tied in {ties}, "
           f"and was beaten by a simpler rule in {n_cases - wins - ties}; averaged over the cases it is {abs(gain):.1f} km "
           f"{'closer than' if gain >= 0 else 'farther than'} the best simple rule. On the share of later fires within 10 km "
           f"it was the best in {near} of {n_cases}. {verdict}"]
    md += ["", "## Limits", "",
           "- A satellite detection is not the same as an ignition: small, short or cloud-covered fires are missed, and one "
           "large fire produces many detections on neighbouring cells and following days.",
           "- Weather comes from four reanalysis series, each cell using the nearest. It cannot see local wind.",
           "- Fire totals swing several-fold from year to year, so year-by-year scores swing too. The pooled scores hide that; "
           "the year table shows it.",
           "- The fire-history inputs make the model partly a map of where fire has been. The table of inputs shows how much "
           "is left without them.",
           "- Land cover is a single 2021 map used for all years.", ""]
    (ROOT / "docs" / "RISK_MODEL.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({k: {m: (round(v, 4) if isinstance(v, float) else v) for m, v in R[k].items()} for k in R}, indent=1))
    print("calibration:", c["predicted_total"], "predicted vs", c["observed_total"], "observed")
    print("top inputs:", importance[:8])
    print(f"done in {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    main()
