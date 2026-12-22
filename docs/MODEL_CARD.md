# Fireline model card

## Participant release update, 21 December

The synthetic bonus mission has a separate [development and evaluation procedure](BLACKOUT.md). Its brief permits development on CAL01. Only this new estimator learns from CAL01. It uses neither blind scenario for fitting. The original Fireline models remain frozen. The [reference experiment](ORGANISERS_TEST.md) uses the supplied static grid, weather and fleet with that freeze. Main challenge labels and blind outcomes are unavailable.

**Intended use** — The duty desk lets an officer explore a reported fire, compare simulated
responses and review areas that may merit observation. The evidence supports retrospective
ranking and controlled simulation. Field use, autonomous dispatch, route safety and individual
ignition probabilities remain unvalidated.

**Scope** — Nilgiris and adjoining terrain, public records from 2017–2024, and the
[model freeze of 20 December 2026](../data/model/FROZEN.json). The [data sheet](DATA.md)
describes the archive. The [technical guide](TECHNICAL.md) explains the equations and assumptions.

| Output | What it means | What can go wrong |
|---|---|---|
| Daily bulletin | Relative rank of a 1 km square on a displayed date | A long-running fire creates many labels. Clouds, brief fires and sparse weather observations hide hazards. |
| Fire footprint | Cells reached from a reported location under assumed conditions | The fire can cross the sheet boundary. The model misses local gusts and fuel breaks. |
| Wind overlay | Fraction of 24 wind scenarios reaching a cell | It omits embers and has no calibrated confidence level. |
| Line and unit assignments | Proposed jobs under the stated capacities and movement costs | Routes, delays, supplies and crew availability may differ in the field. |
| Plain-language briefing | A rendering of the computed order | A correct number can appear beside the wrong unit or action. Read the structured order first. |

## Regional risk model

**Target and fit.** A positive means that the satellite archive contains a retained vegetation-fire
detection in a square on that date. The [main classifier](../scripts/build_risk_model.py) is
LightGBM with 300 boosting rounds, learning rate 0.05 and up to 15 leaves per tree. Its 29 inputs
include 13 weather and seasonal variables, 12 terrain and land-use measures, two prior-year fire
features and two recent detection counts. The stored classifier uses all eight archive years.
A separate model without recent detections supports the historical new-fire comparison.

Training retains positive cases and samples negatives. The evaluation adjusts the resulting
probabilities for the retained fraction. A raw classifier score is unsuitable for interpreting
absolute risk. Six [portable models](RISK_PORTABLE.md) use subsets of seven common inputs. Selection
depends on available columns, with fixed monotonic directions for the weather and moisture inputs.

**How well does it rank?** Each test year from 2020 to 2024 used a model fitted to earlier years.
There were 879 positive cases among 2,570,976 square-days, about one in 2,925. Average precision
summarises how many high-ranked examples are true detections as the threshold varies. The last
column asks what share of all positive examples fell in the highest-scoring 5% of square-days.

| Historical comparison | ROC AUC | Average precision | Share in top 5% |
|---|---:|---:|---:|
| Full model | 0.869 | 2.09% | 53% |
| Without recent detections | 0.817 | 0.18% | 31% |
| Logistic regression | 0.809 | 3.78% | 38% |
| Last-seen rule | 0.682 | 4.39% | 40% |
| Portable model with seven inputs | 0.778 | 0.12% | 25% |

The [validation tables](RISK_MODEL.md) show stronger average precision for the last-seen rule
than the full model. The full model finds more positive examples when 5% of the list can be
reviewed. Holding out 12 km blocks as well as years lowers its ROC AUC to 0.843. The team added
recent detections after an early look at the scores. That choice can make these estimates
optimistic. The test used recorded weather, including daily extremes that a real morning
forecast must estimate.

**Calibration.** In the 0.8–1.2% band the model averaged 0.96% and 25 of 2,857 square-days had
a detection (0.88%). A logistic adjustment increased pooled log loss from 0.0025554 to 0.0030784
and was rejected. Ordering ties in the last-seen rule by model score raised pooled average
precision to 4.765%. This [retrospective experiment](../data/results/calibration.json) used
previously examined evaluation years. It remains separate from the bulletin.

**What the desk actually displays.** The [bulletin](../fireline/bulletin.py) ranks scores across
the available dates. It shows the top square in each of ten distinct 5 km blocks per day.
Both recent detection counts are fixed to zero. That assumption differs from the full historical
test and from training a separate model without those features. A highlighted input helps explain
a model score and cannot identify the cause of a fire.

The validated season was 31 January through 30 April. Other months, a new region or a changed
satellite feed require new evaluation. Check the weather timestamp and displayed dates.
If the cache cannot cover today, the desk can show 29–30 April 2024 as an explicitly dated,
in-sample replay. No live-forecast accuracy has been measured here.

## Fire simulator and planner

The spread model uses assumed fuel characteristics and wind, slope and moisture relationships.
The planner solves a graph cut followed by approximate assignment and re-planning. Neither
component learns tactics from incident outcomes. The [test protocol](TEST_PROTOCOL.md) records
which settings and model files stay fixed for external evaluation.

| Check | Result | Interpretation |
|---|---|---|
| [VIIRS movement](../data/results/evidence.json), 393 usable pairs | Median simulated displacement 550 m, observed 896 m. At the 90th percentile, 1,024 m and 2,489 m. | The simulator can substantially understate faster movement. Two detections do not reveal the whole perimeter. |
| [Next-step ignition](TRANSITIONS.md), 11,700 transitions | Spread AP 0.456, fuel-only AP 0.323. Tying rates at moisture extinction gives 0.440. | This measures ranking on complete synthetic transitions. Missing moisture excluded 300 distinct cases. |
| [Reference scorecard](../data/results/evidence.json), 400 cases | Minimum cut 5.12 ha and 6.4 actions, greedy line 5.14 ha and 21.9 actions. | The paired area interval includes zero. The clearer advantage is fewer actions. |
| [District test](../data/results/district.json), 20 sites | At expected spread, minimum cut averaged 7.21 ha and greedy line 6.60 ha. Both contained all 100 cases. At double spread they contained 95 and 80 respectively. | Performance changes with terrain and spread assumptions. Each response knew the simulated rate. |
| [Checked opening orders](ROBUST.md), 400 doubled-rate cases | 392 contained with either approach. Mean saving 1.98 ha, 95% interval −0.34 to +5.81 ha. | Testing a stronger first line can help individual cases. The comparison does not establish a general area benefit. |
| [Station placement](RISK_LINK.md), 340 paired scenarios | Risk-weighted siting averaged 3.4 ha burned, against 3.2 ha with uniform fuel weighting. | The regional ranking has not shown an advantage over the simpler siting rule. |

Containment allows up to 20 further reachable cells. The maximum simulated duration for the
public terrain comparisons is 16 hours. An uncontained fire may keep spreading after the last
reported frame. A 100 m cell can hide barriers, shelter, a narrow road or a settlement. One
2021 land-cover map stands in for every year. Road class does not establish present access.

## Human review and monitoring

1. Verify the incident location, source time, wind, weather age and actual units before interpreting
   a run. A satellite point alone cannot confirm an ignition. A missing point cannot establish
   that there is no fire.
2. Review infeasible jobs, any failed spread check and discrepancies between the fixed first
   order and the re-planned playback. A successful check covers only its tested rates and ember
   draw. Treat pull-back times as simulation outputs requiring independent field assessment.
3. Read the structured assignments alongside any translation. In the [40-state wording test](../data/results/evidence.json)
   the hosted English version passed the number check 40 times and Tamil 39 times. The check
   measures numeric support, leaving meaning, omissions and translation quality unverified.
4. Before expanding use, repeat the time and location holdouts, compare calibration by season,
   and validate spread, local travel times and access against independent field records. Separate
   new evaluation data from fitting and record any version change.

Run `python scripts/freeze_models.py` to check the stored artefacts. The [reproduction record](../data/results/reproduce.json)
identifies the public scorecard calculations. The [disclosure](DISCLOSURE.md) covers the optional
language models, hosted services and tools.
