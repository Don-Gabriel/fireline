# Can a crew finish before the forecast spread?

**Decision.** Reject the first candidate. During partial outages it completed 25.13 cells per run against 21.86, but reached area increased by **1.60 ha** on average. The 95% interval for that increase is 0.96–2.29 ha. More work finished, yet its placement was less effective in aggregate. Both policies recorded zero full stops in those 360 cases. The 720 comparisons meet the sample plan and fail the benefit rule.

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

All five existing landscapes and twelve seeds (4100–4111) contribute the same three rates. A partial outage removes one drone and delays satellite reports. Both 90° and 180° turns are included. Normal and total outages use a 90° turn. Each of the 60 site-seed groups stays together during 10,000 paired bootstrap draws. The primary result pools the 360 partial outages. The other rows are secondary or descriptive. Each rate and turn breakdown reuses the primary cases.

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

The last column is a **subset** of newly affected cells. Count a first-bin hit only if work finished at or after minute 30. Count a second-bin hit only at minute 60. The exact event time inside each bin is unknown. Cells burning or affected at issue have their own columns. The historical replay does not respond to interventions, so these counts diagnose timing and cannot estimate area saved.

## Reproduce

The [study code](../scripts/dispatch_study.py) validates the complete design. The [paired synthetic rows](../data/results/dispatch_pairs.jsonl) contain no participant records. The [CAL01 totals](../data/results/dispatch_calibration.json) are aggregates only. The first command checks the tables offline. The second regenerates all cases and the fixed replay from a local copy of the participant release.

```sh
python scripts/dispatch_study.py --report-only
python scripts/dispatch_study.py PATH_TO_ZIP --workers 4 --check
```
