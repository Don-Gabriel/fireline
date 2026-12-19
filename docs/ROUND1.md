# Round 1 brief

Ooty Hacks 2026, Mission 01: The Fireline. What we built, and where to look for each thing Round 1
scores. Every figure here is in [data/results/evidence.json](../data/results/evidence.json) or in the
section of [FIRELINE_PLAN.md](FIRELINE_PLAN.md) that is named beside it.

## In 50 words

Fireline simulates wildfire on Nilgiris terrain and plans containment. Instead of chasing the nearest
flame, it cuts the fire off along the cheapest line crews can reach in time. On 80 worst-day fires it
burns 38 % less than nearest-flame attack and matches the strongest baseline with under half the
actions.

## In 150 words

Fireline is a wildfire simulator, a fire-risk model and a containment planner, joined in one offline
tool a duty officer can use. The simulator runs on a 64 × 64 grid of 100 m cells with real elevation,
land cover and eight dry seasons of recorded weather for four Nilgiris sites. The planner treats
containment as a minimum-cut problem: find the cheapest set of cells that separates the fire from
everything else, using only cells a unit can reach before the fire does, and solve it again as the
fire moves. Against the same fires, weather and units, it burns 10.7 ha where the nearest-flame
response burns 17.3 ha, with 28 % fewer actions and 30 % less travel. Against the strongest of four
baselines, a line-builder with no joint plan, it holds the same worst-day area with under half the
actions. We checked the simulator against 393 real fires seen by satellite, and we report what did
not work.

## By criterion

### The AI/ML model

- **Fire-risk model.** Gradient-boosted trees (LightGBM), 29 features from weather, terrain, land
  cover and satellite fire records. It gives the chance of a detected fire in each 1 km square on each
  day across 79 by 72 km.
- **Validation.** Each year from 2020 to 2024 is predicted from earlier years only: 2,570,976
  square-days, 879 with a fire. ROC AUC 0.869; 0.843 when whole blocks of the map are also held out.
  The riskiest 5 % of square-days hold 53 % of fires, against 40 % for "fire stays where it was last
  seen" and 38 % for logistic regression on the same inputs.
- **What it loses on.** Average precision: 2.1 % against 4.4 % for the last-seen rule.
- **A portable version.** Six small models from seven plain inputs (temperature, humidity, wind, rain,
  fuel moisture, slope, vegetation), with the direction of each physical input fixed in advance, so that
  a model can be run on a dataset that lacks our own inputs. ROC AUC 0.778 on the same held-out years.
  See [RISK_PORTABLE.md](RISK_PORTABLE.md).
- Where: [RISK_MODEL.md](RISK_MODEL.md), [fireline/risk.py](../fireline/risk.py),
  `scripts/build_risk_model.py`.

### Innovation

- **Containment as a race-constrained minimum cut.** A cell can only be part of the line if a unit can
  reach and treat it before the fire arrives. Under that rule the cheapest closed line is an exact
  minimum cut, found in 7.5 ms on average, so it can be re-solved every 30 minutes and on every wind
  change.
- **A language model that cannot invent a number.** The hosted model writes the commander's briefing;
  a check drops any answer holding a number that is not in the simulator state.
- Where: [fireline/mincut.py](../fireline/mincut.py), [fireline/policies.py](../fireline/policies.py),
  [fireline/briefing.py](../fireline/briefing.py).

### Technical complexity

- Arrival-time fire simulator: Rothermel wind and slope factors, Anderson's ellipse, canopy wind
  sheltering, ember spotting. A fire can cross several cells in one step.
- Units with speed, capacity and cooldown; a forecast solved as a shortest-path problem; an exact
  graph cut; paired experiments with bootstrap intervals; a data-quality pipeline with a
  fault-injection test; a local API and a web interface that run with no connection.
- 177 automated tests. A 16-hour fire with the planner runs in 0.26 s.
- Where: [fireline/](../fireline), [tests/](../tests), plan sections 4, 5, 8 and 9.

### Research

- The spread model follows the structure of published models (Rothermel's 1972 surface-fire model,
  Anderson's 1983 ellipse as used by FARSITE), taken from the level-set wildfire documentation. The
  plan says which parts are from the literature and which are ours; sources are in its section 14.
- We tested our own ideas and kept the negative results: the wind ensemble did not help, the risk map
  does not site a station better than a central point, one fitted spread rate does not hold across
  years, and the small fine-tuned model was judged worse than its base.
- Where: [FIRELINE_PLAN.md](FIRELINE_PLAN.md) (each statement is marked fact, inference or
  assumption), sections 15b, 15g and 15i.

### Relevance to the problem statement

- The stated grid (64 × 64, 100 m, 10-minute step), limited units with movement, capacity and
  cooldown, and a core that runs without internet.
- Baseline against optimised response under identical starting conditions, on the four measures the
  statement names: burned area 17.3 → 10.7 ha, containment time 242 → 179 min, actions 15.7 → 11.3,
  unit travel 14.8 → 10.4 km.
- Adaptability: an unannounced 90° wind turn costs the planner 1.1 ha, a withdrawn crew 0.7 ha, and
  every fire is still contained.
- Against the strongest of four baselines on the worst days (greedy line: line built ahead of the fire
  one cell at a time, no joint plan): the same area, 10.7 against 11.2 ha (difference 0.5, interval
  −0.4 to 1.4), with 11.3 against 25.4 actions and containment in 179 against 219 minutes. On a dry
  afternoon and with two fires the planner burns less than all four.
- Where: `scripts/scorecard.py`, `fireline/policies.py`, the evidence page of the interface.

### Dataset

- Collected by us from public sources, since the organisers' data arrives at hour 12: Copernicus DEM,
  ESA WorldCover 2021, Open-Meteo ERA5 hourly weather for January to April 2017–2024, and NASA FIRMS
  fire detections (634 MODIS, 3,358 VIIRS).
- Every table and layer goes through the data-quality pipeline before use. It removed 33 MODIS and
  379 VIIRS rows and reports why. In a test with planted errors it found and repaired 1,889 faults.
- Generated by our simulator: 2,513 situation-to-briefing pairs, 1,200 of them rewritten by a hosted
  model and kept only because every number passed the check.
- Where: [DATA_QUALITY.md](DATA_QUALITY.md), [data/real/](../data/real),
  [DISCLOSURE.md](DISCLOSURE.md).

### Impact

- A duty officer marks a fire on the map and gets an order sheet in about 3 seconds: which unit builds
  which stretch of line, in which direction, starting when, with a briefing in English or Tamil.
- It needs a laptop and no connection.
- On the worst recorded days it holds a fire to 10.7 ha that would burn 157 ha left alone.
- Where: `.\run.bat` on Windows or `./run.sh` on Linux and macOS (the first run installs what it needs),
  then http://localhost:8000.

## Use of Adaption

| Use | Result |
|---|---|
| Hosted inference inside the product (Gemma 31B) | Briefings in English and Tamil; 40 of 40 and 39 of 40 pass the number check |
| Teacher data set | 1,200 briefings written by the hosted model, all 1,200 passed the check |
| AutoScientist fine-tune of Qwen3.5 2B | Finished in 56 minutes. The platform's judge preferred the tuned model in 20 % of 200 held-out comparisons, so it is not used |
| Adaptive Data on 2,513 briefings | Launched to improve the data set. Still running at 1,000 of 2,513 rows, and its interim score is lower than the original (6.5 against 7.0), so we use the original set |

## What we do not claim

- The fires are simulated. The spread rate is the right scale against 393 real fires (0.4 to 1.8 times
  the observed distance, depending on the year) and is not fitted to them.
- That the planner burns less than every baseline on the worst days. Against greedy line it burns the
  same and does it with less than half the work.
- The planner does not foresee a wind change; it re-plans after one.
- The organisers' datasets were not released when this was written.

## Two-minute demo

1. Open the duty desk. Click a point on the Masinagudi map. Read out the order sheet.
2. Change "Wind from the" to north and press "Plan again". The line moves.
3. Open "Compare three responses". Play it. Turn on "Wind turns 90°" and run again.
4. Open "The evidence". Point at the intervals, then at "What this does not show".
