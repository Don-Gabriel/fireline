# PS1 frozen simulation on Blackout reference inputs

**Scope.** The bonus archive supplies a reference landscape, fleet and weather. The main challenge labels are unavailable. This is a synthetic scenario comparison. It cannot establish blind accuracy or field effectiveness.

The [test protocol](TEST_PROTOCOL.md) fixes the models, planner and comparison cases. The freeze dated 2026-12-20 06:11:23 +0530 passed before this run. No model was fitted or tuned. Only three reference files were read. Historical transitions, calibration labels and blind packets play no part. Full reference weather is isolated from checkpoint inference.

## Input checks

| Reference member | SHA-256 |
|---|---|
| terrain.csv | `8429997840ac8ef97a2fe3c2a8e53d4553e62d5b45076f6bb939e1f9296e73ca` |
| weather.csv | `0754c27a5d2428b8646ae12b848071268e60338eb886f53a8ae46dabf18233ab` |
| resources.csv | `97c6b4686413ea65eed007c21b7bf5c688ba43d4c2e9709f4e134b7fab1e3d7b` |

- Terrain had 4,186 rows. Removing 90 exact repeats left 4,096 unique cells. Coordinates agreed with row-major IDs and 100 m spacing. 180 elevations in feet were multiplied by 0.3048. The frozen density threshold above 0.05 marks 4,096 cells burnable on the original control.
- Weather had 1,571 station hours including 35 exact repeats. After deduplication 794 entries used km/h. Speeds were converted to m/s, omitting 75 missing measurements from the hourly vector means. The loader interpolates speed to ten minutes and holds direction until the next hour. The calendar date is a placeholder.
- Six units retain the supplied start cells, speeds and capacities. A speed in m/min divided by ten gives cells per step. Cooldowns are rounded up to the next full ten-minute interval for 3 units. All use the frozen crew action and attack rules. No roads are supplied.
- There is one reference start at C2015. Each response gets the same wind, spotting settings, seed zero and 96 ten-minute steps. Units start after 60 minutes unless specified otherwise.

### Loader findings

- layer: density (density.npy) · 70 outside 0.0 to 1.0 · filled from neighbours.
- layer: moisture (moisture.npy) · 130 missing cell · filled from neighbours.

## Grid sensitivity

The original control places ascending cell IDs in successive simulator rows. Blackout assumes positive y points north. The simulator counts rows south, so the aligned grid maps each cell to `(63 − y_m / 100, x_m / 100)`. C2015 moves from row 31 to row 32 and stays at column 31. The mapping applies to terrain, ignition and all six crew starts. Slopes are recomputed. Meteorological wind bearings stay unchanged. This is a coordinate convention, with no external georeferencing available to settle the north axis.

Each step below changes one assumption. The final step uses [Blackout terrain preparation](../fireline/blackout.py) directly. The core simulator keeps its original passability rule, so nonburnable rock can still be walked across. The density and rock masks were calculated without using CAL01 truth.

| Mapping | Burnable cells | What changed from the previous row |
|---|---:|---|
| Original control | 4,096 | Original rows and density threshold |
| North | 4,096 | Reflect rows, including all start cells |
| Rock | 3,890 | Use the non-rock mask |
| Blackout grid | 3,890 | Use land-cover medians for invalid fuel and moisture, with a map median fallback |

Each response was run on all four mappings. Each entry below shows the final hectares without a response, followed by the final hectares with minimum cut.

| Condition | Original control | North | Rock | Blackout grid |
|---|---:|---:|---:|---:|
| As given | 9 / 1 | 9 / 1 | 9 / 1 | 9 / 1 |
| Wind turns 90 degrees at two hours | 13 / 1 | 10 / 1 | 8 / 1 | 8 / 1 |
| Last ground unit withdrawn at two hours | 9 / 1 | 9 / 1 | 9 / 1 | 9 / 1 |
| Dispatch delayed to two hours | 9 / 2 | 9 / 1 | 9 / 1 | 9 / 1 |

## Paired responses

Final area includes ground sealed inside a contained line that will still burn. A dash means containment was not reached or the response took no actions. Idle minutes and duplicate orders count from dispatch through containment or the end of the run. All mappings include actions and distance accumulated before a unit was withdrawn. Earlier reports dropped that work. No asset layer was supplied, so every value-loss total is zero.

### Original control

#### As given

| Response | Final ha | Contained | Time, min | Actions | Travel, km | Saved ha/action | Idle unit-min | Duplicate orders |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nobody acts | 9 | no | — | 0 | 0.00 | — | 5400 | 0 |
| Nearest flame | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Head attack | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Protect values | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Greedy line | 1 | yes | 150 | 28 | 29.12 | 0.29 | 0 | 0 |
| Minimum cut (ours) | 1 | yes | 100 | 1 | 3.00 | 8.00 | 200 | 0 |

The lowest baseline area was 1 ha (Nearest flame, Head attack, Protect values, Greedy line). Minimum cut tied that area.

#### Wind turns 90 degrees at two hours

| Response | Final ha | Contained | Time, min | Actions | Travel, km | Saved ha/action | Idle unit-min | Duplicate orders |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nobody acts | 13 | no | — | 0 | 0.00 | — | 5400 | 0 |
| Nearest flame | 1 | yes | 100 | 1 | 18.75 | 12.00 | 0 | 20 |
| Head attack | 1 | yes | 100 | 1 | 18.75 | 12.00 | 0 | 20 |
| Protect values | 1 | yes | 100 | 1 | 18.75 | 12.00 | 0 | 20 |
| Greedy line | 1 | yes | 160 | 31 | 32.68 | 0.39 | 0 | 0 |
| Minimum cut (ours) | 1 | yes | 100 | 1 | 3.00 | 12.00 | 200 | 0 |

The lowest baseline area was 1 ha (Nearest flame, Head attack, Protect values, Greedy line). Minimum cut tied that area.

#### Last ground unit withdrawn at two hours

| Response | Final ha | Contained | Time, min | Actions | Travel, km | Saved ha/action | Idle unit-min | Duplicate orders |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nobody acts | 9 | no | — | 0 | 0.00 | — | 4560 | 0 |
| Nearest flame | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Head attack | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Protect values | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Greedy line | 1 | yes | 150 | 25 | 28.05 | 0.32 | 0 | 0 |
| Minimum cut (ours) | 1 | yes | 100 | 1 | 3.00 | 8.00 | 200 | 0 |

The lowest baseline area was 1 ha (Nearest flame, Head attack, Protect values, Greedy line). Minimum cut tied that area.

#### Dispatch delayed to two hours

| Response | Final ha | Contained | Time, min | Actions | Travel, km | Saved ha/action | Idle unit-min | Duplicate orders |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nobody acts | 9 | no | — | 0 | 0.00 | — | 5040 | 0 |
| Nearest flame | 2 | yes | 170 | 2 | 22.01 | 3.50 | 0 | 21 |
| Head attack | 2 | yes | 170 | 2 | 21.99 | 3.50 | 0 | 25 |
| Protect values | 2 | yes | 170 | 2 | 22.01 | 3.50 | 0 | 21 |
| Greedy line | 2 | yes | 210 | 27 | 30.42 | 0.26 | 0 | 0 |
| Minimum cut (ours) | 2 | yes | 170 | 2 | 3.00 | 3.50 | 250 | 0 |

The lowest baseline area was 2 ha (Nearest flame, Head attack, Protect values, Greedy line). Minimum cut tied that area.

### Blackout grid

#### As given

| Response | Final ha | Contained | Time, min | Actions | Travel, km | Saved ha/action | Idle unit-min | Duplicate orders |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nobody acts | 9 | no | — | 0 | 0.00 | — | 5400 | 0 |
| Nearest flame | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Head attack | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Protect values | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Greedy line | 1 | yes | 160 | 33 | 31.88 | 0.24 | 0 | 0 |
| Minimum cut (ours) | 1 | yes | 100 | 1 | 3.00 | 8.00 | 200 | 0 |

The lowest baseline area was 1 ha (Nearest flame, Head attack, Protect values, Greedy line). Minimum cut tied that area.

#### Wind turns 90 degrees at two hours

| Response | Final ha | Contained | Time, min | Actions | Travel, km | Saved ha/action | Idle unit-min | Duplicate orders |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nobody acts | 8 | no | — | 0 | 0.00 | — | 5400 | 0 |
| Nearest flame | 1 | yes | 100 | 1 | 18.75 | 7.00 | 0 | 20 |
| Head attack | 1 | yes | 100 | 1 | 18.75 | 7.00 | 0 | 20 |
| Protect values | 1 | yes | 100 | 1 | 18.75 | 7.00 | 0 | 20 |
| Greedy line | 1 | yes | 170 | 37 | 33.43 | 0.19 | 0 | 0 |
| Minimum cut (ours) | 1 | yes | 100 | 1 | 3.00 | 7.00 | 200 | 0 |

The lowest baseline area was 1 ha (Nearest flame, Head attack, Protect values, Greedy line). Minimum cut tied that area.

#### Last ground unit withdrawn at two hours

| Response | Final ha | Contained | Time, min | Actions | Travel, km | Saved ha/action | Idle unit-min | Duplicate orders |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nobody acts | 9 | no | — | 0 | 0.00 | — | 4560 | 0 |
| Nearest flame | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Head attack | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Protect values | 1 | yes | 100 | 1 | 18.75 | 8.00 | 0 | 20 |
| Greedy line | 1 | yes | 160 | 29 | 29.60 | 0.28 | 0 | 0 |
| Minimum cut (ours) | 1 | yes | 100 | 1 | 3.00 | 8.00 | 200 | 0 |

The lowest baseline area was 1 ha (Nearest flame, Head attack, Protect values, Greedy line). Minimum cut tied that area.

#### Dispatch delayed to two hours

| Response | Final ha | Contained | Time, min | Actions | Travel, km | Saved ha/action | Idle unit-min | Duplicate orders |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nobody acts | 9 | no | — | 0 | 0.00 | — | 5040 | 0 |
| Nearest flame | 1 | yes | 160 | 1 | 18.75 | 8.00 | 0 | 20 |
| Head attack | 1 | yes | 160 | 1 | 18.75 | 8.00 | 0 | 20 |
| Protect values | 1 | yes | 160 | 1 | 18.75 | 8.00 | 0 | 20 |
| Greedy line | 1 | yes | 220 | 32 | 31.40 | 0.25 | 0 | 0 |
| Minimum cut (ours) | 1 | yes | 160 | 1 | 3.00 | 8.00 | 200 | 0 |

The lowest baseline area was 1 ha (Nearest flame, Head attack, Protect values, Greedy line). Minimum cut tied that area.

## Interpretation and reproduction

The wind turn and withdrawal occur at minute 120. If a response contains the fire before then, its containment time cannot demonstrate adaptation to the change. The [paired wind and outage trials](TRIALS.md) measure a separate dispatch experiment.

One start provides no independent sample for uncertainty intervals. The four cases are stress tests on that same start. Risk AUC, average precision, top-area shares, observed burn overlap and arrival-time error require matching main challenge labels. None are available for this reference run. For checkpoint decisions see [Blackout dispatch](BLACKOUT_DISPATCH.md).

Run these commands with the original local archive. The second run checks exact results and this report. Converted inputs, hashes, full metrics, code revision and wall-clock timings stay under ignored `outputs/blackout-reference/`. Timings vary and are excluded from comparison.

```sh
python scripts/blackout_reference.py --zip PATH
python scripts/blackout_reference.py --zip PATH --check
```
