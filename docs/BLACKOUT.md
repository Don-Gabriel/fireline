# The Blackout

The bonus mission asks what a desk could infer when four sensors disagree or go silent. Fireline estimates four probabilities for every cell and gives the same six units revised assignments at each checkpoint. These are synthetic benchmark predictions. The organisers have supplied no BLIND01 or BLIND02 labels.

## Run it in the desk

Start Fireline and open **Blackout → Run from ZIP**. Choose the original wind-shift archive. The local server checks the inputs, fits the separate CAL01 estimator, runs both blind scenarios and produces a new set of assignments. Select **Download results** before closing the desk. The calculation works offline and needs no hosted model or API key.

This option keeps the uploaded archive in a temporary folder only during the calculation. It stores completed results in server memory until the next successful run or shutdown. An invalid upload leaves the previous complete replay available. Use a private local desk. Anyone with desk access can download the generated results.

![Fireline after a local run, showing the CAL01 60-minute forecast, assigned units and packet counts](img/blackout.png)

## Reproduce from the command line

Use Python 3.11 with [the desk dependencies](../requirements-run.txt) installed. Keep the original ZIP outside the repository. Substitute its local path for PATH_TO_ZIP.

```sh
python scripts/blackout.py PATH_TO_ZIP
python scripts/blackout.py PATH_TO_ZIP --verify
python -m fireline
```

Open **Blackout**. Select the scenario, elapsed time and a layer. Click a cell or use arrow keys to compare all four estimates. Select a unit to see its target. The dashed connector joins endpoints and does not represent a travel route. The count between 25% and 75% describes ambiguous predictions. It is not a statistical interval.

The command-line run writes `outputs/blackout/Fireline-Blackout.zip`. The replay uses the adjacent JSON files. A server may point to that folder with `FIRELINE_BLACKOUT_DIR`. For the standalone Windows build place the replay folder named `blackout` alongside the executable. The input archive, learned weights, forecasts and dispatch records stay out of the public repository.

| File in the generated archive | Contents |
|---|---|
| predictions.csv | 40,960 distinct rows keyed by scenario_id, cutoff_step and cell_id. Four probability columns use the supplied calibration names. |
| dispatch.csv | 60 unit records, including holds. ETA and finish times are minutes relative to the cutoff. The route field lists treatment targets. |
| audit.json | Source digests, packet use by checkpoint, conflicts, rejections and wind estimates. |
| development.json | CAL01 comparison against a wind-driven baseline and the learned component. |

The participant PDF has SHA-256 `21e9006cbac9107def9d56da1c6813838bb6cc307dcaf93ada2854c707db85b1`. The ZIP digest is in the [results record](../data/results/blackout.json).

The release specifies targets but supplies no named submission template. These filenames and column ordering are our export convention. Check the portal before sending. Verification regenerates all replay files and the ZIP in a temporary directory and compares every byte on the same machine.

## Time and target definitions

The [reader](../fireline/blackout.py) used by the [shared runner](../fireline/blackout_run.py) checks the grid and forecast horizons. Each step spans ten minutes. The five cutoffs at steps 18, 30, 42, 54 and 66 are two hours apart. Each 64 × 64 cell grid has a 100 m pitch. Row-major C0000 through C4095 agree with the supplied coordinates. Repeated terrain IDs collapse to a median. Feet convert to metres and invalid fuel and moisture values use medians by cover. Rock is excluded, giving 3,890 burnable cells. This matches the CAL01 mask.

For each scenario we retain only packets with `0 <= event_step <= available_step <= cutoff_step`. This happens before deduplication, anomaly checks or feature computation. Packet IDs are deduplicated by earliest arrival. A delayed observation describes its event time. It never moves the clock back. A [test](../tests/test_blackout.py) adds late duplicates, impossible event times and other scenarios and requires identical features.

- **burning_now** is the probability of active fire at the cutoff.
- **affected_now** includes active fire and earlier affected cells. It cannot decrease with time.
- **new_affected_3** is the joint probability of being unaffected now and becoming affected within 30 minutes.
- **new_affected_6** includes the previous event and extends the horizon to 60 minutes. Its sum with affected_now cannot exceed one.

## Estimator

1. Convert percentage heat to fractions. Reject missing, invalid, unknown-source and out-of-grid reports. Square the bounded quality hint and discount latency. If reports for the same cell and event differ by more than 0.45, multiply their weights by 0.45. Aggregate heat, strong readings and coverage with four recency scales and three spatial scales. Each source also gets a separate feature.
2. Convert winds to m/s. Drop invalid wind vectors. Take median east and north components across stations per event step, then carry past values forward. Initial gaps use zero wind. A moving radial baseline uses a soft boundary at 0.48 cells per step displaced by 0.023 times accumulated wind components. These constants are development assumptions.
3. Fit four small LightGBM models on CAL01 only. Predict affected, active given affected, new in 30 given unaffected, and new in the following 30 conditional on remaining unaffected. Multiply conditional probabilities to form disjoint events. Average those estimates equally with the radial baseline. Preserve previously affected probability and scale the remaining probability mass accordingly.
4. Pass only the resulting probabilities and burnable mask to the [resource dispatcher](BLACKOUT_DISPATCH.md). This is a replay of the provided observation stream. Assignments do not rewrite later packets. Their effectiveness at suppressing fire is unknown.

## Development results

The first CAL01 checkpoint uses the radial estimate. At each later checkpoint we fit only on earlier CAL01 checkpoints whose 60-minute targets have resolved. The table pools 16,384 cell-checkpoint pairs over those four later cutoffs. We used this development split to choose an equal blend after finding that the wind baseline alone was competitive at future spread. These numbers describe that development exercise. One scenario and correlated cells give limited evidence about generalisation.

<!-- table: blackout -->
| Target | ROC AUC | AP | Brier | Radial AP | Radial Brier |
|---|---:|---:|---:|---:|---:|
| Burning now | 0.914 | 0.408 | 0.0576 | 0.329 | 0.0624 |
| Affected so far | 0.985 | 0.973 | 0.0453 | 0.963 | 0.0526 |
| New by 30 min | 0.890 | 0.234 | 0.0416 | 0.237 | 0.0420 |
| New by 60 min | 0.899 | 0.392 | 0.0649 | 0.387 | 0.0670 |
<!-- /table -->

ROC AUC measures ranking. Average precision (AP) is sensitive to rare positives. Lower Brier error is better. The blend improves Brier error over the radial baseline on all four targets. For 30-minute spread its average precision remains slightly lower. [Full metrics and archive digest](../data/results/blackout.json)

We trained the separate final bonus estimator on all five labelled CAL01 checkpoints before processing either blind scenario. The original Fireline models and settings stayed frozen. No blind inputs entered training. The bonus forecaster never reads reference future weather or historical transition labels. The [separate frozen comparison](ORGANISERS_TEST.md) uses the static reference grid, units and weather outside this pipeline.
