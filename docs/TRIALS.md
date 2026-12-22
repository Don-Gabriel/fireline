# Does a better 30-minute forecast change the outcome?

**The simulated fires burned slightly less area on average. We found no evidence of faster full containment.** We ran 1,800 matched scenarios on five landscapes. Each scenario includes the same fire with no response. The two experiments use different seeds, so only comparisons within an experiment are paired.

| Wind turns with partial sensor loss | Scenarios | Mean 30-minute AP | Mean area at 8 h | Mean reduction (95% interval) |
|---|---:|---:|---:|---:|
| Previous → Blackout edge | 360 | 0.088 → 0.102 | 634.40 → 633.44 ha | 0.96 ha (0.23 to 1.76) |
| Previous → Terrain + edge | 360 new | 0.086 → 0.393 | 657.83 → 654.76 ha | 3.07 ha (2.07 to 4.04) |
| Blackout edge → Terrain + edge | Same 360 new | 0.100 → 0.393 | 656.57 → 654.76 ha | 1.81 ha (0.89 to 2.71) |

Average precision (AP) measures how well a forecast ranks cells that will burn next. Higher is better. We score it once, at hour three, against the next 30 minutes of unopposed fire. Four cases in the first group and six in the second had no new cells to rank. All cases count toward the area and stop results.

The first reduction is **0.15%** of the previous forecast’s mean burned area. The trial-only terrain forecast reduced that mean by **0.47%** on new seeds. Its biggest gain came at the reference spread rate, **7.43 ha** or **5.7%**. At twice and four times that rate the intervals include zero. Better ranking alone cannot guarantee that a unit will arrive before the front.

## Run a one-minute demonstration

1. Start the [local desk](../README.md). For the measured models, open **Blackout → Run from ZIP** and select the original participant wind-shift ZIP. Wait for **Download results**. The model stays in server memory until shutdown or the next successful run. A saved replay alone does not load the model.
2. Choose **Live trial**. The desk defaults to **Blackout edge** on seed **3107**. Check for **CAL01 model loaded** before running. Without the ZIP, **Practice model** uses a sample fleet and compares wind alone with wind plus heat, with an optional terrain estimate. Practice outcomes are excluded from every table.
3. Select **Blackout edge** with **Masinagudi · 3107 · 1× · 90° · Partial**. Run and jump to **8 h**. The previous forecast reaches 245 ha and the submission reaches 243 ha. Change only the seed to **3108** and run again. The previous forecast reaches 218 ha and the submission reaches 238 ha. These examples show how the same method can help and hurt. See the [speaker notes](QUESTIONS.md#one-minute-live-comparison).

![Blackout edge at three hours with paired maps and the eight-hour result for seed 3107](img/trial.png)

### Optional follow-up with the experimental terrain forecast

1. Start with the first terrain experiment case, **Masinagudi · 3200 · 1× · 90° · Partial · Terrain + edge**. At **2 h** a drone goes silent and satellite reports take 30 minutes longer. At **3 h** inspect the same cell on both maps. The gold cells are the next 30-minute estimates. Numbered markers show the units and dashed lines point to their next targets.
2. Press **Play** or jump to **8 h**. Previous and unopposed each reach 100 ha. Terrain + edge reaches 93 ha. Switch to **Blackout edge** for the actual ZIP forecast method, which also reaches 100 ha here.
3. Return to **Terrain + edge**, change the seed to **3201** and run again. Its AP rises from 0.187 to 0.421 against the previous forecast, yet area increases from 348 to 350 ha. Choose **Thermal + weather** to see both responses converge. Change wind, site or speed to rerun at the same clock time.

## What these experiments measure

The [protocol](TRIAL_PROTOCOL.md) specifies the comparisons, controls and endpoints. We fixed the first scenarios before measuring them. We developed the terrain method after the first experiment and specified its test on different seeds before running the second. Neither experiment changes the [Blackout submission](BLACKOUT.md) or the frozen core models.

- Four Nilgiris terrain sheets and one synthetic hill landscape each use 12 seeds per experiment. Repeated settings share the ignition. Wind starts at 8 m/s, then turns at hour two. The moisture adjustment is −0.04. Reference, 2× and 4× scenarios use the same algorithms.
- Four heat feeds each sample 64 cells per ten-minute step with noise, errors and delays. Four weather observations per step have speed and direction errors. Only arrived packets with valid event times inform a forecast. Simulated wind on the display shows the test conditions.
- The same six-unit dispatcher plans at hours three, five and seven. It uses predicted risk, travel time, work, capacity and cooldown. A staging point on water moves to the nearest burnable cell for every arm. A completed line blocks a cell only if fire has yet to reach it. Late attempts use up scheduled effort. Feedback changes each arm’s subsequent observations.
- Each 100 m cell counts as one hectare once fire reaches it. A full stop requires no spreading edge to any available neighbour after the wind stabilises. In this simulator, slow spread can continue after visible flames fade. All fires remained unresolved at eight hours. The original minimum-cut planner uses different resources, timing and a 20-cell tolerance. Its containment times do not apply here.
- Blackout edge uses the CAL01 component and a moving heat front. Terrain + edge gives 80% weight to a separate travel-time estimate and 20% to Blackout edge. It knows the ignition and terrain, estimates a change in the reported wind and compares 15 possible spread rates against heat observations. It drops the terrain estimate when wind data are more than an hour old.
- The experimental estimate shares spread equations with the simulator. Real terrain does not make these simulated fires field validation. The organisers’ blind outcomes remain unknown. The trial tests a forecast change under one dispatch rule. It cannot establish which individual forecast cells caused an outcome.

## Did the submitted forecast improve again?

We also compared Blackout edge with the previous forecast on the second experiment's new seeds. This exploratory analysis uses only the partial outages. Each row subtracts the edge outcome from the previous outcome on the same fire. The pooled estimate reuses the two batches and adds no new simulations.

| Edge vs previous | Pairs | Previous AP | Edge AP | Mean reduction (ha) | 95% interval | Wins / ties / losses |
|---|---:|---:|---:|---:|---:|---:|
| Second experiment | 360 | 0.086 | 0.100 | 1.261 | 0.575 to 1.983 | 170 / 90 / 100 |
| Both experiments | 720 | 0.087 | 0.101 | 1.113 | 0.593 to 1.647 | 335 / 178 / 207 |

Resampling whole seeds across all sites gives a pooled interval of 0.736 to 1.517 ha less. The edge forecast ranked new burns better on 454 of 710 scorable cases. Of those 454 cases, 227 burned less area, 86 tied and 141 burned more. A higher ranking score alone does not establish better containment.

## Checks and limitations

The original edge advantage disappeared in all 360 thermal-loss controls. In the second experiment the terrain estimate could still use weather after heat loss. All three methods tied in every one of the 180 complete outages. A tie shows that the fallback worked, without establishing that the fallback is accurate.

A single outcome can be worse even than the unopposed run. With a 180° turn and partial failure the terrain method reached 455 versus 454 ha in Ooty (3201, 2×), and 163 versus 158 ha in Mukurthi (3202, 1×). Both remain in the report. We did not isolate the cause of those two differences.

The planned analysis resamples 60 site and seed groups per experiment. Sensor and ember randomness also repeats across sites for each numerical seed. As a sensitivity check we resampled the 12 whole seed groups, keeping all sites and settings together. The 95% intervals in hectares were 0.469 to 1.428 for edge versus previous, 2.033 to 4.156 for terrain versus previous, and 0.717 to 2.972 for terrain versus edge. These intervals describe this simulation design. They cannot capture model error in a real fire. Subgroup comparisons are descriptive.

## Reproduce or audit

Install [the Python dependencies](../requirements-run.txt) from the repository root. With the original participant archive, run the following commands. They fit only the CAL01 component and write synthetic results under `outputs/trials`. The checks compare every row and the summaries.

```sh
python scripts/run_trials.py PATH_TO_ZIP --workers 4 --check
python scripts/run_trials.py PATH_TO_ZIP --terrain --workers 4 --check
```

Without the archive, `python -m pytest tests/test_trial_report.py -q` checks the design, negative controls and published tables directly from the public rows. The data contain synthetic outcomes and scores. The participant files, learned weights and blind predictions stay private.

## Experiment 1 · Blackout edge

[1,080 scenario rows](../data/results/paired.jsonl) · [Summary](../data/results/trials.json) · Seeds 3100–3111

### Area burned at eight hours

Areas are means in hectares. The difference is previous minus updated. A win means the update burned fewer hectares. The 95% percentile intervals use 10,000 bootstrap draws (seed 167). Each draw keeps all runs for a site and seed together.

| Comparison | Pairs | Unopposed | Previous | Updated | Difference | 95% interval | Wins / ties / losses |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Partial outage, all rates** | 360 | 639.59 | 634.40 | 633.44 | 0.964 | 0.225 to 1.758 | 165 / 88 / 107 |
| Partial outage, 1× | 120 | 131.07 | 128.49 | 127.43 | 1.058 | -0.042 to 2.400 | 44 / 49 / 27 |
| Partial outage, 2× | 120 | 489.18 | 482.43 | 481.77 | 0.658 | -0.850 to 2.325 | 56 / 21 / 43 |
| Partial outage, 4× | 120 | 1298.54 | 1292.28 | 1291.10 | 1.175 | -0.508 to 3.042 | 65 / 18 / 37 |
| 0°, ordinary coverage | 180 | 402.44 | 399.30 | 397.85 | 1.450 | 0.606 to 2.256 | 97 / 55 / 28 |
| 90°, ordinary coverage | 180 | 640.37 | 636.86 | 635.81 | 1.044 | 0.372 to 1.722 | 89 / 43 / 48 |
| 90°, partial outage | 180 | 640.37 | 636.19 | 635.29 | 0.900 | -0.183 to 2.117 | 91 / 46 / 43 |
| 180°, partial outage | 180 | 638.82 | 632.61 | 631.58 | 1.028 | -0.411 to 2.528 | 74 / 42 / 64 |
| 90°, no heat reports | 180 | 640.37 | 635.80 | 635.80 | 0.000 | 0.000 to 0.000 | 0 / 180 / 0 |
| 90°, no heat or weather reports | 180 | 640.37 | 637.92 | 637.92 | 0.000 | 0.000 to 0.000 | 0 / 180 / 0 |
| All conditions, all rates | 1,080 | 600.46 | 596.45 | 595.71 | 0.737 | 0.451 to 1.039 | 351 / 546 / 183 |
| All conditions, 1× | 360 | 137.04 | 134.47 | 133.61 | 0.861 | 0.364 to 1.486 | 93 / 219 / 48 |
| All conditions, 2× | 360 | 483.80 | 478.64 | 477.97 | 0.667 | 0.097 to 1.317 | 120 / 171 / 69 |
| All conditions, 4× | 360 | 1180.53 | 1176.23 | 1175.55 | 0.683 | 0.019 to 1.372 | 138 / 156 / 66 |
| Partial outage, Masinagudi | 72 | 726.54 | 721.12 | 720.28 | 0.847 | -0.736 to 2.667 | 40 / 13 / 19 |
| Partial outage, Ooty | 72 | 708.69 | 703.92 | 702.54 | 1.375 | 0.486 to 2.306 | 36 / 15 / 21 |
| Partial outage, Coonoor | 72 | 706.43 | 700.61 | 700.72 | -0.111 | -1.486 to 1.069 | 35 / 13 / 24 |
| Partial outage, Mukurthi | 72 | 698.03 | 692.15 | 691.35 | 0.806 | -0.681 to 2.653 | 34 / 14 / 24 |
| Partial outage, synthetic hills | 72 | 358.28 | 354.19 | 352.29 | 1.903 | -0.236 to 4.556 | 20 / 33 / 19 |

### Full stops, effort and forecast ranking

Paired values show previous / updated. Stops are counts. Minutes, attempts and completed lines are means per trial. Unresolved fires contribute 480 minutes. Average precision (AP) is the mean across trials with new unopposed spread in the 30 minutes after the first decision.

| Comparison | Full stops | Unresolved | Minutes | Attempts | Lines | Trials with spread | AP |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Partial outage, all rates** | 0 / 0 | 360 / 360 | 480.0 / 480.0 | 25.63 / 25.02 | 21.54 / 20.89 | 356 | 0.088 / 0.102 |
| Partial outage, 1× | 0 / 0 | 120 / 120 | 480.0 / 480.0 | 25.64 / 24.99 | 25.62 / 24.91 | 117 | 0.015 / 0.024 |
| Partial outage, 2× | 0 / 0 | 120 / 120 | 480.0 / 480.0 | 25.62 / 24.98 | 22.94 / 22.12 | 119 | 0.109 / 0.135 |
| Partial outage, 4× | 0 / 0 | 120 / 120 | 480.0 / 480.0 | 25.62 / 25.10 | 16.06 / 15.64 | 120 | 0.138 / 0.146 |
| 0°, ordinary coverage | 0 / 0 | 180 / 180 | 480.0 / 480.0 | 25.89 / 25.09 | 23.13 / 22.59 | 175 | 0.053 / 0.072 |
| 90°, ordinary coverage | 0 / 0 | 180 / 180 | 480.0 / 480.0 | 25.64 / 25.10 | 20.62 / 20.35 | 178 | 0.096 / 0.115 |
| 90°, partial outage | 0 / 0 | 180 / 180 | 480.0 / 480.0 | 25.94 / 25.39 | 21.06 / 20.74 | 178 | 0.087 / 0.104 |
| 180°, partial outage | 0 / 0 | 180 / 180 | 480.0 / 480.0 | 25.32 / 24.66 | 22.02 / 21.04 | 178 | 0.089 / 0.101 |
| 90°, no heat reports | 0 / 0 | 180 / 180 | 480.0 / 480.0 | 26.21 / 26.21 | 21.49 / 21.49 | 178 | 0.076 / 0.076 |
| 90°, no heat or weather reports | 0 / 0 | 180 / 180 | 480.0 / 480.0 | 26.25 / 26.25 | 21.79 / 21.79 | 178 | 0.058 / 0.058 |
| All conditions, all rates | 0 / 0 | 1080 / 1080 | 480.0 / 480.0 | 25.88 / 25.45 | 21.69 / 21.33 | 1065 | 0.077 / 0.088 |
| All conditions, 1× | 0 / 0 | 360 / 360 | 480.0 / 480.0 | 25.91 / 25.43 | 25.80 / 25.29 | 348 | 0.017 / 0.022 |
| All conditions, 2× | 0 / 0 | 360 / 360 | 480.0 / 480.0 | 25.88 / 25.43 | 22.79 / 22.30 | 357 | 0.106 / 0.127 |
| All conditions, 4× | 0 / 0 | 360 / 360 | 480.0 / 480.0 | 25.83 / 25.49 | 16.47 / 16.41 | 360 | 0.106 / 0.113 |

## Experiment 2 · Terrain + edge

[720 scenario rows](../data/results/terrain.jsonl) · [Summary](../data/results/terrain_trials.json) · Seeds 3200–3211

### Terrain + edge compared with the previous forecast

Areas are mean hectares burned at eight hours. Each difference subtracts Terrain + edge from the comparison forecast. A win means Terrain + edge burned fewer hectares. The 95% percentile intervals use 10,000 bootstrap draws (seed 167). Each draw keeps all runs for a site and seed together.

| Comparison | Pairs | Unopposed | Previous | Terrain + edge | Difference | 95% interval | Wins / ties / losses |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Partial outage, all rates** | 360 | 662.62 | 657.83 | 654.76 | 3.067 | 2.069 to 4.045 | 216 / 40 / 104 |
| Partial outage, 1× | 120 | 132.56 | 129.91 | 122.47 | 7.433 | 5.591 to 9.350 | 91 / 13 / 16 |
| Partial outage, 2× | 120 | 516.57 | 510.09 | 509.40 | 0.692 | -1.217 to 2.367 | 62 / 15 / 43 |
| Partial outage, 4× | 120 | 1338.75 | 1333.49 | 1332.42 | 1.075 | -0.692 to 2.633 | 63 / 12 / 45 |
| 90°, partial outage | 180 | 678.38 | 674.12 | 670.53 | 3.583 | 2.389 to 4.878 | 116 / 22 / 42 |
| 180°, partial outage | 180 | 646.87 | 641.54 | 638.99 | 2.550 | 0.956 to 4.133 | 100 / 18 / 62 |
| 90°, no heat reports | 180 | 678.38 | 673.88 | 672.00 | 1.883 | 0.561 to 3.250 | 93 / 23 / 64 |
| 90°, no heat or weather reports | 180 | 678.38 | 675.93 | 675.93 | 0.000 | 0.000 to 0.000 | 0 / 180 / 0 |

### Terrain + edge compared with the edge blend

| Comparison | Pairs | Unopposed | Edge | Terrain + edge | Difference | 95% interval | Wins / ties / losses |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Partial outage, all rates** | 360 | 662.62 | 656.57 | 654.76 | 1.806 | 0.892 to 2.706 | 201 / 38 / 121 |
| Partial outage, 1× | 120 | 132.56 | 128.15 | 122.47 | 5.675 | 3.842 to 7.517 | 87 / 14 / 19 |
| Partial outage, 2× | 120 | 516.57 | 508.68 | 509.40 | -0.725 | -2.775 to 1.217 | 58 / 11 / 51 |
| Partial outage, 4× | 120 | 1338.75 | 1332.88 | 1332.42 | 0.467 | -0.950 to 1.800 | 56 / 13 / 51 |
| 90°, partial outage | 180 | 678.38 | 672.31 | 670.53 | 1.772 | 0.467 to 3.139 | 107 / 17 / 56 |
| 180°, partial outage | 180 | 646.87 | 640.83 | 638.99 | 1.839 | 0.400 to 3.267 | 94 / 21 / 65 |
| 90°, no heat reports | 180 | 678.38 | 673.88 | 672.00 | 1.883 | 0.561 to 3.250 | 93 / 23 / 64 |
| 90°, no heat or weather reports | 180 | 678.38 | 675.93 | 675.93 | 0.000 | 0.000 to 0.000 | 0 / 180 / 0 |

### Full stops, effort and forecast ranking

Values show previous / edge / Terrain + edge. Stops are counts. Minutes, attempts and completed lines are means per trial. Unresolved fires contribute 480 minutes. Average precision (AP) is the mean across trials with new unopposed spread in the 30 minutes after the first decision.

| Comparison | Full stops | Unresolved | Minutes | Attempts | Lines | Trials with spread | AP |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Partial outage, all rates** | 0 / 0 / 0 | 360 / 360 / 360 | 480.0 / 480.0 / 480.0 | 26.44 / 25.91 / 24.96 | 22.20 / 21.58 / 16.64 | 354 | 0.086 / 0.100 / 0.393 |
| Partial outage, 1× | 0 / 0 / 0 | 120 / 120 / 120 | 480.0 / 480.0 / 480.0 | 26.50 / 25.97 / 24.50 | 26.37 / 25.80 / 21.38 | 115 | 0.023 / 0.031 / 0.416 |
| Partial outage, 2× | 0 / 0 / 0 | 120 / 120 / 120 | 480.0 / 480.0 / 480.0 | 26.38 / 25.77 / 24.21 | 23.34 / 22.35 / 15.85 | 119 | 0.110 / 0.131 / 0.401 |
| Partial outage, 4× | 0 / 0 / 0 | 120 / 120 / 120 | 480.0 / 480.0 / 480.0 | 26.46 / 25.98 / 26.18 | 16.89 / 16.60 / 12.71 | 120 | 0.122 / 0.135 / 0.362 |
| 90°, partial outage | 0 / 0 / 0 | 180 / 180 / 180 | 480.0 / 480.0 / 480.0 | 26.19 / 25.78 / 24.73 | 21.24 / 20.82 / 16.90 | 178 | 0.087 / 0.104 / 0.377 |
| 180°, partial outage | 0 / 0 / 0 | 180 / 180 / 180 | 480.0 / 480.0 / 480.0 | 26.69 / 26.03 / 25.19 | 23.16 / 22.35 / 16.39 | 176 | 0.085 / 0.096 / 0.408 |
| 90°, no heat reports | 0 / 0 / 0 | 180 / 180 / 180 | 480.0 / 480.0 / 480.0 | 26.21 / 26.21 / 26.23 | 21.32 / 21.32 / 18.54 | 178 | 0.080 / 0.080 / 0.330 |
| 90°, no heat or weather reports | 0 / 0 / 0 | 180 / 180 / 180 | 480.0 / 480.0 / 480.0 | 25.98 / 25.98 / 25.98 | 21.52 / 21.52 / 21.52 | 178 | 0.059 / 0.059 / 0.059 |
