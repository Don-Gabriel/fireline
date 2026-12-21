# The Blackout

The bonus mission asks what a desk could infer when four sensors disagree or go silent. Fireline estimates four probabilities for every cell and gives the same six units revised assignments at each checkpoint. These are synthetic benchmark predictions. The organisers have supplied no BLIND01 or BLIND02 labels.

## Run it in the desk

Start Fireline and open **Blackout → Run from ZIP**. Choose the original wind-shift archive. The local server checks the inputs, fits the separate CAL01 estimator, runs both blind scenarios and produces a new set of assignments. Select **Download results** before closing the desk. The calculation works offline and needs no hosted model or API key.

This option keeps the uploaded archive in a temporary folder only during the calculation. It stores completed results in server memory until the next successful run or shutdown. An invalid upload leaves the previous complete replay available. Use a private local desk. Anyone with desk access can download the generated results.

**Try the wind reversal.** Select **CAL01 → 9 h → New in 30 min**. Between steps 42 and 54, the estimated wind direction shifted from 204° to 27°. Of the 100 cells Fireline ranked highest at step 54, 41 became newly affected. The previous model found 16 and the wind baseline found 20. Another 185 new cells were outside Fireline’s top 100.

![Fireline at step 54 showing the 30-minute forecast, a comparison of three rankings, six unit decisions and packet counts](img/blackout.png)

For a private, cell-by-cell deadline audit, add `--timing-review` to both CLI commands in this guide. [Read the timing columns](BLACKOUT_DISPATCH.md#optional-timing-review).

## What happens after dispatch?

The [dispatch study](DISPATCH_STUDY.md) isolates the choice of crew assignment rule using the same forecast. Its fixed CAL01 audit checks treatment timing separately from the simulated outcomes.

The participant replay has fixed outcomes. In [Live trial](TRIALS.md) the same dispatcher changes an independent simulation when a line finishes in time. After **Run from ZIP**, the desk retains the CAL01 estimators and fleet in memory for that exercise. Select **Blackout edge** to test the submitted method. **Terrain + edge** is a separate experiment. Neither live mode writes to the submission.

## Reproduce from the command line

Use Python 3.11 with [the desk dependencies](../requirements-run.txt) installed. Keep the original ZIP outside the repository. Substitute its local path for PATH_TO_ZIP.

```sh
python scripts/blackout.py PATH_TO_ZIP
python scripts/blackout.py PATH_TO_ZIP --verify
python scripts/blackout_stress.py PATH_TO_ZIP --check
python -m fireline
```

Open **Blackout**. Select the scenario, elapsed time and a layer. Click a cell or use arrow keys to compare all four estimates. Select a unit to see its target. The dashed connector joins endpoints and does not represent a travel route. The count between 25% and 75% describes ambiguous predictions. It is not a statistical interval.

The stress test writes paired 30-minute metrics to `outputs/blackout-stress.json`. The check compares the nine stress cases and four checkpoint AP pairs with the [public record](../data/results/blackout.json). The command-line run writes `outputs/blackout/Fireline-Blackout.zip`. The replay uses the adjacent JSON files. A server may point to that folder with `FIRELINE_BLACKOUT_DIR`. For the standalone Windows build place the replay folder named `blackout` alongside the executable. The input archive, learned weights, forecasts and dispatch records stay out of the public repository.

| File in the generated archive | Contents |
|---|---|
| predictions.csv | 40,960 distinct rows keyed by scenario_id, cutoff_step and cell_id. Four probability columns use the supplied calibration names. |
| dispatch.csv | 60 unit records, including holds. ETA and finish times are minutes relative to the cutoff. The route field lists treatment targets. |
| audit.json | Source digests, packet use by checkpoint, conflicts, rejections and wind estimates. |
| development.json | CAL01 results for the new forecast, previous model, wind baseline and learned component, plus checkpoint counts. |

The participant PDF has SHA-256 `21e9006cbac9107def9d56da1c6813838bb6cc307dcaf93ada2854c707db85b1`. The ZIP digest is in the [results record](../data/results/blackout.json).

The release specifies targets but supplies no named submission template. These filenames and column ordering are our export convention. Check the portal before sending. Verification regenerates all replay files and the ZIP in a temporary directory and compares every byte on the same machine.

## Time and target definitions

The [reader](../fireline/blackout.py) used by the [shared runner](../fireline/blackout_run.py) checks the grid and forecast horizons. Each step spans ten minutes. The five cutoffs at steps 18, 30, 42, 54 and 66 are two hours apart. Each 64 × 64 cell grid has a 100 m pitch. Row-major C0000 through C4095 agree with the supplied coordinates. Repeated terrain IDs collapse to a median. Feet convert to metres and invalid fuel and moisture values use medians by cover. Rock is excluded, giving 3,890 burnable cells. This matches the CAL01 mask.

For each scenario we retain only packets with `0 <= event_step <= available_step <= cutoff_step`. This happens before deduplication, anomaly checks or feature computation. Packet IDs are deduplicated by earliest arrival. A delayed observation describes its event time. It never moves the clock back. A [test](../tests/test_blackout.py) adds late duplicates, impossible event times and other scenarios and requires identical features.

- **burning_now** is the probability of active fire at the cutoff.
- **affected_now** includes active fire and earlier affected cells. It cannot decrease with time.
- **new_affected_3** is the joint probability of being unaffected now and becoming affected within 30 minutes.
- **new_affected_6** includes the previous event and extends the horizon to 60 minutes. Its sum with affected_now cannot exceed one.

## How the fire edge moves

A wind-driven circle gave a useful first estimate, but the actual fire ran ahead in some directions and lagged in others. At step 54 the previous model ranked 19 already affected cells in its top 100 for **new** spread. A cell can only become newly affected once.

1. **Filter the reports.** Convert percentages to fractions, reject invalid readings and reduce the influence of late or conflicting packets. For each station, convert speeds to m/s and wind directions to vectors. Use the median of available stations at each event time. Carry earlier values through gaps, with zero drift until the first valid wind report.
2. **Keep the previous forecast as a control.** Four conditional LightGBM models use terrain, weather and heat at several time and distance scales. Their probabilities are averaged with a wind-driven front advancing 0.48 cells per step, displaced by 0.023 times the accumulated wind vectors. The control tracks its own cumulative probabilities independently of the new method.
3. **Locate the edge.** The [edge estimator](../fireline/blackout_edge.py) compares 81 possible positions from ten cells behind to ten cells ahead of a reference circle in 512 directions. Its reference uses a wind displacement factor of 0.03. For every packet it places the reference at the measurement time. A hot report supports positions where the cell would have been in a burning band about five steps wide. A cool report weakens that evidence. Recent readings count more. Nearby directions share evidence across about three cells of arc.
4. **Forecast when the edge will arrive.** Use the resulting distribution of positions and the last three wind estimates to project arrival probabilities at the checkpoint and three and six steps later. Subtract the current cumulative probability from each future estimate to count new spread. Blend 80% of this estimate with 20% of the previous method to retain learned and terrain information. Preserve cumulative mass across checkpoints and rescale future spread to fit the remaining probability.
5. **Degrade gracefully.** With no usable wind reports the edge estimate uses heat alone with zero wind drift. With no usable near-edge heat from the last 60 minutes, use the previous method and preserve any already affected probability. A total outage leaves little evidence about the true fire.
6. **Assign the units.** The [dispatcher](BLACKOUT_DISPATCH.md) receives only the four probability grids and burnable mask. Orders are computed before scoring. The replay cannot measure suppression effects because orders do not change later packets.

## Development results

For each later CAL01 checkpoint, train LightGBM only on earlier checkpoints whose 60-minute targets have resolved. At the first checkpoint the previous method uses the wind baseline alone. We exclude that warm-up from the pooled comparison to match the original evaluation. The four later cutoffs give 16,384 cell-checkpoint pairs including 824 newly affected within 30 minutes.

<!-- table: blackout -->
| Target | ROC AUC | AP | Previous AP | Wind AP | Brier | Previous Brier | Wind Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| Burning now | 0.948 | 0.571 | 0.408 | 0.329 | 0.0478 | 0.0576 | 0.0624 |
| Affected so far | 0.989 | 0.978 | 0.973 | 0.963 | 0.0375 | 0.0453 | 0.0526 |
| New by 30 min | 0.922 | 0.357 | 0.234 | 0.237 | 0.0376 | 0.0416 | 0.0420 |
| New by 60 min | 0.927 | 0.535 | 0.392 | 0.387 | 0.0562 | 0.0649 | 0.0670 |
<!-- /table -->

Average precision (AP) measures how well the ranking finds positives. Higher is better. Brier score measures mean squared probability error. Lower is better. The new forecast improves both measures on all four tasks in this development replay.

### How well did each checkpoint predict new spread within 30 minutes?

Each method picks its own 100 highest-ranked cells. The hit counts show how many of those cells became newly affected. AP uses all 4,096 cells at that checkpoint.

<!-- table: blackout_hits -->
| Step | Elapsed | All new cells | Fireline hits | Previous hits | Wind hits | AP | Previous AP |
|---|---:|---:|---:|---:|---:|---:|---:|
| 30 | 5 h | 127 | 46 | 43 | 31 | 0.398 | 0.385 |
| 42 | 7 h | 229 | 50 | 34 | 41 | 0.396 | 0.282 |
| 54 | 9 h | 226 | 41 | 16 | 20 | 0.288 | 0.172 |
| 66 | 11 h | 242 | 52 | 48 | 26 | 0.391 | 0.317 |
<!-- /table -->

The desk computes these counts only after committing each forecast and dispatch. Ties use cell ID. Across 400 selections, the new method identified 189 new cells, compared with 141 for the previous method and 118 for wind alone. This fixed-size comparison is separate from pooled AP, which considers the full ranking.

### What if reports stop arriving?

The [stress test](../scripts/blackout_stress.py) trains the same model on unmodified earlier CAL01 checkpoints for each pair. It then alters the inference stream, moving both thermal and weather arrival times for the delay test and removing a source for the outage tests. Each row compares the two methods on the same 30-minute target.

<!-- table: blackout_stress -->
| Packet stream | AP | Previous AP | Brier | Previous Brier |
|---|---:|---:|---:|---:|
| As received | 0.357 | 0.234 | 0.0376 | 0.0416 |
| All arrivals 30 min late | 0.351 | 0.234 | 0.0383 | 0.0419 |
| No DRONE_A | 0.350 | 0.215 | 0.0380 | 0.0424 |
| No DRONE_B | 0.349 | 0.227 | 0.0380 | 0.0420 |
| No GROUND_A | 0.360 | 0.238 | 0.0378 | 0.0414 |
| No SAT_A | 0.349 | 0.223 | 0.0379 | 0.0420 |
| No thermal or weather reports | 0.086 | 0.086 | 0.0477 | 0.0477 |
| No thermal | 0.210 | 0.210 | 0.0431 | 0.0431 |
| No weather | 0.191 | 0.108 | 0.0432 | 0.0487 |
<!-- /table -->

### What this can establish

We used CAL01 to develop and select the method, including wind response, smoothing, heat persistence and blend weights. Reweighting the original two components alone reached about 0.244 AP. The pure edge estimate reached 0.368 AP on 30-minute spread. We chose a blend for better ranking of the top 100 cells across the four checkpoints and to retain terrain evidence. These choices were informed by this same development fire. Nearby cells and successive checkpoints are correlated. The stress cases reuse the same labels.

The final bonus model trains on all five CAL01 checkpoints before processing either blind scenario. Neither blind scenario entered fitting or model selection. The original Fireline freeze, historical transitions and future reference weather stay outside the bonus estimator. See the [frozen reference comparison](ORGANISERS_TEST.md) for the separate experiment. Only the organisers can establish blind performance.
