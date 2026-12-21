# Can a crew finish before the forecast spread?

**Release decision.** Keep the original dispatcher for the submission. Both alternatives increased area reached at eight hours in their primary tests. See the [follow-up](#second-test) below.

**First test.** During partial outages it completed 25.13 cells per run against 21.86, but reached area increased by **1.60 ha** on average. The 95% interval for that increase is 0.96–2.29 ha. More work finished, yet its placement was less effective in aggregate. Both policies recorded zero full stops in those 360 cases. The 720 comparisons meet the sample plan and fail the benefit rule.

## Paired simulation

Each pair starts with identical terrain, ignition, weather, sensor noise, fleet, and four probability maps. The two runs use **Blackout edge** throughout. Only the dispatch score changes. Each simulated fire affects its own subsequent sensor reports. A firebreak works only if the cell can still be treated after the fire advances at the completion step.

The [prospective plan](superpowers/plans/2026-12-21-fireline.md) defined the primary wind turns and loss conditions, seeds and adoption rule before this run. The [original 1,800 cases](TRIALS.md) changed the forecast and kept dispatch fixed. These 720 new cases change dispatch and keep the forecasting algorithm fixed.

The first figure in each pair is the incumbent. The second is the completion-aware candidate. A positive decrease means less area reached by eight hours. A win means the candidate reached less ground on that case. Attempts include treatments that arrived too late. Full stops require no remaining spreading edge at or after the wind turn.

| Condition | Pairs | Area at 8 h (ha) | Decrease (ha), 95% interval | Wins / ties / losses |
|---|---:|---:|---:|---:|
| Partial outage | 360 | 646.46 / 648.06 | -1.600 (-2.286 to -0.955) | 77 / 103 / 180 |
| Normal reports | 180 | 674.64 / 675.96 | -1.311 (-2.361 to -0.394) | 46 / 48 / 86 |
| Total outage | 180 | 677.52 / 677.70 | -0.178 (-0.978 to +0.489) | 63 / 61 / 56 |
| Partial · 1× | 120 | 137.20 / 139.61 | -2.408 (-3.750 to -1.258) | 8 / 56 / 56 |
| Partial · 2× | 120 | 505.06 / 507.51 | -2.450 (-3.783 to -1.167) | 25 / 23 / 72 |
| Partial · 4× | 120 | 1297.12 / 1297.06 | +0.058 (-0.917 to +1.083) | 44 / 24 / 52 |
| Partial · 90° | 180 | 674.40 / 676.11 | -1.706 (-2.683 to -0.783) | 41 / 47 / 92 |
| Partial · 180° | 180 | 618.52 / 620.01 | -1.494 (-2.322 to -0.689) | 36 / 56 / 88 |

| Condition | Attempts per case | Completed cells per case | Full stops |
|---|---:|---:|---:|
| Partial outage | 25.94 / 27.92 | 21.86 / 25.13 | 0 / 0 |
| Normal reports | 25.62 / 27.77 | 20.56 / 24.33 | 0 / 0 |
| Total outage | 25.94 / 27.93 | 22.03 / 24.83 | 0 / 0 |
| Partial · 1× | 25.98 / 27.89 | 25.80 / 27.84 | 0 / 0 |
| Partial · 2× | 25.90 / 27.95 | 22.86 / 26.06 | 0 / 0 |
| Partial · 4× | 25.93 / 27.92 | 16.93 / 21.49 | 0 / 0 |
| Partial · 90° | 25.88 / 27.90 | 20.95 / 24.47 | 0 / 0 |
| Partial · 180° | 26.00 / 27.94 | 22.78 / 25.79 | 0 / 0 |

### How to interpret the intervals

All five existing landscapes and twelve seeds (4100–4111) contribute the same three rates. A partial outage removes one drone and delays satellite reports. Both 90° and 180° turns are included. Normal reporting and total outages use a 90° turn. Each of the 60 site-seed groups stays together during 10,000 paired bootstrap draws. The primary result pools the 360 partial outages. The other rows are secondary or descriptive. Each rate and turn breakdown reuses the primary cases.

Some random draws share a seed across landscapes. Keeping all five sites together within each seed gives a sensitivity interval of **-2.214 to -1.033 ha** for the primary effect. The [machine-readable summary](../data/results/dispatch_summary.json) also breaks out the sites. These intervals describe this simulator and sampling design. They cannot establish field performance or accuracy on blind labels.

## What the candidate changes

The [dispatcher](../fireline/blackout_dispatch.py) plans a treatment after travel and one 10-minute work interval. Let p and q be the cumulative newly affected probabilities by minute 30 and 60. If completion is at minute f, estimate remaining risk in the two bins as

```text
p × clip((30 − f) / 30, 0, 1) + (q − p) × clip((60 − f) / 30, 0, 1)
```

This assumes uniform arrival within each 30-minute bin. At minute 30 it gives credit only to the second bin. At minute 60 it gives zero. The incumbent's [two-window rule](BLACKOUT_DISPATCH.md) can reward a cell for earlier risk. Both use the same movement graph, travel speed, existing risk weights, joint assignment, line extension, staging and cooldown. Neither has telemetry about whether a scheduled treatment succeeded.

## Fixed replay diagnostic

On CAL01, commit each forecast and the two schedules before reading the labels for that checkpoint. The first forecast uses the available observations. Later models may use only earlier resolved CAL01 labels. The table counts **treatment cells** across all five checkpoints. It excludes transit and holds.

| Dispatch rule | Targets | Burning now | Affected earlier | New by 30 | New in 30–60 | Outside 60 | New by completion, lower bound |
|---|---:|---:|---:|---:|---:|---:|---:|
| Legacy | 41 | 8 | 0 | 12 | 10 | 11 | 16 |
| Arrival | 39 | 4 | 0 | 14 | 9 | 12 | 13 |

On the original 41 targets, eight cells were already burning. A further 16 became affected no later than scheduled completion. That is a lower bound, since events inside each bin have no precise timestamp. The first candidate reduced the combined count to 17 of 39. It still increased simulated burned area.

The last column is a **subset** of newly affected cells. Count a first-bin hit only if work finished at or after minute 30. Count a second-bin hit only at minute 60. The exact event time inside each bin is unknown. Cells burning or affected at issue have their own columns. The historical replay does not respond to interventions, so these counts diagnose timing and cannot estimate area saved.

## Second test

After the first result, we recorded a [new rule and sample](superpowers/plans/2026-12-21-fireline.md) before running fresh seeds 4200–4211. The second candidate divides remaining forecast mass by the intervals left after treatment, still assigning zero at minute 60. It multiplies the original weight by one plus mean 60-minute spread in a 3 × 3 neighbourhood. A crew with load remaining may wait on the way back if every in-grid cell within two rows and columns has estimated cumulative exposure below 0.20 at minute 60. Empty crews return as before. The full simulation scores the combined change. We cannot isolate the effect of each part.

The original policy reached **621.67 ha** on average with partial sensor loss. The second candidate reached **623.25 ha**. The stricter 97.5% interval for the increase was **0.82 to 2.36 ha**. The 95% sensitivity interval grouping all sites by seed was 1.19 to 1.97 ha. The two attempts used different starting fires. Compare each candidate only to its own paired control.

| Condition | Pairs | Area at 8 h (ha) | Decrease (ha), 95% interval | Wins / ties / losses |
|---|---:|---:|---:|---:|
| Partial outage | 360 | 621.67 / 623.25 | -1.581 (-2.272 to -0.911) | 97 / 98 / 165 |
| Normal reports | 180 | 610.57 / 611.31 | -0.739 (-1.578 to +0.139) | 54 / 56 / 70 |
| Total outage | 180 | 613.93 / 614.48 | -0.550 (-1.128 to -0.022) | 37 / 75 / 68 |
| Partial · 1× | 120 | 119.05 / 119.82 | -0.767 (-1.442 to -0.100) | 23 / 65 / 32 |
| Partial · 2× | 120 | 470.21 / 472.60 | -2.392 (-3.875 to -1.033) | 34 / 18 / 68 |
| Partial · 4× | 120 | 1275.74 / 1277.33 | -1.583 (-2.800 to -0.433) | 40 / 15 / 65 |
| Partial · 90° | 180 | 610.52 / 611.79 | -1.272 (-2.111 to -0.467) | 48 / 52 / 80 |
| Partial · 180° | 180 | 632.81 / 634.70 | -1.889 (-3.067 to -0.744) | 49 / 46 / 85 |

| Condition | Attempts per case | Completed cells per case | Full stops |
|---|---:|---:|---:|
| Partial outage | 24.84 / 16.56 | 20.85 / 14.27 | 0 / 0 |
| Normal reports | 24.71 / 17.06 | 20.06 / 14.31 | 0 / 0 |
| Total outage | 26.01 / 16.11 | 22.17 / 14.44 | 0 / 0 |
| Partial · 1× | 24.90 / 16.59 | 24.75 / 16.54 | 0 / 0 |
| Partial · 2× | 24.83 / 16.44 | 22.11 / 14.94 | 0 / 0 |
| Partial · 4× | 24.80 / 16.63 | 15.69 / 11.33 | 0 / 0 |
| Partial · 90° | 24.86 / 16.64 | 20.51 / 14.21 | 0 / 0 |
| Partial · 180° | 24.83 / 16.47 | 21.19 / 14.34 | 0 / 0 |

| Dispatch rule | Targets | Burning now | Affected earlier | New by 30 | New in 30–60 | Outside 60 | New by completion, lower bound |
|---|---:|---:|---:|---:|---:|---:|---:|
| Legacy | 41 | 8 | 0 | 12 | 10 | 11 | 16 |
| Front | 16 | 1 | 0 | 2 | 2 | 11 | 2 |

This variant planned just 16 CAL01 treatment cells, with 11 outside the observed 60-minute footprint. It also attempted less work in simulation. Reducing the late count alone can reward a policy that sends too few units. Neither candidate met the area criterion. The [second set of synthetic pairs](../data/results/front_pairs.jsonl), [summary](../data/results/front_summary.json) and [CAL01 audit](../data/results/front_calibration.json) remain available for review.

## Reproduce

The [study code](../scripts/dispatch_study.py) validates the complete design. The [paired synthetic rows](../data/results/dispatch_pairs.jsonl) contain no participant records. The [CAL01 totals](../data/results/dispatch_calibration.json) are aggregates only. The first two commands check the synthetic pairs and tables offline. The last two regenerate all cases and the fixed replay from a local copy of the participant release. Lower the worker count when memory is limited.

```sh
python scripts/dispatch_study.py --report-only
python scripts/dispatch_study.py --candidate front --report-only
python scripts/dispatch_study.py PATH_TO_ZIP --workers 4 --check
python scripts/dispatch_study.py PATH_TO_ZIP --candidate front --workers 2 --check
```
