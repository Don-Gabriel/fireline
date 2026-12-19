# Data-quality report

Every dataset the platform uses is checked by `fireline/dataquality.py` before use. This file is written by `scripts/build_risk_model.py`; nothing in it is typed by hand.

The public sources turned out clean, so the last section plants known faults in a copy of one weather table and shows that the checks find and repair them. That is the test that matters for the organisers' data, which may not be clean.

11 datasets checked, 124,784 rows or cells, 412 problems found and handled.

### weather: masinagudi

Rows in: 23,088. Rows out: 23,088. Problems found: 0.

All checks passed.

### weather: ooty

Rows in: 23,088. Rows out: 23,088. Problems found: 0.

All checks passed.

### weather: coonoor

Rows in: 23,088. Rows out: 23,088. Problems found: 0.

All checks passed.

### weather: mukurthi

Rows in: 23,088. Rows out: 23,088. Problems found: 0.

All checks passed.

### fire detections: modis

Rows in: 634. Rows out: 601. Problems found: 33.

| Check | Column | Failed | Action |
|---|---|---|---|
| low-confidence detection | confidence | 33 | row dropped |

### fire detections: viirs

Rows in: 3,358. Rows out: 2,979. Problems found: 379.

| Check | Column | Failed | Action |
|---|---|---|---|
| low-confidence detection | confidence | 379 | row dropped |

### layer: elevation

Rows in: 5,688. Rows out: 5,688. Problems found: 0.

All checks passed.

### layer: relief

Rows in: 5,688. Rows out: 5,688. Problems found: 0.

All checks passed.

### layer: slope

Rows in: 5,688. Rows out: 5,688. Problems found: 0.

All checks passed.

### layer: sunward

Rows in: 5,688. Rows out: 5,688. Problems found: 0.

All checks passed.

### layer: land-cover shares

Rows in: 5,688. Rows out: 5,688. Problems found: 0.

All checks passed.


## Fault-injection test: what was planted and what came back

What the checks reported on the damaged copy: fault-injection test (weather with planted faults)

Rows in: 23,318. Rows out: 23,088. Problems found: 2,148.

| Check | Column | Failed | Action |
|---|---|---|---|
| not a number | wind_speed_10m | 46 | set to missing |
| duplicate row | time | 230 | kept the first |
| outside -10 to 50 | temperature_2m | 53 | set to missing |
| outside 0 to 100 | relative_humidity_2m | 115 | set to missing |
| isolated jump over 12.0 | temperature_2m | 57 | set to missing |
| missing value | temperature_2m | 566 | interpolated up to 6 steps (0 left missing) |
| missing value | relative_humidity_2m | 575 | interpolated up to 6 steps (0 left missing) |
| missing value | wind_speed_10m | 506 | interpolated up to 6 steps (0 left missing) |


Faults planted in a table of 23,088 rows: missing temperature_2m: 461; missing relative_humidity_2m: 461; missing wind_speed_10m: 461; impossible humidity: 115; temperature spike: 115; text in wind speed: 46; duplicate rows: 230. Rows were then shuffled.

After cleaning: 23,088 rows (the original count), time order restored: True, values left missing: 0.

Error of the repaired table against the untouched original (root mean square, over all rows): temperature_2m 0.385; relative_humidity_2m 0.523; wind_speed_10m 0.054.
