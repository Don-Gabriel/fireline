# Round 1 brief

Fireline used the organisers’ [reference terrain, weather and six units](ORGANISERS_TEST.md).
Both Fireline and nearest flame reached 1 ha and 100 minutes to containment.
Fireline travelled 3.00 km against 18.75 km. The 400-fire benchmark below uses separate public data.

Ooty Hacks 2026 · Mission 01 · Volente Dynamics · OTY167
[Results](../data/results) · [Methods](TECHNICAL.md) · [Slides](deck/Fireline.pdf) · [Captioned film](demo/Fireline-4K.mp4)

## In 50 words

Fireline used the organisers’ terrain, weather and six units to simulate a wildfire. Across 400 separate Nilgiris simulations, it matched greedy line’s mean burned area to one decimal place with 71% fewer actions and 57% less travel. Offline English and Tamil phone orders flag timing conflicts for duty officer review.

## In 150 words

On the organisers’ reference grid, Fireline contained the simulated fire in 100 minutes at one hectare. Nearest flame matched that result. Fireline’s units travelled 3.00 kilometres against 18.75. On 11,700 historical transitions, frozen physics ranked next-step ignition with average precision of 0.456 against 0.323 for fuel density.

Fireline helps a duty officer practise responding to a wildfire. It forecasts spread, finds a containment line, assigns crews and revises orders after wind changes or delays. English and Tamil phone pages flag timing conflicts for review.

Across 400 Nilgiris simulations, Fireline averaged 5.12 hectares burned against 5.14 for greedy line, with 71% fewer actions, 57% less travel and containment 24 minutes earlier. Greedy line burned less on additional sites at normal spread. Under partial sensor loss, Blackout edge reduced mean area by 0.96 hectares in 360 simulations. Neither method stopped those fires within eight hours. Blind scores and field validation remain open.

## Live comparison

Show [the trial](TRIALS.md) after opening the wind-shift ZIP in Blackout. Two maps compare identical ignitions, crew constraints and weather. Across 360 wind shifts with partial sensor loss, Blackout edge reduced mean area by 0.96 ha. In a separate experiment, adding terrain reduced mean area by 1.81 ha versus Blackout edge on the same 360 new cases. Full containment remained unresolved by eight hours. [One-page brief](Live-Trial.pdf)

## Verify the results

- [Core benchmarks](REPRODUCE.md) include the test conditions, fixed seeds and the commands to compare against published results.
- [Blackout](BLACKOUT.md) separates CAL01 development from the two blind submissions. The [time and sensor checks](../tests/test_blackout.py) run without participant data.
- [Response trials](TRIALS.md#reproduce-or-audit) include the two public scenario logs. Running `python -m pytest tests/test_trial_report.py -q` recalculates the comparisons without the private ZIP. [The original protocol](TRIAL_PROTOCOL.md) defines the planned tests.

## By criterion

### The AI/ML model

- **Fire-risk model.** Gradient-boosted trees (LightGBM), 29 features from weather, terrain, land
  cover and satellite fire records. It gives the chance of a detected fire in each 1 km square on each
  day across 79 by 72 km.
- **Retrospective validation.** Training used earlier years. Testing used the target day's recorded
  weather on 2,570,976 square-days from 2020 to 2024, including 879 with fire. ROC AUC was 0.869
  and fell to 0.843 when whole blocks of the map were also held out. Live accuracy is unknown.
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
  minimum cut, found in 8.3 ms on average on this machine, so it can be re-solved every 30 minutes and on every wind
  change.
- **A checked briefing.** We reject drafts containing unsupported numeric tokens. Reviewers still have to verify meaning, omissions and translation.
- Where: [fireline/mincut.py](../fireline/mincut.py), [fireline/policies.py](../fireline/policies.py),
  [fireline/briefing.py](../fireline/briefing.py).

### Technical complexity

- Arrival-time fire simulator: Rothermel wind and slope factors, Anderson's ellipse, canopy wind
  sheltering, ember spotting. A fire can cross several cells in one step.
- Units with speed, capacity and cooldown; a forecast solved as a shortest-path problem; an exact
  graph cut; paired experiments with bootstrap intervals; a data-quality pipeline with a
  fault-injection test; a local API and a web interface that run with no connection.
- The [automated tests](../tests) run on every push to main. A 16-hour fire with the planner runs in 0.26 s.
- Where: [fireline/](../fireline), [tests/](../tests), plan sections 4, 5, 8 and 9.

### Research

- The spread model follows the structure of published models (Rothermel's 1972 surface-fire model,
  Anderson's 1983 ellipse as used by FARSITE), taken from the level-set wildfire documentation. The
  plan says which parts are from the literature and which are ours; sources are in its section 14.
- We tested our own ideas and kept the negative results: the wind ensemble did not help, the risk map
  does not site a station better than a central point, one fitted spread rate does not hold across
  years, and the small fine-tuned model was judged worse than its base.
- We measured how far the planner is from the best possible. A floor that no plan can beat averages
  2.9 ha a fire; ours burns 5.1, so at most 2.2 ha a fire is left to gain, and on 162 of 400 fires
  ours is at the floor. On 199 small cases a search proved the best plan: ours as shipped is 0.66 of a
  cell above it, greedy line 0.07.
- We measured coordination instead of asserting it: the reactive baselines send units to the same
  cell 13 to 16 times a fire, ours never; ours saves 20.5 ha per action against 6.0 for greedy line; and
  ours leaves units idle more than greedy line does, which we report.
- Where: [FIRELINE_PLAN.md](FIRELINE_PLAN.md) (each statement is marked fact, inference or
  assumption), sections 15b, 15g, 15i, 15v and 15w.

### Relevance to the problem statement

- The stated grid (64 × 64, 100 m, 10-minute step), limited units with movement, capacity and
  cooldown, and a core that runs without internet.
- Baseline against optimised response under identical starting conditions, on the four measures the
  statement names. On the 80 worst-day fires:

<!-- table: worst_days -->
| | Nearest flame | Minimum cut (ours) | Change |
|---|---|---|---|
| Area burned | 12.2 ha | **5.8 ha** | 52 % less |
| Firefighting actions | 11.3 | **7.5** | 34 % fewer |
| Distance travelled by units | 17.0 km | **11.3 km** | 33 % less |
| Time to containment | 199 min | **125 min** | 74 min sooner |
<!-- /table -->

- Adaptability: an unannounced 90° wind turn costs the planner 0.5 ha, a withdrawn crew 0.2 ha, and
  every fire is still contained.
- Against the strongest of four baselines (greedy line: line built ahead of the fire one cell at a
  time, no joint plan), we averaged 5.12 ha against 5.14 over 400 simulations. The 95% interval
  for the area saving spans −0.20 to +0.24 ha. We used 6.4 against 21.9 actions and reached
  containment in 152 against 176 minutes. Greedy line burned less at three of four sites.

<!-- table: against_greedy -->
| Condition | Area: greedy line, ours | Difference, 95 % interval | Actions | Minutes to containment | Distance, km |
|---|---|---|---|---|---|
| A dry afternoon | 3.2, 3.1 | 0.1 (−0.1 to 0.4) | 17.2, **3.7** | 131, **101** | 18.6, **6.2** |
| One of the worst days on record | 5.9, 5.8 | 0.1 (−0.5 to 0.6) | 20.5, **7.5** | 143, **125** | 20.3, **11.3** |
| A dry afternoon, second fire after four hours | 4.4, 4.3 | 0.1 (−0.2 to 0.5) | 30.6, **5.4** | 318, **281** | 38.8, **10.1** |
| A worst day, wind turns 90° after two hours | 6.1, 6.4 | −0.3 (−0.9 to 0.3) | 20.7, **7.8** | 144, **126** | 20.3, **11.3** |
| A worst day, a crew is withdrawn after two hours | 6.0, 6.0 | 0.0 (−0.5 to 0.7) | 20.4, **7.6** | 147, **127** | 19.6, **11.2** |
<!-- /table -->

- Ground crews drive along the mapped roads and walk elsewhere; every response gets the same roads.
  Adding roads on 20 December lowered every figure and removed an area lead over greedy line that we
  had reported on quiet days. The figures here are the ones with roads.
- Where: `scripts/scorecard.py`, `scripts/reproduce.py` (re-makes every run), `fireline/policies.py`,
  the evidence page of the interface.

### Dataset

- The [supplied reference data](ORGANISERS_TEST.md) include terrain, weather and six units.
  We removed duplicate records, converted mixed units and kept the capacity and cooldown rules.
  On [11,700 complete historical transitions](TRANSITIONS.md), next-step average precision
  reached 0.456 against 0.323 for fuel density. These are ranking scores.
- The separate four-site benchmark uses public data including Copernicus DEM,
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
- On the worst recorded days it holds a fire to 5.8 ha that would burn 157 ha left alone.
- Where: `.\run.bat` on Windows or `./run.sh` on Linux and macOS (the first run installs what it needs),
  then http://localhost:8000.

## Bonus mission · The Blackout

[The offline replay](BLACKOUT.md) reconstructs active and cumulative fire probability, predicts new spread over 30 and 60 minutes and coordinates six units under resource constraints. It filters by packet arrival before handling missing, late and contradictory observations. Across four later CAL01 checkpoints, tracking the fire edge raised 30-minute average precision from 0.234 to 0.357. The wind-only baseline scored 0.237. With all reports delayed another 30 minutes, Fireline scored 0.351. These are development results. We exported 40,960 predictions and 60 unit decisions for BLIND01 and BLIND02. Their accuracy remains unknown.

## Use of Adaption

| Use | Result |
|---|---|
| Hosted inference inside the product (Gemma 31B) | Briefings in English and Tamil; 40 of 40 and 39 of 40 pass the number check |
| Teacher data set | 1,200 briefings written by the hosted model, all 1,200 passed the check |
| AutoScientist fine-tune of Qwen3.5 2B | Finished in 56 minutes. The platform's judge preferred the tuned model in 20 % of 200 held-out comparisons, so it is not used |
| Adaptive Data on 2,513 briefings | Completed. The interim score on 100 samples fell from 7.0 to 6.5. We kept the originals |

[Costs and decisions](ADAPTION.md) · [Local model experiment](STUDENT_EVAL.md)

## What we do not claim

- That our plan is the best possible. On the 400 reference simulations we know only that nothing can beat it by more than
  2.2 ha a fire on average; on small cases solved exactly it is 0.66 of a cell above the best plan.
- The fires are simulated. The spread rate is the right scale against 393 real fires (0.4 to 1.8 times
  the observed distance, depending on the year) and is not fitted to them.
- That the planner burns less than every baseline. The comparison with greedy line varies by
  site and condition. The clearest gains are in actions, travel and time to containment.
- That containment ensures crew safety. At double the spread rate the planner recorded 65 simulated
  ground exposure events in 41 of 400 runs. [Before and after](ENGINEERING_LOG.md#doubled-spread)
- That the road speeds are right. They are assumptions (10, 20 and 30 km/h by class of road).
- The planner does not foresee a wind change; it re-plans after one.
- The organisers supplied a [bonus reference grid](ORGANISERS_TEST.md). The original freeze holds. There are no matching main challenge labels or blind scores.

## Two-minute demo

1. Show the dates and ranked areas under **Daily bulletin**. Point out the replay label when offline.
2. Select **Plan an incident**, mark a point near Masinagudi, compare forecast horizons, then open the incident. Show a crew’s phone order in both languages.
3. Record a wind change at minute 80. Show the changed assignments, close the exercise and open its report.
4. Open **Compare three responses**, then **The evidence**. Compare the work required on four reference sites and the area trade-off at 20 additional locations.
