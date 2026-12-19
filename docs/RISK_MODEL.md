# Fire-risk model: what it is and how it was validated

Written by `scripts/build_risk_model.py` from the numbers of its last run (19 Dec 2026, 21:46). Every figure is in `outputs/risk_metrics.json`.

## What it predicts

The chance that a 1 km cell of the Nilgiris region (79 x 72 cells) has a satellite-detected fire on a given day of the dry season (31 January to 30 April).

- Fire records: NASA FIRMS (MODIS and VIIRS), 3,580 detections after cleaning, which make 2,183 fire cell-days in 2017 to 2024.
- Fire cell-days per year: 2017: 303, 2018: 191, 2019: 552, 2020: 96, 2021: 84, 2022: 71, 2023: 220, 2024: 408.
- One fire cell-day in every 2,925 cell-days in the test years. The target is rare, so accuracy is meaningless here and is not reported.
- 29 inputs: the day's weather and the dryness built up before it (13), terrain and land cover (12), how often the cell and its neighbours burned in earlier years (2), and satellite detections around the cell over the previous three days (2).

## How it was tested

Each year from 2020 to 2024 was predicted by a model trained only on the years before it. Nothing from a test year, or later, reaches the model that predicts it. The settings of the model were fixed in advance and not tuned on the test years. The list of inputs was revised once after a first look at these results (the detections of the previous three days were added, with the persistence baseline to judge them against), so the scores are slightly kinder than a truly untouched test would give.

Pooled over the 5 test years (2,570,976 cell-days, 879 with fire):

| Model | ROC AUC | Average precision | Times better than chance | Fires in the top 1 % of cell-days | top 5 % | top 10 % |
|---|---|---|---|---|---|---|
| **Next-day fire: gradient boosting on everything known that morning** | 0.869 | 2.09 % | 61x | 31 % | 53 % | 64 % |
| **New-fire risk: the same without the last days' detections** | 0.817 | 0.18 % | 5x | 10 % | 31 % | 48 % |
| Logistic regression on everything | 0.809 | 3.78 % | 111x | 26 % | 38 % | 49 % |
| Baseline: fire stays where the satellites last saw it | 0.682 | 4.39 % | 128x | 32 % | 40 % | 42 % |
| Baseline: where it burned in earlier years | 0.748 | 0.08 % | 2x | 2 % | 12 % | 30 % |
| Baseline: driest fuel first | 0.646 | 0.06 % | 2x | 3 % | 11 % | 16 % |

Two questions are answered here. *Next-day fire* knows where fire was detected over the last three days, so much of its skill is following fires that are already burning; the fair baseline for it is the persistence row. *New-fire risk* knows nothing about current fires and is the one to use for deciding where to station units before anything is burning.

Reading. Flagging the riskiest 5 % of cell-days, the next-day model catches 53 % of fires against 40 % for persistence and 38 % for logistic regression. At the very top of the list it is not the best: its average precision (2.09 %) is below persistence (4.39 %) and logistic regression (3.78 %). For the few cells next to yesterday's fire, the simple rule ranks as well or better; the model earns its place further down the list, on fires that are not next to a known one. The new-fire model, with no knowledge of current fires, is 5 times better than chance and puts 48 % of fires in the riskiest 10 % of cell-days: useful for ranking, far from a forecast of individual fires.

What each kind of input contributes (same test, gradient boosting):

| Inputs | ROC AUC | Average precision | Fires in the top 5 % |
|---|---|---|---|
| everything known that morning | 0.869 | 2.09 % | 53 % |
| without the last days' detections (new-fire risk) | 0.817 | 0.18 % | 31 % |
| weather + terrain only (no fire information at all) | 0.812 | 0.16 % | 27 % |
| weather only | 0.724 | 0.10 % | 21 % |
| terrain and land cover only | 0.759 | 0.09 % | 17 % |

Year by year (next-day model / new-fire model / persistence baseline):

| Test year | Fire cell-days | ROC AUC | Average precision | Fires in the top 5 % |
|---|---|---|---|---|
| 2020 | 96 | 0.855 / 0.836 / 0.594 | 2.12 / 0.11 / 1.36 % | 41 / 34 / 21 % |
| 2021 | 84 | 0.869 / 0.846 / 0.559 | 0.21 / 0.08 / 0.20 % | 44 / 30 / 15 % |
| 2022 | 71 | 0.819 / 0.799 / 0.559 | 0.39 / 0.21 / 0.17 % | 45 / 35 / 15 % |
| 2023 | 220 | 0.860 / 0.836 / 0.625 | 1.00 / 0.44 / 0.86 % | 54 / 42 / 28 % |
| 2024 | 408 | 0.884 / 0.796 / 0.774 | 6.75 / 0.32 / 9.61 % | 58 / 27 / 58 % |

## Held out in space as well as time

The test above holds out a year, not a place: every cell of a test year was also in the training years, and neighbouring cells look alike. To see how much of the skill is the model having memorised places, the region was cut into 12 km blocks dealt into four interleaved groups, and each group in each test year was predicted by a model that had seen neither that year nor any cell of that group.

| Model | ROC AUC, year held out | ROC AUC, year and place held out | Fires in the top 5 %, year held out | year and place held out |
|---|---|---|---|---|
| Next-day fire | 0.869 | 0.843 | 53 % | 46 % |
| New-fire risk | 0.817 | 0.791 | 31 % | 29 % |

Reading: holding the place out as well costs 0.026 of ROC AUC for the next-day model and 0.026 for the new-fire model. The skill is not just memory of places.
The inputs that count fires around a cell reach up to a few kilometres, so a little information still crosses block edges.

## Are the probabilities right?

Over the test years the model predicted 815 fire cell-days in total; 879 happened.

| Risk band (by predicted risk) | Cell-days | Predicted fires | Observed fires |
|---|---|---|---|
| lowest half | 1,285,488 | 61.5 | 62 |
| 50-90 % | 1,028,390 | 239.4 | 253 |
| 90-99 % | 231,388 | 267.1 | 294 |
| 99-99.9 % | 23,139 | 135.9 | 166 |
| top 0.1 % | 2,571 | 111.2 | 104 |

The totals agree to within a quarter.

## What the model leans on

Share of the model's total gain, top ten inputs:

| Input | Share |
|---|---|
| fires_yesterday_nearby | 23.8 % |
| fires_last_3_days_nearby | 12.9 % |
| rh_min_3d | 6.3 % |
| fires_nearby_per_year_before | 5.1 % |
| fuel_moisture_min | 4.2 % |
| elevation | 4.1 % |
| km_to_settlement | 4.1 % |
| day_of_year | 3.8 % |
| tmax_3d | 3.1 % |
| gust_max | 2.8 % |

Gain says what the trees split on. What moves individual predictions is better shown by SHAP values (LightGBM's TreeSHAP, over all 408 fire cell-days of 2024 and as many other cell-days). Share of the mean absolute SHAP value, top ten inputs:

| Input | Share |
|---|---|
| fires_last_3_days_nearby | 12.6 % |
| fires_yesterday_nearby | 11.2 % |
| fires_nearby_per_year_before | 7.4 % |
| elevation | 6.1 % |
| tmax_3d | 5.3 % |
| day_of_year | 4.8 % |
| fuel_moisture_min | 4.8 % |
| grass | 4.7 % |
| rain_today | 4.6 % |
| km_to_settlement | 4.1 % |

## Using the model: where to station units

Bases were chosen using only data up to 2021, then judged against the 699 fire cell-days that happened in 2022 to 2024. A base may go in any of the 704 cells with buildings. Distance is straight-line (we have no road data), so this compares siting rules, it does not predict response times.

Mean distance from a later fire to its nearest base, and the share of later fires within 10 km:

| Bases | From the model's risk map | From where it burned before | In the largest towns | Even coverage |
|---|---|---|---|---|
| 1 | 24.5 km, 13 % | 24.5 km, 13 % | 43.5 km, 1 % | 25.4 km, 6 % |
| 2 | 20.5 km, 15 % | 21.6 km, 15 % | 23.8 km, 17 % | 19.9 km, 10 % |
| 3 | 15.6 km, 35 % | 15.9 km, 35 % | 20.0 km, 19 % | 18.9 km, 11 % |
| 4 | 14.6 km, 37 % | 14.4 km, 43 % | 15.0 km, 32 % | 16.9 km, 15 % |

Reading: on mean distance the model's map gave the closest bases in 1 of 4 cases, tied in 1, and was beaten by a simpler rule in 2; averaged over the cases it is 0.1 km farther than the best simple rule. On the share of later fires within 10 km it was the best in 0 of 4. That is not evidence that the model improves siting. Its ranking of cells is real (see the tables above) but it does not translate into better-placed bases here.

## Limits

- A satellite detection is not the same as an ignition: small, short or cloud-covered fires are missed, and one large fire produces many detections on neighbouring cells and following days.
- Weather comes from four reanalysis series, each cell using the nearest. It cannot see local wind.
- Fire totals swing several-fold from year to year, so year-by-year scores swing too. The pooled scores hide that; the year table shows it.
- The fire-history inputs make the model partly a map of where fire has been. The table of inputs shows how much is left without them.
- Land cover is a single 2021 map used for all years.
