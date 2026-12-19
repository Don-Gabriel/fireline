# The portable fire-risk model

Written by `scripts/build_portable_risk_model.py` on 2026-12-20 02:02 +0530. Nothing here is typed by hand.

## Why it exists

Our main risk model uses 29 inputs. Several exist only in our own data: how often each square burned
in earlier years, distance to farmland, rain over the last thirty days. A dataset from somebody else
will not have them, and the organisers' dataset may be used for testing only. These models are trained
on our own data from seven plain inputs, so they can be run on a foreign dataset without being refitted.

## Inputs

| Input | Unit | Meaning | 1st to 99th percentile in training |
|---|---|---|---|
| `temperature_c` | degrees Celsius | highest air temperature of the day | 16.8 to 36.3 |
| `humidity_pct` | per cent | lowest relative humidity of the day | 10 to 76 |
| `wind_ms` | metres per second | afternoon wind speed at 10 m | 0.462 to 5.07 |
| `rain_mm` | millimetres | rain on the day | 0 to 16.4 |
| `fuel_moisture` | fraction, 0 to 1 | lowest dead-fuel moisture of the day | 0.086 to 0.436 |
| `slope_deg` | degrees | slope of the ground | 0.717 to 30.5 |
| `vegetation_density` | fraction, 0 to 1 | how much burnable vegetation covers the cell | 0.36 to 0.85 |

## Which model is used

The first one in this table whose inputs are all present in the dataset. The choice depends on what the
dataset contains, never on how the models score on it. Every model the dataset can feed is reported.

Tested on 2,570,976 square-days from 2020 to 2024, of which 879 had a fire. Each year is predicted by models trained on earlier years.

| Model | Inputs | ROC AUC | Average precision | Fires in the riskiest 5 % | ROC AUC with directions left free |
|---|---|---|---|---|---|
| `all_seven` | 7: temperature_c, humidity_pct, wind_ms, rain_mm, fuel_moisture, slope_deg, vegetation_density | 0.778 | 0.12 % | 25 % | 0.785 |
| `no_rain` | 6: temperature_c, humidity_pct, wind_ms, fuel_moisture, slope_deg, vegetation_density | 0.775 | 0.12 % | 23 % | 0.787 |
| `weather_four` | 4: temperature_c, humidity_pct, wind_ms, rain_mm | 0.597 | 0.05 % | 6 % | 0.709 |
| `weather_three` | 3: temperature_c, humidity_pct, wind_ms | 0.600 | 0.05 % | 8 % | 0.692 |
| `land_three` | 3: fuel_moisture, slope_deg, vegetation_density | 0.757 | 0.10 % | 20 % | 0.746 |
| `land_two` | 2: slope_deg, vegetation_density | 0.692 | 0.07 % | 15 % | 0.692 |
| Rule: driest fuel first | 1 | 0.646 | 0.06 % | 11 % | |
| Main model, for comparison | 29 | 0.869 | 2.09 % | 53 % | |

## Directions fixed before training

Left free, the model learns that hotter days are safer. That is true of our data and wrong in general: in
the Nilgiris the cool highland grasslands burn more than the warm lowland forest, so temperature stands in
for altitude. Carried to another place, that would point the wrong way. So each physical input may only
push the risk in the direction physics says: hotter, windier, drier air, drier fuel and less rain can only
raise it. Slope and vegetation density are left free. The last column of the table above shows what this
costs on our own held-out years.

| Input | Allowed direction |
|---|---|
| `temperature_c` | higher means more risk |
| `humidity_pct` | higher means less risk |
| `wind_ms` | higher means more risk |
| `rain_mm` | higher means less risk |
| `fuel_moisture` | higher means less risk |
| `slope_deg` | free |
| `vegetation_density` | free |

With whole 12 km blocks of the map held out as well as the year, `all_seven` scores ROC AUC 0.745 and finds 19 % of fires in the riskiest 5 %. That is the nearest thing we have to a test on a place it has not seen.

## Does it behave sensibly

Mean predicted risk when one input is set to its 5th and to its 95th percentile and the others are left
as they were (20,000 sampled square-days, `all_seven`).

| Input | Low value | High value | Risk at low | Risk at high | Higher input means |
|---|---|---|---|---|---|
| `temperature_c` | 18 | 34.2 | 0.0071 | 0.0105 | more risk |
| `humidity_pct` | 14 | 66 | 0.0099 | 0.0049 | less risk |
| `wind_ms` | 0.732 | 4.56 | 0.0088 | 0.0098 | more risk |
| `rain_mm` | 0 | 6.9 | 0.0103 | 0.0027 | less risk |
| `fuel_moisture` | 0.0976 | 0.342 | 0.0131 | 0.0040 | less risk |
| `slope_deg` | 1.01 | 23.4 | 0.0054 | 0.0189 | more risk |
| `vegetation_density` | 0.395 | 0.85 | 0.0050 | 0.0098 | more risk |

## What it cannot do

- The probability is for our own setting: a 1 km square, one dry-season day, the Nilgiris, a fire
  seen by satellite. On another dataset the ranking may carry over. The level will not.
- It knows nothing about where fires were before. That is what the main model gains most from.
- Values far outside the training ranges above are extrapolation. `fireline.portable.outside_training_range`
  reports how much of a dataset that is.
- A dataset from wet forest, grassland plains or another season is a different problem. We expect it to
  do worse there and do not know by how much.
