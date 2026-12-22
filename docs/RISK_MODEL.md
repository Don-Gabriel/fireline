# Fire-risk model: what it is and how it was validated

The original validation tables below come from the 19 December run of `scripts/build_risk_model.py` and the [published evidence](../data/results/evidence.json). The [reliability and last-seen experiment](#reliability-and-the-last-seen-rule) uses the same public records. Neither the experiment nor the bulletin updates any frozen model or setting.

## Daily bulletin at the fire desk

Open **Daily bulletin** and switch between the dates. The map ranks each 1 km square against the other square-days shown. The ten numbers mark distinct 5 × 5 km grid blocks, clipped at the boundary. Each block gets the score of its highest-ranked square. Coordinates and distances from nearby named places locate **that square**, rounded to its centre. The map uses a common colour scale across the available dates.

The reasons beside a location are up to two positive contributions to its model score, calculated with LightGBM TreeSHAP. They describe inputs such as the temperature, elevation and satellite fire history. A fire cell-day means one square with a detection on one day. One large fire can account for many such records. A model contribution does not establish a cause.

**Weather and offline behaviour.** `GET /api/bulletin` reads only local files. **Fetch the forecast** uses the existing [Open-Meteo forecast service](https://open-meteo.com/en/docs), requesting 30 preceding days for rainfall history and three forecast days. Weather data by Open-Meteo, aggregated here by local calendar date (IST) at each point. Each square uses the nearest forecast point. The [free service limits](https://open-meteo.com/en/pricing) count longer windows and multiple locations against the quota. Reading a bulletin never makes that request.

- The desk shows the retrieval time and flags weather older than six hours. When today's full day is present but tomorrow's is incomplete, only today appears.
- If the saved forecast is absent, damaged or no longer covers today, a **historical replay** uses archived weather from 29–30 April 2024. This in-sample illustration is labelled with its original dates. It makes no prediction for the current day.
- Older caches may have fewer than 30 preceding days. Incomplete rolling totals use the model's missing-value branches. Dry runs count only the known days with at most 1 mm rain each. Only completed preceding years in the public archive supply fire history. Years after 2024 are excluded.

**Limits.** The seasonal test used recorded weather from 31 January through 30 April. December, for example, falls outside that window. Real forecasts have their own errors. For both bulletin dates the two recent-fire inputs are fixed at zero, even if the desk displays satellite reports. This gives one scenario without known ongoing fires. It differs from the separately trained new-fire model below. Use the map as an experimental relative ranking. A high rank cannot confirm an ignition or justify dispatch. The incident planner never consumes this ranking.

## What it predicts

The chance that a 1 km cell of the Nilgiris region (79 x 72 cells) has a satellite-detected fire on a given day of the dry season (31 January to 30 April).

- Fire records: NASA FIRMS (MODIS and VIIRS), 3,580 detections after cleaning, which make 2,183 fire cell-days in 2017 to 2024.
- Fire cell-days per year: 2017: 303, 2018: 191, 2019: 552, 2020: 96, 2021: 84, 2022: 71, 2023: 220, 2024: 408.
- One fire cell-day in every 2,925 cell-days in the test years. The target is rare, so accuracy is meaningless here and is not reported.
- 29 inputs: the day's weather and the dryness built up before it (13), terrain and land cover (12), how often the cell and its neighbours burned in earlier years (2), and satellite detections around the cell over the previous three days (2).

## How it was tested

Each year from 2020 to 2024 was predicted by a model trained only on the years before it. The retrospective test includes observed afternoon wind, daily extremes and total rain on the target day. Those values would be unavailable that morning. The live bulletin uses forecast weather and has no measured live accuracy. The settings of the model were fixed in advance and not tuned on the test years. The list of inputs was revised once after a first look at these results (the detections of the previous three days were added, with the persistence baseline to judge them against), so the scores are slightly kinder than a truly untouched test would give.

Pooled over the 5 test years (2,570,976 cell-days, 879 with fire):

| Model | ROC AUC | Average precision | Times better than chance | Fires in the top 1 % of cell-days | top 5 % | top 10 % |
|---|---|---|---|---|---|---|
| **Detection ranking with recorded weather and recent fire reports** | 0.869 | 2.09 % | 61x | 31 % | 53 % | 64 % |
| **New-fire risk: the same without the last days' detections** | 0.817 | 0.18 % | 5x | 10 % | 31 % | 48 % |
| Logistic regression on everything | 0.809 | 3.78 % | 111x | 26 % | 38 % | 49 % |
| Baseline: fire stays where the satellites last saw it | 0.682 | 4.39 % | 128x | 32 % | 40 % | 42 % |
| Baseline: where it burned in earlier years | 0.748 | 0.08 % | 2x | 2 % | 12 % | 30 % |
| Baseline: driest fuel first | 0.646 | 0.06 % | 2x | 3 % | 11 % | 16 % |

Two questions are answered here. *Historical detection ranking* knows where fire was detected over the last three days, so much of its skill is following fires that are already burning; the fair baseline for it is the persistence row. *New-fire risk* knows nothing about current fires and was tested separately for pre-positioning in simulation.

Reading. Flagging the riskiest 5 % of cell-days, the historical model catches 53 % of fires against 40 % for persistence and 38 % for logistic regression. At the very top of the list it is not the best: its average precision (2.09 %) is below persistence (4.39 %) and logistic regression (3.78 %). For the few cells next to yesterday's fire, the simple rule ranks as well or better; the model earns its place further down the list, on fires that are not next to a known one. The new-fire model, with no knowledge of current fires, is 5 times better than chance and puts 48 % of fires in the riskiest 10 % of cell-days: useful for ranking, far from a forecast of individual fires.

What each kind of input contributes (same test, gradient boosting):

| Inputs | ROC AUC | Average precision | Fires in the top 5 % |
|---|---|---|---|
| recorded weather, terrain, history and recent detections | 0.869 | 2.09 % | 53 % |
| without the last days' detections (new-fire risk) | 0.817 | 0.18 % | 31 % |
| weather + terrain only (no fire information at all) | 0.812 | 0.16 % | 27 % |
| weather only | 0.724 | 0.10 % | 21 % |
| terrain and land cover only | 0.759 | 0.09 % | 17 % |

Year by year (historical model / new-fire model / persistence baseline):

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
| Historical detection ranking | 0.869 | 0.843 | 53 % | 46 % |
| New-fire risk | 0.817 | 0.791 | 31 % | 29 % |

Reading: holding the place out as well costs 0.026 of ROC AUC for the historical model and 0.026 for the new-fire model. The skill is not just memory of places.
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

<!-- public-calibration -->
## Reliability and the last-seen rule

Run `python scripts/calibration.py` to regenerate this section and [the public-data results](../data/results/calibration.json). The script repeats the earlier rolling-year test in memory. It leaves the frozen models and the separate official evaluation unchanged.

### When the estimate is close to one in a hundred

These bands use the estimated probability itself. Each includes its lower edge and excludes its upper edge, except the final band, which includes 100%. The unit is one 1 km square on one day.

| Probability band | Cell-days | Mean estimate | Observed rate | Detections (cell-days) |
|---|---:|---:|---:|---:|
| 0–0.01% | 1,315,320 | 0.0049% | 0.0049% | 65 |
| 0.01–0.05% | 948,778 | 0.0221% | 0.0240% | 228 |
| 0.05–0.1% | 175,358 | 0.0694% | 0.0667% | 117 |
| 0.1–0.5% | 118,283 | 0.1868% | 0.2215% | 262 |
| 0.5–0.8% | 6,416 | 0.6226% | 0.8416% | 54 |
| 0.8–1.2% | 2,857 | 0.9642% | 0.8750% | 25 |
| 1.2–2% | 1,825 | 1.5086% | 1.4247% | 26 |
| 2–5% | 1,471 | 3.0356% | 2.3114% | 34 |
| 5–10% | 513 | 6.6268% | 7.7973% | 40 |
| 10–100% | 155 | 15.8809% | 18.0645% | 28 |

In the 0.8–1.2% band, 25 of 2,857 cell-days had a detection (0.88% against 0.96% predicted). Nearby squares and consecutive days can belong to one fire. Treat sparse bands cautiously.

We also tried a logistic correction to the model log odds. It used only the 2018 and 2019 predictions, each made from earlier years. The same correction was then applied throughout 2020–2024. Total expected detections changed from 815.1 to 3317.4 against 879 observed. Mean log loss changed from 0.0025554 to 0.0030784 (lower is better). The adjustment did not improve pooled loss. The correction is experimental and separate from all deployed scores.

### Can the model break ties in the last-seen rule?

We kept the existing persistence score (ten times yesterday’s count in a 3 × 3 neighbourhood, plus the last three days in a 5 × 5 neighbourhood). For the combination we rounded this count to remove floating-point noise and added half the model probability. This preserves different counts and uses the model to order ties. We tried one rule, without fitting a weight.

| Test year | Fire cell-days | Model AP | Persistence AP | Combined AP |
|---|---:|---:|---:|---:|
| 2020 | 96 | 2.118% | 1.365% | 1.573% |
| 2021 | 84 | 0.209% | 0.199% | 0.322% |
| 2022 | 71 | 0.389% | 0.166% | 0.300% |
| 2023 | 220 | 0.997% | 0.859% | 1.157% |
| 2024 | 408 | 6.755% | 9.608% | 10.175% |
| Pooled | 879 | 2.091% | 4.386% | 4.765% |

The combined rule beat both individual methods on pooled average precision (AP). We retain it as a research result only.
The earlier baseline results were known when this rule was proposed. These results measure a retrospective experiment on public records with recorded weather and recent detections. They do not validate live forecast accuracy.
<!-- /public-calibration -->

<!-- bulletin-timing -->
### Time per bulletin

On Windows with Python 3.11.9, the median was **296.5 ms** from the cached 4-point Open-Meteo forecast and **353.8 ms** for the archived replay. Each figure covers two maps, ten ranked blocks per day and their explanations. The measurements exclude the initial model and file loads, HTTP, browser rendering and weather downloads.

Run `python scripts/benchmark_bulletin.py` for 11 warm calls per mode using the [saved forecast](../tests/data/open_meteo_forecast.json) and an isolated empty cache. The [timing record](../data/results/bulletin_timing.json) includes each observation. Times depend on the machine and its other workloads.
<!-- /bulletin-timing -->
