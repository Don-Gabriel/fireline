# Reproducing the Fireline benchmarks

## Participant release update, 21 December

The synthetic bonus mission has a separate [development and evaluation procedure](BLACKOUT.md). Its brief permits development on CAL01. Only this new estimator learns from CAL01. It uses neither blind scenario for fitting. The original Fireline models remain frozen. The [reference experiment](ORGANISERS_TEST.md) uses the supplied static grid, weather and fleet with that freeze. Main challenge labels and blind outcomes are unavailable.

From the repository root, use Python 3.11 and install [the runtime and experiment dependencies](../requirements-run.txt) once with `python -m pip install -r requirements-run.txt`. The public terrain, weather, satellite records, model files and test forecast are included in the checkout.

The [closed-loop trials](TRIALS.md#reproduce-or-audit) are separate from the core reproduction command. All published synthetic trial summaries can be checked without the participant release. A full rerun needs the original ZIP for the CAL01 fit and fleet.

## Additional release checks, 22 December

The [dispatch study](DISPATCH_STUDY.md) reports treatment timing alongside paired area and full-stop outcomes. The [historical ignition ranking](TRANSITIONS.md) scores a frozen model. The [reference grid audit](ORGANISERS_TEST.md) preserves the original interpretation and measures three changes. The [engineering log](ENGINEERING_LOG.md) records the corrections to crew accounting. These exercises have different labels and horizons.

Use the participant ZIP locally. The first reference run saves a control for the second run to verify.

```sh
python scripts/freeze_models.py
python scripts/validate_transitions.py --zip PATH --check
python scripts/dispatch_study.py --report-only
python scripts/dispatch_study.py PATH --workers 4 --check
python scripts/dispatch_study.py --candidate front --report-only
python scripts/dispatch_study.py PATH --candidate front --workers 2 --check
python scripts/blackout_reference.py --zip PATH
python scripts/blackout_reference.py --zip PATH --check
```

## Check all offline experiments

```sh
python scripts/reproduce.py --all --check --jobs 4
```

This runs 23 steps in a temporary directory. It starts with empty simulation outputs, sets `FIRELINE_OFFLINE=1` and uses the included public data. It leaves published results, frozen models, documents and any existing local runs intact. It needs no hosted model credentials, organiser files or live weather. Use `--all --list` to print the plan without running it.

The script prints the elapsed time of each step and exits with a nonzero status on failure or disagreement. The full check includes slow growth simulations and training experiments. The historical [reproduction record](../data/results/reproduce.json) covers the shorter scorecard workflow. Its timings cannot predict how long the full check will take on another computer. The worker count controls parallel simulation jobs. Model builders retain their own training thread settings.

The historical logistic regression baseline is sensitive to how OpenBLAS adds floating-point values. In a replay with Python 3.11 on Windows, changing from 16 threads to one changed its pooled average precision from 0.03784 to 0.03737. The gradient boosting scores stayed the same. The isolated `risk` check sets `OPENBLAS_NUM_THREADS=16` for that process to match the recorded environment. Other BLAS implementations or library versions can still give different results. The check reports any disagreement under the same comparison rules. To investigate that step alone, run `python scripts/reproduce.py --only risk --check`.

| Stage | What the check does | Reference |
|---|---|---|
| Frozen settings | Verifies model hashes and configured defaults before the response experiments | [Freeze manifest](../data/model/FROZEN.json) |
| Eleven run tables | Replays four-site scenarios, alternative ignition locations, three spread rates, station placement, generated landscapes, crew counts and single-process timing | [Table digests](../data/results/reproduce.json) |
| Satellite growth | Repeats the distance checks, multiplier tests and terrain sensitivity | [Growth results](../data/results/inputs/growth_validation.json) |
| Coordination and lower bounds | Uses the regenerated six-strategy table to check duplicate targets, unit time, unavoidable burn, small exact cases and action costs | [Coordination](../data/results/coordination.json) and [gap](../data/results/gap.json) |
| Additional locations | Runs 20 locations under five conditions at three spread rates | [District comparison](../data/results/district.json) |
| Faster spread | Checks the doubled-rate table digest before replaying two first-order policies. Evaluates the rainfall correction separately | [First orders](../data/results/robust.json) and [correction](../data/results/inputs/spread_correction.json) |
| Daily bulletin | Times warm runs on a saved forecast and on the historical replay with an empty cache. The benchmark checks identical repeated maps | [Saved forecast](../tests/data/open_meteo_forecast.json) and [timing record](../data/results/bulletin_timing.json) |
| Predictive models | Repeats the calibration experiment, main model evaluation and portable model evaluations on public data. Training writes only to temporary copies after the frozen-model runs | [Calibration](../data/results/calibration.json), [risk metrics](../data/results/inputs/risk_metrics.json) and [portable results](../data/model/risk_portable.json) |
| Evidence | Rebuilds the published summaries and paired intervals from the new tables, generated reports and archived hosted evaluation | [Evidence](../data/results/evidence.json) |

### What a match means

- The CSV comparison removes `run_s`, `plan_ms` and `plan_ms_max`, rounds numeric entries to nine decimal places, then compares the table digest. Changing the job count should leave the case order and measured outcomes intact.
- JSON comparisons check the measurements, including all paired intervals, against the published summaries. Counts must match exactly. Floating-point values may differ by at most 0.000000001 to allow for rounding. The checks ignore generated timestamps, source paths for the new run, commit labels on gap and coordination, and measured execution times. The bulletin comparison retains sample counts, dates, forecast points and fixture identity. Wall-clock timings appear in the console and will vary.
- The last stage compares evidence with the published file. A matching scorecard alone cannot establish the quality of a model on new terrain or prove field performance. The [reference run](ORGANISERS_TEST.md) uses the original freeze in a separate process.

## Shorter checks and deliberate rebuilds

| Command | Behaviour |
|---|---|
| `python scripts/reproduce.py --check` | Checks the historical 12 steps in isolation, using archived growth, risk and hosted briefing summaries. |
| `python scripts/reproduce.py --check --only freeze` | Checks the freeze in a fresh temporary directory. |
| `python scripts/reproduce.py --check --only baselines coordination gap` | Regenerates the shared six-strategy table before both dependent checks. |
| `python scripts/reproduce.py --check --only double robust` | Regenerates and checks the doubled-speed table before the first-order test. |
| `python scripts/reproduce.py --check --only evidence` | Checks aggregation using historical scorecards and station results already present under `outputs/`. A fresh checkout needs the complete check above. |
| `python scripts/reproduce.py` | **Writes** the historical 12-step outputs, station report, evidence and reproduction record in the current checkout. Use a disposable checkout to keep an existing record intact. |
| `python scripts/build_evidence.py` | **Writes** evidence from existing local results. It refuses to replace the file if required inputs are missing. |

### Where archived results come from

The following files preserve the original JSON summaries from outside the historical 12-step command. Their content came from the named scripts. Copying a summary does not repeat that experiment.

| Included input | Producer | How it is used |
|---|---|---|
| [risk_metrics.json](../data/results/inputs/risk_metrics.json) | [build_risk_model.py](../scripts/build_risk_model.py) | Main risk-model scores. The complete check regenerates them. |
| [growth_validation.json](../data/results/inputs/growth_validation.json) | [validate_growth.py](../scripts/validate_growth.py) | Satellite distance validation. Half- and double-rate response tables always come from the scorecard runs. |
| [copilot_eval.json](../data/results/inputs/copilot_eval.json) | [copilot_eval.py](../scripts/copilot_eval.py) | Previously recorded hosted-model evaluation. Both checks reuse it. Neither contacts that service or repeats paid calls. |
| [spread_correction.json](../data/results/inputs/spread_correction.json) | [spread_correction.py](../scripts/spread_correction.py) | Reference for the correction experiment only. It is separate from the evidence builder. |

The [evidence builder](../scripts/build_evidence.py) prefers a report with the matching name under `outputs/` whenever present. Each rebuilt file records its actual report paths under `sources`. A damaged refresh raises an error instead of falling back silently. Review the source and the differences before changing any archived reference. The historical station experiment always generates its own `risk_link.json`.

Run `python -m pytest -q tests/test_reproduce.py` for the small offline tests of missing inputs, source selection, output isolation and result comparisons.
