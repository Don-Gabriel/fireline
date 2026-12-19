# Rehearsal of the test run on `organisers_mock`

**This is not the organisers' data.** It is a stand-in we made ourselves, with faults planted in it, to
prove that the path from raw files to a finished report works before the real data arrives.

Written by `scripts/evaluate_on_organisers.py`. Nothing here is typed by hand, and nothing was fitted to this
dataset. The rules are in [TEST_PROTOCOL.md](TEST_PROTOCOL.md).

## Was anything changed since the freeze

Models and settings frozen at 2026-12-20 02:03:01 +0530. Code at commit `b74adf8`.

**Matches the freeze.** Every model file and every frozen value is as it was recorded.

## The files

| File | Kind | Shape or columns | Read as | SHA-256 (first 12) |
|---|---|---|---|---|
| `history/historical_fires.csv` | table | 124 rows: date, row, col, area_ha, cause | fires | `535fa0c810ff` |
| `README_dataset.txt` | other | plain text, not a table | not used | `af28a2057262` |
| `resources/units.xlsx` | table | 7 rows: unit_id, type, speed_kmh, capacity, cooldown_min, row, col | units | `c1bdc8e052e7` |
| `scenarios/ignition_scenarios.json` | table | 9 rows: scenario, row, col, minute | ignitions | `bea07dc4cfc8` |
| `terrain/assets_value.npy` | grid | [64, 64] | value | `503438935c8d` |
| `terrain/elevation_dem.tif` | grid | [64, 64] | elevation | `bd807acdcc04` |
| `terrain/fuel_moisture.json` | grids | {'grid': [64, 64]} | moisture | `df7b03849acd` |
| `terrain/vegetation_density_pct.csv` | grid | [64, 64] | density | `37ee8cd8f96f` |
| `weather/weather_hourly.csv` | table | 32 rows: timestamp, wind, unit, wind_dir_deg, temp_c, rh_pct | weather | `a03485e4c057` |

## What was wrong in the data, and what was done

159 problems found across 9 checks. Every one is listed.

### layer: elevation (terrain/elevation_dem.tif)

Rows in: 4,096. Rows out: 4,096. Problems found: 36.

| Check | Column | Failed | Action |
|---|---|---|---|
| missing cell | layer: elevation (terrain/elevation_dem.tif) | 30 | filled from neighbours |
| outside -500.0 to 9000.0 | layer: elevation (terrain/elevation_dem.tif) | 6 | filled from neighbours |

### layer: density (terrain/vegetation_density_pct.csv)

Rows in: 4,096. Rows out: 4,096. Problems found: 50.

| Check | Column | Failed | Action |
|---|---|---|---|
| missing cell | layer: density (terrain/vegetation_density_pct.csv) | 40 | filled from neighbours |
| outside 0.0 to 1.0 | layer: density (terrain/vegetation_density_pct.csv) | 10 | filled from neighbours |

### layer: moisture (terrain/fuel_moisture.json)

Rows in: 4,096. Rows out: 4,096. Problems found: 40.

| Check | Column | Failed | Action |
|---|---|---|---|
| missing cell | layer: moisture (terrain/fuel_moisture.json) | 40 | filled from neighbours |

### layer: value (terrain/assets_value.npy)

Rows in: 4,096. Rows out: 4,096. Problems found: 0.

All checks passed.

### weather (weather/weather_hourly.csv): before cleaning

Rows in: 32. Rows out: 32. Problems found: 7.

| Check | Column | Failed | Action |
|---|---|---|---|
| mixed units in one column | wind | 5 | converted to m/s row by row (km/h: 27, m/s: 5) |
| direction outside 0 to 360 | wind_dir_deg | 2 | wrapped into 0 to 360 |

### weather (weather/weather_hourly.csv)

Rows in: 32. Rows out: 29. Problems found: 7.

| Check | Column | Failed | Action |
|---|---|---|---|
| duplicate row | time | 3 | kept the first |
| outside 0.0 to 60.0 | wind_speed | 1 | set to missing |
| gap longer than 0 days 01:00:00 | time | 1 | left as a gap (reported) |
| missing value | wind_speed | 2 | interpolated up to 6 steps (0 left missing) |

### units (resources/units.xlsx)

Rows in: 7. Rows out: 5. Problems found: 4.

| Check | Column | Failed | Action |
|---|---|---|---|
| duplicate row | id | 1 | kept the first |
| outside 0 to 63 | row | 1 | set to missing |
| missing value | capacity | 1 | filled with the median of the same kind of unit in this file |
| no usable position | row, col | 1 | unit dropped |

### ignitions (scenarios/ignition_scenarios.json)

Rows in: 9. Rows out: 7. Problems found: 3.

| Check | Column | Failed | Action |
|---|---|---|---|
| duplicate row | scenario+row+col+minute | 1 | kept the first |
| outside 0 to 63 | row | 1 | set to missing |
| outside the grid | row, col | 1 | ignition dropped |

### historical fires (history/historical_fires.csv)

Rows in: 124. Rows out: 120. Problems found: 12.

| Check | Column | Failed | Action |
|---|---|---|---|
| duplicate row | date+row+col+area_ha+cause | 4 | kept the first |
| row with a missing value | any | 8 | kept; the value stays missing |

What the dataset does not say, and what we assumed:

- A cell is taken as burnable when its vegetation density is above 0.05. The dataset does not say.
- Weather rows are 0 days 01:00:00 apart; wind speed is interpolated to 10-minute steps, direction holds until the next reading.
- Actions per step, whether a unit can move while it rests, and the fire intensity it can attack are not in the dataset; they are taken from our own crew and helicopter.
- How long a fire burns before units are sent is not in the dataset. We take 60 minutes, and show 120 minutes as a separate set.
- Embers that start new fires ahead of the front are switched on, with our own frozen settings.

### Rehearsal only: how well the planted faults were repaired

Planted: elevation (missing 30, impossible 6); density (missing 40, impossible 10); moisture (missing 40); weather (rows in m per s 6, rows day first 6, spike 1, direction outside 0 360 2, missing value 1, missing hour 1, repeated rows 3, shuffled True); units (repeated rows 1, missing capacity 1, position off the map 1, real units 5); ignitions (repeated rows 1, outside the grid 1, scenarios 6, second fire in S3); history (repeated rows 4, missing area 8).

| Layer | Cells that differ from the truth | Root mean square error | Largest error |
|---|---|---|---|
| elevation | 36 | 0.7566 | 25.19 |
| density | 50 | 0.001659 | 0.03026 |
| moisture | 38 | 0.0001289 | 0.002893 |

Wind speed after cleaning, against the truth, at the hours given: error 0.293 m/s (root mean square).

## Units

| Kind | Cells per 10-minute step | Actions before a rest | Rest, steps | Flies | Starts at |
|---|---|---|---|---|---|
| ground crew | 3.00 | 12 | 2 | no | (51, 15) |
| ground crew | 3.00 | 12 | 2 | no | (51, 15) |
| ground crew | 3.00 | 12 | 2 | no | (51, 15) |
| ground crew | 3.00 | 12 | 2 | no | (51, 15) |
| helicopter | 15.00 | 2 | 4 | yes | (51, 15) |

## Baseline against optimised, under identical starting conditions

Each scenario is run six times: nobody acts; four baselines (every unit to the nearest flame; every unit to the
head of the fire; ring the most valuable place; build line ahead of the fire one cell at a time); and our
minimum-cut planner. The baselines are defined in `fireline/policies.py` and were fixed before the data arrived.
Same fire, same weather, same units, same random numbers. 96 steps of 10 minutes.

### As given (6 scenarios)

| Response | Burned, ha | Contained | Minutes to containment | Actions | Travel, km | Value lost | Hectares saved per action |
|---|---|---|---|---|---|---|---|
| Nobody acts | 396.7 | 0 % | n/a | 0.0 | 0.0 | 396.7 |  |
| Nearest flame | 2.8 | 100 % | 148 | 2.8 | 9.5 | 2.8 | 139.00 |
| Head attack | 2.8 | 100 % | 148 | 2.8 | 9.5 | 2.8 | 139.00 |
| Protect values | 2.8 | 100 % | 148 | 2.8 | 9.5 | 2.8 | 139.00 |
| Greedy line | 3.3 | 100 % | 285 | 30.7 | 29.0 | 3.3 | 12.83 |
| Minimum cut (ours) | 2.8 | 100 % | 148 | 2.8 | 4.0 | 2.8 | 139.00 |

Minimum cut against each baseline, per scenario (a positive saving means minimum cut burned less):

| Against | Area saved, ha | 95 % interval | Better / worse / scenarios | Fewer actions | Less travel, km |
|---|---|---|---|---|---|
| Nearest flame | +0.0 | +0.0 to +0.0 | 0 / 0 / 6 | +0.0 | +5.5 |
| Head attack | +0.0 | +0.0 to +0.0 | 0 / 0 / 6 | +0.0 | +5.5 |
| Protect values | +0.0 | +0.0 to +0.0 | 0 / 0 / 6 | +0.0 | +5.5 |
| Greedy line | +0.5 | +0.2 to +0.8 | 3 / 0 / 6 | +27.8 | +25.0 |

The baseline that burned least here: nearest flame.

### Wind turns 90 degrees after two hours (6 scenarios)

| Response | Burned, ha | Contained | Minutes to containment | Actions | Travel, km | Value lost | Hectares saved per action |
|---|---|---|---|---|---|---|---|
| Nobody acts | 327.2 | 0 % | n/a | 0.0 | 0.0 | 327.2 |  |
| Nearest flame | 2.8 | 100 % | 148 | 2.8 | 6.9 | 2.8 | 114.47 |
| Head attack | 2.8 | 100 % | 148 | 2.8 | 6.9 | 2.8 | 114.47 |
| Protect values | 2.8 | 100 % | 148 | 2.8 | 6.9 | 2.8 | 114.47 |
| Greedy line | 4.3 | 100 % | 308 | 33.3 | 31.3 | 4.3 | 9.69 |
| Minimum cut (ours) | 2.8 | 100 % | 148 | 2.8 | 4.0 | 2.8 | 114.47 |

Minimum cut against each baseline, per scenario (a positive saving means minimum cut burned less):

| Against | Area saved, ha | 95 % interval | Better / worse / scenarios | Fewer actions | Less travel, km |
|---|---|---|---|---|---|
| Nearest flame | +0.0 | +0.0 to +0.0 | 0 / 0 / 6 | +0.0 | +2.8 |
| Head attack | +0.0 | +0.0 to +0.0 | 0 / 0 / 6 | +0.0 | +2.8 |
| Protect values | +0.0 | +0.0 to +0.0 | 0 / 0 / 6 | +0.0 | +2.8 |
| Greedy line | +1.5 | +1.0 to +2.2 | 6 / 0 / 6 | +30.5 | +27.3 |

The baseline that burned least here: nearest flame.

### A ground unit is withdrawn after two hours (6 scenarios)

| Response | Burned, ha | Contained | Minutes to containment | Actions | Travel, km | Value lost | Hectares saved per action |
|---|---|---|---|---|---|---|---|
| Nobody acts | 396.7 | 0 % | n/a | 0.0 | 0.0 | 396.7 |  |
| Nearest flame | 2.8 | 100 % | 148 | 2.8 | 8.2 | 2.8 | 139.00 |
| Head attack | 2.8 | 100 % | 148 | 2.8 | 8.2 | 2.8 | 139.00 |
| Protect values | 2.8 | 100 % | 148 | 2.8 | 8.2 | 2.8 | 139.00 |
| Greedy line | 3.3 | 100 % | 260 | 22.5 | 20.7 | 3.3 | 17.48 |
| Minimum cut (ours) | 2.8 | 100 % | 148 | 2.8 | 4.0 | 2.8 | 139.00 |

Minimum cut against each baseline, per scenario (a positive saving means minimum cut burned less):

| Against | Area saved, ha | 95 % interval | Better / worse / scenarios | Fewer actions | Less travel, km |
|---|---|---|---|---|---|
| Nearest flame | +0.0 | +0.0 to +0.0 | 0 / 0 / 6 | +0.0 | +4.1 |
| Head attack | +0.0 | +0.0 to +0.0 | 0 / 0 / 6 | +0.0 | +4.1 |
| Protect values | +0.0 | +0.0 to +0.0 | 0 / 0 / 6 | +0.0 | +4.1 |
| Greedy line | +0.5 | +0.2 to +0.8 | 3 / 0 / 6 | +19.7 | +16.7 |

The baseline that burned least here: nearest flame.

### The fire is reported an hour late (6 scenarios)

| Response | Burned, ha | Contained | Minutes to containment | Actions | Travel, km | Value lost | Hectares saved per action |
|---|---|---|---|---|---|---|---|
| Nobody acts | 396.7 | 0 % | n/a | 0.0 | 0.0 | 396.7 |  |
| Nearest flame | 6.2 | 100 % | 253 | 6.2 | 19.5 | 6.2 | 63.32 |
| Head attack | 6.2 | 100 % | 252 | 6.2 | 19.2 | 6.2 | 63.32 |
| Protect values | 6.2 | 100 % | 253 | 6.2 | 19.5 | 6.2 | 63.32 |
| Greedy line | 6.7 | 100 % | 323 | 30.8 | 25.8 | 6.7 | 12.65 |
| Minimum cut (ours) | 6.5 | 100 % | 258 | 6.8 | 10.3 | 6.5 | 57.10 |

Minimum cut against each baseline, per scenario (a positive saving means minimum cut burned less):

| Against | Area saved, ha | 95 % interval | Better / worse / scenarios | Fewer actions | Less travel, km |
|---|---|---|---|---|---|
| Nearest flame | -0.3 | -1.5 to +0.7 | 2 / 2 / 6 | -0.7 | +9.2 |
| Head attack | -0.3 | -1.5 to +0.7 | 2 / 2 / 6 | -0.7 | +8.9 |
| Protect values | -0.3 | -1.5 to +0.7 | 2 / 2 / 6 | -0.7 | +9.2 |
| Greedy line | +0.2 | -1.2 to +1.2 | 3 / 1 / 6 | +24.0 | +15.5 |

The baseline that burned least here: nearest flame.

### Every run

| Set | Scenario | Response | Burned, ha | Contained | Minutes | Actions | Travel, km |
|---|---|---|---|---|---|---|---|
| as given | S1 | no intervention | 423.0 | no | n/a | 0 | 0.0 |
| as given | S1 | nearest flame | 2.0 | yes | 80 | 2 | 2.2 |
| as given | S1 | head attack | 2.0 | yes | 80 | 2 | 2.2 |
| as given | S1 | protect values | 2.0 | yes | 80 | 2 | 2.2 |
| as given | S1 | greedy line | 3.0 | yes | 170 | 22 | 13.4 |
| as given | S1 | min-cut containment | 2.0 | yes | 80 | 2 | 2.2 |
| as given | S2 | no intervention | 380.0 | no | n/a | 0 | 0.0 |
| as given | S2 | nearest flame | 3.0 | yes | 150 | 3 | 12.2 |
| as given | S2 | head attack | 3.0 | yes | 150 | 3 | 12.2 |
| as given | S2 | protect values | 3.0 | yes | 150 | 3 | 12.2 |
| as given | S2 | greedy line | 4.0 | yes | 230 | 27 | 22.6 |
| as given | S2 | min-cut containment | 3.0 | yes | 140 | 3 | 3.8 |
| as given | S3 | no intervention | 550.0 | no | n/a | 0 | 0.0 |
| as given | S3 | nearest flame | 4.0 | yes | 260 | 4 | 14.1 |
| as given | S3 | head attack | 4.0 | yes | 260 | 4 | 14.1 |
| as given | S3 | protect values | 4.0 | yes | 260 | 4 | 14.1 |
| as given | S3 | greedy line | 4.0 | yes | 610 | 64 | 70.8 |
| as given | S3 | min-cut containment | 4.0 | yes | 280 | 4 | 6.5 |
| as given | S4 | no intervention | 228.0 | no | n/a | 0 | 0.0 |
| as given | S4 | nearest flame | 2.0 | yes | 90 | 2 | 4.7 |
| as given | S4 | head attack | 2.0 | yes | 90 | 2 | 4.7 |
| as given | S4 | protect values | 2.0 | yes | 90 | 2 | 4.7 |
| as given | S4 | greedy line | 3.0 | yes | 190 | 28 | 14.9 |
| as given | S4 | min-cut containment | 2.0 | yes | 90 | 2 | 2.3 |
| as given | S5 | no intervention | 389.0 | no | n/a | 0 | 0.0 |
| as given | S5 | nearest flame | 3.0 | yes | 150 | 3 | 11.0 |
| as given | S5 | head attack | 3.0 | yes | 150 | 3 | 11.0 |
| as given | S5 | protect values | 3.0 | yes | 150 | 3 | 11.0 |
| as given | S5 | greedy line | 3.0 | yes | 240 | 21 | 23.9 |
| as given | S5 | min-cut containment | 3.0 | yes | 150 | 3 | 4.3 |
| as given | S6 | no intervention | 410.0 | no | n/a | 0 | 0.0 |
| as given | S6 | nearest flame | 3.0 | yes | 160 | 3 | 13.0 |
| as given | S6 | head attack | 3.0 | yes | 160 | 3 | 13.0 |
| as given | S6 | protect values | 3.0 | yes | 160 | 3 | 13.0 |
| as given | S6 | greedy line | 3.0 | yes | 270 | 22 | 28.5 |
| as given | S6 | min-cut containment | 3.0 | yes | 150 | 3 | 5.0 |
| wind turns 90 degrees after two hours | S1 | no intervention | 419.0 | no | n/a | 0 | 0.0 |
| wind turns 90 degrees after two hours | S1 | nearest flame | 2.0 | yes | 80 | 2 | 2.2 |
| wind turns 90 degrees after two hours | S1 | head attack | 2.0 | yes | 80 | 2 | 2.2 |
| wind turns 90 degrees after two hours | S1 | protect values | 2.0 | yes | 80 | 2 | 2.2 |
| wind turns 90 degrees after two hours | S1 | greedy line | 3.0 | yes | 190 | 26 | 14.4 |
| wind turns 90 degrees after two hours | S1 | min-cut containment | 2.0 | yes | 80 | 2 | 2.2 |
| wind turns 90 degrees after two hours | S2 | no intervention | 267.0 | no | n/a | 0 | 0.0 |
| wind turns 90 degrees after two hours | S2 | nearest flame | 3.0 | yes | 150 | 3 | 8.6 |
| wind turns 90 degrees after two hours | S2 | head attack | 3.0 | yes | 150 | 3 | 8.6 |
| wind turns 90 degrees after two hours | S2 | protect values | 3.0 | yes | 150 | 3 | 8.6 |
| wind turns 90 degrees after two hours | S2 | greedy line | 4.0 | yes | 260 | 32 | 25.2 |
| wind turns 90 degrees after two hours | S2 | min-cut containment | 3.0 | yes | 140 | 3 | 3.8 |
| wind turns 90 degrees after two hours | S3 | no intervention | 410.0 | no | n/a | 0 | 0.0 |
| wind turns 90 degrees after two hours | S3 | nearest flame | 4.0 | yes | 260 | 4 | 9.5 |
| wind turns 90 degrees after two hours | S3 | head attack | 4.0 | yes | 260 | 4 | 9.5 |
| wind turns 90 degrees after two hours | S3 | protect values | 4.0 | yes | 260 | 4 | 9.5 |
| wind turns 90 degrees after two hours | S3 | greedy line | 6.0 | yes | 610 | 58 | 72.0 |
| wind turns 90 degrees after two hours | S3 | min-cut containment | 4.0 | yes | 280 | 4 | 6.5 |
| wind turns 90 degrees after two hours | S4 | no intervention | 289.0 | no | n/a | 0 | 0.0 |
| wind turns 90 degrees after two hours | S4 | nearest flame | 2.0 | yes | 90 | 2 | 4.7 |
| wind turns 90 degrees after two hours | S4 | head attack | 2.0 | yes | 90 | 2 | 4.7 |
| wind turns 90 degrees after two hours | S4 | protect values | 2.0 | yes | 90 | 2 | 4.7 |
| wind turns 90 degrees after two hours | S4 | greedy line | 3.0 | yes | 190 | 23 | 15.1 |
| wind turns 90 degrees after two hours | S4 | min-cut containment | 2.0 | yes | 90 | 2 | 2.3 |
| wind turns 90 degrees after two hours | S5 | no intervention | 330.0 | no | n/a | 0 | 0.0 |
| wind turns 90 degrees after two hours | S5 | nearest flame | 3.0 | yes | 150 | 3 | 7.6 |
| wind turns 90 degrees after two hours | S5 | head attack | 3.0 | yes | 150 | 3 | 7.6 |
| wind turns 90 degrees after two hours | S5 | protect values | 3.0 | yes | 150 | 3 | 7.6 |
| wind turns 90 degrees after two hours | S5 | greedy line | 4.0 | yes | 280 | 30 | 28.2 |
| wind turns 90 degrees after two hours | S5 | min-cut containment | 3.0 | yes | 150 | 3 | 4.3 |
| wind turns 90 degrees after two hours | S6 | no intervention | 248.0 | no | n/a | 0 | 0.0 |
| wind turns 90 degrees after two hours | S6 | nearest flame | 3.0 | yes | 160 | 3 | 8.5 |
| wind turns 90 degrees after two hours | S6 | head attack | 3.0 | yes | 160 | 3 | 8.5 |
| wind turns 90 degrees after two hours | S6 | protect values | 3.0 | yes | 160 | 3 | 8.5 |
| wind turns 90 degrees after two hours | S6 | greedy line | 6.0 | yes | 320 | 31 | 33.1 |
| wind turns 90 degrees after two hours | S6 | min-cut containment | 3.0 | yes | 150 | 3 | 5.0 |
| a ground unit is withdrawn after two hours | S1 | no intervention | 423.0 | no | n/a | 0 | 0.0 |
| a ground unit is withdrawn after two hours | S1 | nearest flame | 2.0 | yes | 80 | 2 | 2.2 |
| a ground unit is withdrawn after two hours | S1 | head attack | 2.0 | yes | 80 | 2 | 2.2 |
| a ground unit is withdrawn after two hours | S1 | protect values | 2.0 | yes | 80 | 2 | 2.2 |
| a ground unit is withdrawn after two hours | S1 | greedy line | 3.0 | yes | 180 | 19 | 11.5 |
| a ground unit is withdrawn after two hours | S1 | min-cut containment | 2.0 | yes | 80 | 2 | 2.2 |
| a ground unit is withdrawn after two hours | S2 | no intervention | 380.0 | no | n/a | 0 | 0.0 |
| a ground unit is withdrawn after two hours | S2 | nearest flame | 3.0 | yes | 150 | 3 | 10.1 |
| a ground unit is withdrawn after two hours | S2 | head attack | 3.0 | yes | 150 | 3 | 10.1 |
| a ground unit is withdrawn after two hours | S2 | protect values | 3.0 | yes | 150 | 3 | 10.1 |
| a ground unit is withdrawn after two hours | S2 | greedy line | 4.0 | yes | 240 | 25 | 18.1 |
| a ground unit is withdrawn after two hours | S2 | min-cut containment | 3.0 | yes | 140 | 3 | 3.8 |
| a ground unit is withdrawn after two hours | S3 | no intervention | 550.0 | no | n/a | 0 | 0.0 |
| a ground unit is withdrawn after two hours | S3 | nearest flame | 4.0 | yes | 260 | 4 | 12.2 |
| a ground unit is withdrawn after two hours | S3 | head attack | 4.0 | yes | 260 | 4 | 12.2 |
| a ground unit is withdrawn after two hours | S3 | protect values | 4.0 | yes | 260 | 4 | 12.2 |
| a ground unit is withdrawn after two hours | S3 | greedy line | 4.0 | yes | 440 | 33 | 41.8 |
| a ground unit is withdrawn after two hours | S3 | min-cut containment | 4.0 | yes | 280 | 4 | 6.5 |
| a ground unit is withdrawn after two hours | S4 | no intervention | 228.0 | no | n/a | 0 | 0.0 |
| a ground unit is withdrawn after two hours | S4 | nearest flame | 2.0 | yes | 90 | 2 | 4.1 |
| a ground unit is withdrawn after two hours | S4 | head attack | 2.0 | yes | 90 | 2 | 4.1 |
| a ground unit is withdrawn after two hours | S4 | protect values | 2.0 | yes | 90 | 2 | 4.1 |
| a ground unit is withdrawn after two hours | S4 | greedy line | 3.0 | yes | 190 | 23 | 11.6 |
| a ground unit is withdrawn after two hours | S4 | min-cut containment | 2.0 | yes | 90 | 2 | 2.3 |
| a ground unit is withdrawn after two hours | S5 | no intervention | 389.0 | no | n/a | 0 | 0.0 |
| a ground unit is withdrawn after two hours | S5 | nearest flame | 3.0 | yes | 150 | 3 | 9.4 |
| a ground unit is withdrawn after two hours | S5 | head attack | 3.0 | yes | 150 | 3 | 9.4 |
| a ground unit is withdrawn after two hours | S5 | protect values | 3.0 | yes | 150 | 3 | 9.4 |
| a ground unit is withdrawn after two hours | S5 | greedy line | 3.0 | yes | 240 | 17 | 18.9 |
| a ground unit is withdrawn after two hours | S5 | min-cut containment | 3.0 | yes | 150 | 3 | 4.3 |
| a ground unit is withdrawn after two hours | S6 | no intervention | 410.0 | no | n/a | 0 | 0.0 |
| a ground unit is withdrawn after two hours | S6 | nearest flame | 3.0 | yes | 160 | 3 | 11.0 |
| a ground unit is withdrawn after two hours | S6 | head attack | 3.0 | yes | 160 | 3 | 11.0 |
| a ground unit is withdrawn after two hours | S6 | protect values | 3.0 | yes | 160 | 3 | 11.0 |
| a ground unit is withdrawn after two hours | S6 | greedy line | 3.0 | yes | 270 | 18 | 22.4 |
| a ground unit is withdrawn after two hours | S6 | min-cut containment | 3.0 | yes | 150 | 3 | 5.0 |
| the fire is reported an hour late | S1 | no intervention | 423.0 | no | n/a | 0 | 0.0 |
| the fire is reported an hour late | S1 | nearest flame | 6.0 | yes | 200 | 6 | 11.4 |
| the fire is reported an hour late | S1 | head attack | 6.0 | yes | 200 | 6 | 11.4 |
| the fire is reported an hour late | S1 | protect values | 6.0 | yes | 200 | 6 | 11.4 |
| the fire is reported an hour late | S1 | greedy line | 6.0 | yes | 240 | 24 | 13.6 |
| the fire is reported an hour late | S1 | min-cut containment | 6.0 | yes | 230 | 6 | 5.4 |
| the fire is reported an hour late | S2 | no intervention | 380.0 | no | n/a | 0 | 0.0 |
| the fire is reported an hour late | S2 | nearest flame | 7.0 | yes | 260 | 7 | 19.8 |
| the fire is reported an hour late | S2 | head attack | 7.0 | yes | 270 | 7 | 20.0 |
| the fire is reported an hour late | S2 | protect values | 7.0 | yes | 260 | 7 | 19.8 |
| the fire is reported an hour late | S2 | greedy line | 7.0 | yes | 280 | 24 | 22.3 |
| the fire is reported an hour late | S2 | min-cut containment | 10.0 | yes | 270 | 12 | 18.2 |
| the fire is reported an hour late | S3 | no intervention | 550.0 | no | n/a | 0 | 0.0 |
| the fire is reported an hour late | S3 | nearest flame | 7.0 | yes | 300 | 7 | 28.5 |
| the fire is reported an hour late | S3 | head attack | 7.0 | yes | 300 | 7 | 28.5 |
| the fire is reported an hour late | S3 | protect values | 7.0 | yes | 300 | 7 | 28.5 |
| the fire is reported an hour late | S3 | greedy line | 8.0 | yes | 500 | 51 | 46.9 |
| the fire is reported an hour late | S3 | min-cut containment | 6.0 | yes | 290 | 6 | 13.6 |
| the fire is reported an hour late | S4 | no intervention | 228.0 | no | n/a | 0 | 0.0 |
| the fire is reported an hour late | S4 | nearest flame | 5.0 | yes | 210 | 5 | 12.2 |
| the fire is reported an hour late | S4 | head attack | 5.0 | yes | 210 | 5 | 12.2 |
| the fire is reported an hour late | S4 | protect values | 5.0 | yes | 210 | 5 | 12.2 |
| the fire is reported an hour late | S4 | greedy line | 4.0 | yes | 250 | 27 | 15.4 |
| the fire is reported an hour late | S4 | min-cut containment | 4.0 | yes | 200 | 4 | 2.3 |
| the fire is reported an hour late | S5 | no intervention | 389.0 | no | n/a | 0 | 0.0 |
| the fire is reported an hour late | S5 | nearest flame | 6.0 | yes | 270 | 6 | 21.6 |
| the fire is reported an hour late | S5 | head attack | 6.0 | yes | 260 | 6 | 20.5 |
| the fire is reported an hour late | S5 | protect values | 6.0 | yes | 270 | 6 | 21.6 |
| the fire is reported an hour late | S5 | greedy line | 8.0 | yes | 320 | 32 | 26.1 |
| the fire is reported an hour late | S5 | min-cut containment | 7.0 | yes | 290 | 7 | 11.2 |
| the fire is reported an hour late | S6 | no intervention | 410.0 | no | n/a | 0 | 0.0 |
| the fire is reported an hour late | S6 | nearest flame | 6.0 | yes | 280 | 6 | 23.7 |
| the fire is reported an hour late | S6 | head attack | 6.0 | yes | 270 | 6 | 22.6 |
| the fire is reported an hour late | S6 | protect values | 6.0 | yes | 280 | 6 | 23.7 |
| the fire is reported an hour late | S6 | greedy line | 7.0 | yes | 350 | 27 | 30.5 |
| the fire is reported an hour late | S6 | min-cut containment | 6.0 | yes | 270 | 6 | 11.0 |

## The frozen risk model against the dataset's own fire history

120 fire records fall on 117 of 4,096 cells. Inputs found in the dataset: fuel_moisture, humidity_pct, slope_deg, temperature_c, vegetation_density, wind_ms. By the rule fixed in advance the model to use is `no_rain`; every model the dataset can feed is shown.

| Model | ROC AUC | Fires in the riskiest 5 % of cells | In the riskiest 10 % |
|---|---|---|---|
| `no_rain` | 0.469 | 5 % | 8 % |
| `weather_three` | 0.500 | 4 % | 9 % |
| `land_three` | 0.468 | 4 % | 7 % |
| `land_two` | 0.478 | 6 % | 7 % |
| `rule: driest fuel first` | 0.496 | 2 % | 9 % |
| chance | 0.500 | 5 % | 10 % |

Weather is one series for the whole grid, so it shifts every cell alike and cannot change the ranking of cells; the ranking comes from slope, vegetation and fuel moisture.

Share of each input outside the range the model was trained on: slope_deg 3 %; vegetation_density 3 %; fuel_moisture 0 %; wind_ms 100 %; temperature_c 0 %; humidity_pct 0 %.

In this stand-in the fire history was placed at random, so no model can beat chance here. The row only
shows that the path runs.

