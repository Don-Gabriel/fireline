# Risk model and simulator, linked: does it help the response?

Written by `scripts/risk_link_experiment.py` from its last run (19 Dec 2026, 21:00). Numbers: `outputs/risk_link.json`.

## What is linked

- `fireline/risklink.py` reads the regional risk map (1 km cells) onto each simulation site (100 m cells).
- `make_real_scenario(..., ignition='risk')` starts fires in proportion to that risk; `ignition_cell=` starts one where a satellite really detected a fire.
- `make_real_scenario(..., station='risk')` keeps the units at the cell with the least risk-weighted distance to fuel.

## The test

84 recorded fires inside the four sites that the risk map never saw, each run under 4 recorded weather windows (dry_day, worst_days), with the same planner (race-constrained minimum cut, 4 crews and 1 helicopter) and three stations: 336 like-for-like cases, 1008 runs.

Two folds keep the test fair:

- `held_out`: map trained on 2017 to 2021, fires taken from 2022 to 2024.
- `held_out_early`: map trained on 2020 to 2024 (weather and terrain only), fires taken from 2017 to 2019.

| Fold | Site | Detections in the test years | Fires used | Station: built | risk | even |
|---|---|---|---|---|---|---|
| held_out | masinagudi | 6 | 5 | (33, 33) | (41, 23) | (30, 30) |
| held_out | ooty | 2 | 2 | (27, 11) | (23, 39) | (31, 32) |
| held_out | coonoor | 8 | 8 | (30, 31) | (29, 41) | (34, 33) |
| held_out | mukurthi | 0 | 0 | (58, 32) | (28, 31) | (31, 31) |
| held_out_early | masinagudi | 25 | 24 | (33, 33) | (36, 30) | (30, 30) |
| held_out_early | ooty | 4 | 4 | (27, 11) | (24, 43) | (31, 32) |
| held_out_early | coonoor | 11 | 11 | (30, 31) | (36, 33) | (34, 33) |
| held_out_early | mukurthi | 95 | 30 | (58, 32) | (37, 22) | (31, 31) |

## Result

| Station | Mean area burned | Mean distance to the fire | Contained | Value lost |
|---|---|---|---|---|
| built | 14.6 ha | 3.3 km | 100 % | 17.2 |
| risk | 12.3 ha | 2.7 km | 100 % | 15.6 |
| even | 11.8 ha | 2.5 km | 100 % | 15.0 |

Area saved by the risk-sited station, same fire and weather (positive = risk station better; 95 % interval):

- against the built station: +2.3 ha (+1.3 to +3.2); better in 145, worse in 60 of 336
- against the even station: -0.6 ha (-1.1 to -0.0); better in 80, worse in 104 of 336

Against the built station the risk-sited station burns less, and the interval excludes zero. Against the even station the risk-sited station burns MORE, and the interval excludes zero.
The comparison with the even station is the one that says whether the *risk map* adds anything beyond putting the station in the middle of the fuel.

By site:

| Site | Fires | built | risk | even | risk vs built | risk vs even |
|---|---|---|---|---|---|---|
| coonoor | 19 | 15.5 ha | 17.6 ha | 17.6 ha | -2.1 (-3.0 to -1.3) | -0.1 (-0.7 to +0.5) |
| masinagudi | 29 | 12.2 ha | 10.8 ha | 12.4 ha | +1.4 (+0.8 to +2.1) | +1.6 (+0.9 to +2.4) |
| ooty | 6 | 17.9 ha | 19.3 ha | 17.5 ha | -1.5 (-11.3 to +6.7) | -1.9 (-6.8 to +1.9) |
| mukurthi | 30 | 15.8 ha | 9.0 ha | 6.3 ha | +6.7 (+5.4 to +8.2) | -2.7 (-3.6 to -1.9) |

By weather:

| Condition | built | risk | even | risk vs built | risk vs even |
|---|---|---|---|---|---|
| dry_day | 8.0 ha | 6.7 ha | 6.6 ha | +1.4 (+0.6 to +2.1) | -0.1 (-0.6 to +0.4) |
| worst_days | 21.2 ha | 17.9 ha | 16.9 ha | +3.3 (+1.5 to +4.9) | -1.0 (-2.1 to -0.1) |

## Limits

- The intervals treat every case as independent. They are not: fires recorded in one site cluster in a few places, and each fire is reused under several weather windows. The true uncertainty is wider than shown.
- A detection is located to a few hundred metres and is moved to the nearest cell where a scenario fire may start (at most 500 m). The weather is a recorded dry or dangerous window, not the weather of the day of the detection.
- The risk map has 1 km cells, so inside a 6.4 km site it holds about 40 distinct values.
- One station per site, straight-line siting, simulated response. Nothing here is a claim about real response times.
- Sites with no recorded fire in a fold contribute nothing to that fold.
