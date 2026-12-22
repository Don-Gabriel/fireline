# Fireline judge rehearsal

[Present the 17-slide PDF](deck/Fireline.pdf) · [Open the desk guide](USER_GUIDE.md) · [Read the test protocol](TEST_PROTOCOL.md)

## One-minute live comparison

Load the wind-shift ZIP in **Blackout**. In **Live trial** select **Blackout edge** for the submitted method. Use **Masinagudi · 3107 · 1× · 90° · Partial**, press **Run trial** and check **CAL01 model**. A practice label means the fitted model is missing.

> The wind turns and a drone drops out. At hour three, gold marks where each forecast expects fire next. Same terrain, same six units. At hour eight, Blackout edge cuts the area from 245 to 243 hectares.
>
> Change just the seed. Now it rises from 218 to 238. Better ranking can still misplace crews. Across 360 partial outages we gained about one hectare on average. Neither method stopped these fires by hour eight.

The two examples illustrate a win and a loss. [All cases and uncertainty intervals](TRIALS.md) provide the estimate. **Terrain + edge** is a separate experiment. Its 100 versus 93 ha result on seed 3200 belongs to that experiment alone.

## A four-minute practice pitch

The organisers’ speaking limit is unconfirmed. This practice version targets a five-minute slot with one minute spare. The clock is a pacing guide. Two local speech timing checks fit this slot. A live team rehearsal and the speaking limit remain unconfirmed. Keep the one-minute comparison separate if time is short.

| Elapsed | Slide | What to say |
|---|---|---|
| 0:00–0:12 | 1 | A duty officer hears about smoke near Coonoor. Where can a crew finish a fire line before the fire reaches it? |
| 0:12–0:27 | 2 | In historical tests, the model’s top five percent captured 53 percent of fire cell-days. The daily bulletin uses different inputs and still needs validation. |
| 0:27–0:41 | 3 | Here is one simulated incident. The star marks the report east of Hubbtahala. Four crews and a helicopter have an hour before they can leave. |
| 0:41–0:54 | 4 | The simulator moves the fire every ten minutes using terrain, vegetation, moisture and wind. We estimate when it could reach each cell. |
| 0:54–1:12 | 5 | A crew needs time to get there and work. We exclude cells it cannot finish in time, then find a low-cost barrier across the remaining paths. We check the schedule again. |
| 1:12–1:28 | 6 | An hour in, the wind turns. Twenty minutes later Coonoor reports a delay. Look at the new order. Coonoor now has two cells instead of five. |
| 1:28–1:43 | 7 | Here the simulation puts fire beside a proposed task by the start time. The phone flags it for review in both languages and hides navigation. |
| 1:43–1:56 | 8 | The replay ends at seven hectares. The initial forecast was twelve, but the weather changed. How can we isolate the planner’s contribution? |
| 1:56–2:10 | 9 | We replayed 400 fires across four Nilgiris sites. Only the response changed within each pair. |
| 2:10–2:27 | 10 | On 80 worst-day simulations, Fireline burned 52 percent less area than sending each unit to the nearest flame. That is the easier comparison. |
| 2:27–2:49 | 11 | Our strongest alternative builds line ahead of the fire. Over all 400 scenarios, it held a similar area. Fireline used 71 percent fewer actions, travelled 57 percent less and reached containment 24 minutes earlier on average. |
| 2:49–3:02 | 12 | Both line planners avoided duplicate targets. Fireline used fewer total unit-minutes but left a larger share of that time idle. |
| 3:02–3:16 | 13 | The cut is exact for its cost. The whole response is approximate. On small cases greedy line came closer to the minimum burn but did more work. |
| 3:16–3:33 | 14 | Across 393 real fires, the simulator underestimated median spread overall and overestimated it in the held-out years. |
| 3:33–3:43 | 15 | On the supplied grid, both plans held one hectare. Fireline travelled three kilometres against nearly nineteen. |
| 3:43–3:53 | 16 | Among the top hundred cells, 41 burned next against 16 previously. Blind scores are pending. |
| 3:53–4:00 | 17 | Similar area, fewer actions. Turn the wind and watch the orders change. |

### How to practise

1. **First run.** Use only the PDF. Point to the star on slide 3, Coonoor on slide 6 and the actions row on slide 11. Record elapsed time at slides 5, 9, 13 and 16.
2. **Second run.** Ask a teammate to interrupt with questions 1, 14, 23, 29 and 38. Answer in three sentences, then open the linked file if they want detail. Time questions separately if the event has a separate question period.
3. **Short slot.** Use slides 1, 3, 6, 10, 11, 14, 16 and 17 for a two-minute version. Keep both comparison groups and the distinction between development and blind results. When the actual time limit arrives, repeat the talk twice within that limit with one minute to spare.
4. **Live handoff.** In **Compare three responses**, keep the fire number and resources fixed. Run once, change the wind turn to two hours and run again. For greedy line, use slide 11 or [the scorecard](../data/results/evidence.json). The three-way screen compares no intervention, nearest flame and Fireline.
5. **If the demo stalls.** Use the local [crew assignments](deck/assets/units.png), [order changes](deck/assets/changes.png) and [report](deck/assets/report.png). Describe the captured exercise as a replay. Keep a copy of this folder and the PDF with the presenter.

| Attempt | Slot | Elapsed | Time left | What to shorten |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |

### Blackout demonstration

Load the original ZIP in **Blackout**. Choose **CAL01 → 9 h → New in 30 min**. The 41 hits are out of 100 highest-ranked cells in a grid with 226 new cells. Show the denominator. Across all four later checkpoints the counts were 189 of 400, up from 141. We used CAL01 to choose the model. Switch to BLIND01 to show how the comparison disappears when labels are unavailable.

If asked why the edge moves, explain that a hot reading is evidence about where the fire was when measured. Nearby readings refine local estimates of where the edge is now. We compare each report to wind at measurement time and downweight delays and conflicts. If heat reports stop, the previous model takes over. With no heat or weather at all, 30-minute average precision falls to 0.086.

### Replay details

Open **Guided demo** for the three orders in the talk. This local exercise used the example roster and an isolated incident record. The point was 11.36° N, 76.77° E, with the planning screen’s dry day, seed 5, very dry fuel, wind from the east at 8 m/s and a 60-minute dispatch delay. The units were Coonoor, Ooty 1, Ooty 2, Helicopter 1 and Kotagiri. At minute 60 the wind changed to 6 m/s from the south. At minute 80 the Coonoor crew reported a 30-minute delay. The operator closed the exercise at minute 400. The printed clock times depend on when the exercise starts.

## Forty judge questions

### The data and the test

#### 1. Did you train on the organisers’ data?

The main models were frozen before release and remain unchanged. The bonus brief explicitly permits CAL01 development, so we fitted a separate estimator there. Neither blind scenario was used for fitting or selection. See [The Blackout](BLACKOUT.md).

Open [TEST_PROTOCOL.md](TEST_PROTOCOL.md).

#### 2. How can we verify that you froze the model?

The manifest records model file hashes, simulator settings, planner settings and unit assumptions. Compare it with the tag `frozen-before-organisers-data-4` and run `python scripts/freeze_models.py`. A matching freeze checks those recorded items, while other code changes still need review.

Open [FROZEN.json](../data/model/FROZEN.json).

#### 3. Which observations are real?

The terrain, roads, land cover, recorded weather and historical satellite detections come from public sources. The example roster, resource rules and simulated fire starts are modelling choices. Every comparison of firefighting strategies reports simulated outcomes.

Open [DISTRICT_DATA.md](DISTRICT_DATA.md) and [DISCLOSURE.md](DISCLOSURE.md).

#### 4. What did the data checks actually find?

The pipeline removed 33 low-confidence MODIS detections and 379 low-confidence VIIRS detections. The four public weather tables passed the checks. We also planted faults in a copy and compared the repaired values against the original.

Open [DATA_QUALITY.md](DATA_QUALITY.md).

#### 5. What happens to duplicates, gaps and mixed units?

The importer normalises supported units and timestamps, checks ranges and logs repairs or rejected values. The mock test included duplicate rows, two wind units and a missing hour. A clean-looking table alone cannot confirm that an unfamiliar source has the intended meaning.

Open [REHEARSAL.md](REHEARSAL.md) and [ingest.py](../fireline/ingest.py).

#### 6. What if the official dataset lacks your 29 model inputs?

We trained portable alternatives on subsets of seven common inputs. A fixed selection rule uses the available columns, and the test report identifies which models can run. Unavailable measurements stay unavailable.

Open [RISK_PORTABLE.md](RISK_PORTABLE.md) and [portable.py](../fireline/portable.py).

#### 7. Can judges reproduce the results?

Run `python scripts/reproduce.py` to regenerate the public experiments using the project environment. The reproduction record lists the commands, version information and result digests without timing columns. Coordination and the optimality check also have separate scripts with a `--check` option.

Open [reproduce.json](../data/results/reproduce.json) and [reproduce.py](../scripts/reproduce.py).

#### 8. What does successful ingestion of a mock dataset prove?

It shows that the selected formats and deliberately planted faults can pass through to a report. It cannot establish compatibility with unseen files or the quality of predictions on them. We will inspect the actual schema, document the mapping and evaluate without fitting.

Open [REHEARSAL.md](REHEARSAL.md) and [evaluate_on_organisers.py](../scripts/evaluate_on_organisers.py).

### Risk and the bulletin

#### 9. Who would use the system, and what decision changes?

A range duty officer can compare responses to a reported fire and assign specific tasks to available units. A crew leader can read the current task and warnings on a phone. A planner can later review the report and compare where to station resources.

Open [USER_GUIDE.md](USER_GUIDE.md).

#### 10. What does the risk model predict?

The target is a satellite fire detection in a one-kilometre square on a dry-season day. Detections can include continuing fires and omit short, small or cloud-obscured ones. A newly detected cell therefore cannot establish a new ignition.

Open [RISK_MODEL.md](RISK_MODEL.md).

#### 11. Is the daily bulletin as accurate as the historical model?

We have no equivalent prospective score for the bulletin. The historical test used recent detections, while the bulletin sets those inputs to zero and uses forecast weather when available. The bulletin labels its historical replay when the saved weather cannot cover today.

Open [RISK_MODEL.md](RISK_MODEL.md) and [bulletin.py](../fireline/bulletin.py).

#### 12. How did you avoid training on the future?

For each test year from 2020 to 2024 the model trained on earlier years only. Historical features use information available before the target day, while test weather comes from observations. We added recent detections after examining early results, so this is a retrospective development test.

Open [RISK_MODEL.md](RISK_MODEL.md) and [risk.py](../fireline/risk.py).

#### 13. What if the location is unfamiliar?

Holding out years and entire 12 km blocks lowered the retrospective model’s ROC AUC from 0.869 to 0.843. Adjacent blocks may still share information through nearby detections. Moving to a different region would need separate validation.

Open [RISK_MODEL.md](RISK_MODEL.md).

#### 14. Does the risk model beat simply following yesterday’s fires?

At the top 5% of ranked cell-days, the model captured 53% of fire cell-days against 40% for persistence. Persistence won on average precision, 4.39% versus 2.09%. An experimental combination reached 4.77% on the pooled test, but we kept it separate from deployed scores.

Open [RISK_MODEL.md](RISK_MODEL.md) and [calibration.json](../data/results/calibration.json).

#### 15. How well calibrated are the probabilities?

The model predicted about 815 fire cell-days across the test years and 879 occurred. A correction estimated on 2018 and 2019 raised the total to about 3,317 and worsened log loss from 0.00256 to 0.00308. We kept the original probabilities and report the unsuccessful experiment.

Open [calibration.json](../data/results/calibration.json) and [calibration.py](../scripts/calibration.py).

#### 16. Would you move the crews based on the risk map?

In 340 paired simulations, a risk-based station averaged 3.4 hectares burned against 4.7 at the built-up location. A station treating fuel locations equally did slightly better at 3.2 hectares. The ranking alone cannot establish where a real station belongs.

Open [RISK_LINK.md](RISK_LINK.md).

### Simulation and planning

#### 17. How does the simulator meet the mission specification?

A 64 by 64 grid with 100-metre cells covers a square 6.4 kilometres across. Each step lasts ten minutes, and the engine records when each cell ignites. Unit moves and actions occur before the fire advances for that step.

Open [config.py](../fireline/config.py) and [env.py](../fireline/env.py).

#### 18. Is this a full Rothermel model?

We use Rothermel wind, slope and moisture relationships and Anderson’s ellipse for direction. The base rate uses assumed fuel properties in place of measured fuel beds. That simplification and the ember rules need field validation.

Open [physics.py](../fireline/physics.py) and [config.py](../fireline/config.py).

#### 19. How realistic is spread against actual fires?

Across 393 fires with weather, the median detection distance was 896 metres from satellite records and 550 metres in simulation. On held-out years the direction reversed, with 376 metres observed and 571 simulated. Nearby unrelated fires, coarse weather and unknown suppression limit the comparison.

Open [growth.py](../fireline/growth.py) and [evidence.json](../data/results/evidence.json).

#### 20. How is a line chosen?

We estimate how soon fire and units can reach each cell. A minimum cut selects a barrier from reachable cells and eligible weak edges, balancing the value exposed against the work. A separate scheduler assigns jobs and tries a wider barrier if the first one would finish late.

Open [mincut.py](../fireline/mincut.py).

#### 21. Why use a graph cut instead of reinforcement learning?

A graph expresses the paths the fire could take and lets us inspect each proposed barrier. We can solve that particular cost directly without learning a policy from assumed fire and crew behaviour. Reinforcement learning remains an alternative for later decisions once the environment is better validated.

Open [mincut.py](../fireline/mincut.py) and [forecast.py](../fireline/forecast.py).

#### 22. What does one action cost?

An action treats one cell by building line or attacking a burning edge. The default objective adds a penalty of two ordinary cell-value units per action. This is a configurable modelling choice, so the sensitivity experiment reports how lower penalties change work and area.

Open [mincut.py](../fireline/mincut.py) and [gap.json](../data/results/gap.json).

#### 23. Can you prove the plan is optimal?

Only the current graph cut is exact for its stated costs. On 199 solved small instances out of 200, Fireline averaged 0.66 cells above the least possible burn and greedy line averaged 0.07. The restricted search allowed one or two crews with steady wind and excluded helicopters and spotting.

Open [gap.json](../data/results/gap.json) and [exact.py](../fireline/exact.py).

#### 24. How much improvement is still possible on full maps?

Some cells burn before any unit can change the outcome. Across 400 simulations this lower bound averaged 2.90 hectares and Fireline averaged 5.12. The difference of 2.22 hectares bounds potential improvement from above, and the bound may be unattainable.

Open [bound.py](../fireline/bound.py) and [gap.json](../data/results/gap.json).

### Crews and changing conditions

#### 25. Where is the multi-agent coordination?

Each ground crew and helicopter has its own position, travel speed, capacity and cooldown. A central planner divides work between these simulated units and updates their queues as conditions change. The incident roster prevents a unit committed to one open incident from being booked on another.

Open [env.py](../fireline/env.py) and [incidents.py](../fireline/incidents.py).

#### 26. How do roads and equipment affect travel?

The public terrain model gives crews a walking speed of 1.8 km/h and assumed road speeds of 10, 20 or 30 km/h by class. The helicopter takes a direct route and has its own refill cycle. All responses use the same movement assumptions within a case, and actual road access still needs verification.

Open [env.py](../fireline/env.py) and [USER_GUIDE.md](USER_GUIDE.md).

#### 27. What happens when the wind turns or a unit drops out?

The planner updates its assignments using the current state once it learns of the change. Turning the wind 90 degrees after two hours added 0.54 hectares on average across 80 paired worst-day simulations, with an interval spanning zero. Removing a ground crew at that time added 0.16 hectares on average in a separate test.

Open [evidence.json](../data/results/evidence.json) and [scenarios.py](../fireline/scenarios.py).

#### 28. Can you guarantee a crew’s route stays clear?

No, the desk estimates exposure on the original approach route and cannot certify a safe exit. The exercise on slide 7 warns that an unopposed fire could reach a task cell or its neighbour by the time work starts. The proposed order requires review, and the navigation link is hidden. The prototype leaves the decision with the officer and needs professional field review.

Open [test_pullback.py](../tests/test_pullback.py) and [order-en.png](deck/assets/order-en.png).

#### 29. What happens if fire spreads twice as fast?

With the actual doubled rate available for planning, Fireline recorded 65 simulated ground exposures in 41 of 400 runs. Greedy line recorded 118 in 60. Containment cannot establish safe access. A fixed-order replay also tests doubled spread and can offer a different line for review. In the separate 400-case doubled-rate experiment it found an alternative in 183 cases, and both tested policies contained 392 fires. The mean area gain of 1.98 hectares had a 95% interval from −0.34 to 5.81, so improvement remains uncertain.

Open [ROBUST.md](ROBUST.md) and [robust.json](../data/results/robust.json).

#### 30. Why does the system leave so many units idle?

A unit is idle when free but neither travelling nor acting. Across the 400 cases, Fireline used 456 total unit-minutes per case against 574.7 for greedy line, while idle shares were 66.1% and 20.3%. This leaves room to investigate whether available units could improve outcomes elsewhere.

Open [coordination.py](../fireline/coordination.py) and [coordination.json](../data/results/coordination.json).

#### 31. How do you count duplicate work?

A duplicate means two available units are told to treat the same target cell in the same simulation step. Nearest flame produced at least one duplicate in 345 of 400 cases, while greedy line and Fireline produced none. This is a measure of order overlap and cannot establish field efficiency by itself.

Open [coordination.json](../data/results/coordination.json) and [coordination.py](../fireline/coordination.py).

#### 32. What does contained mean?

The simulator tests how many unburned cells remain reachable under the driest conditions seen so far. Containment begins when that count falls to 20 or fewer, and a later breach resets the clock. This is a benchmark convention and does not mean every flame is out.

Open [env.py](../fireline/env.py).

### Evaluation and deployment

#### 33. Is nearest flame too weak a baseline?

It is a simple comparison, so we also tested head attack, protect values and greedy line. In 80 worst-day simulations Fireline averaged 5.8 hectares against 12.2 for nearest flame, a 52% reduction using unrounded means. Greedy line was the strongest of the four alternatives on pooled area, and all baselines are our implementations.

Open [policies.py](../fireline/policies.py) and [evidence.json](../data/results/evidence.json).

#### 34. What do you gain against greedy line?

Across 400 paired simulations the mean burn was 5.12 hectares with Fireline and 5.14 with greedy line. Fireline averaged 6.4 actions against 21.9 and travelled 10.0 kilometres against 23.5. Mean containment was 152 minutes against 176, about 24 minutes earlier. Greedy line burned less at three of four sites. Fireline burned less on 90 individual cases, tied on 195 and burned more on 115. Our strongest claim is the reduction in work.

Open [evidence.json](../data/results/evidence.json).

#### 35. Do those effects hold on other sites?

We ran 20 more locations under five conditions at three spread rates, for 300 paired cases. At the default rate, greedy line averaged 6.60 hectares against Fireline’s 7.21, while Fireline used 8.18 actions against 23.06. At double speed Fireline contained 95 of 100 cases against 80 for greedy line, so the ranking depends on the metric.

Open [district.json](../data/results/district.json) and [district_benchmark.py](../scripts/district_benchmark.py).

#### 36. How confident are you in the differences?

We resample paired case differences to estimate intervals for the mean. On the original 400 cases the 95% interval for greedy line minus Fireline burned area spans −0.20 to 0.24 hectares, which includes zero. Shared sites and repeated fires limit independence and could make those intervals too narrow.

Open [build_evidence.py](../scripts/build_evidence.py) and [evidence.json](../data/results/evidence.json).

#### 37. Does the product run offline?

After setup the core simulation, incident record and standard orders work locally. A loaded crew page remains readable without signal, while updates need a connection to the desk. Fresh weather, new satellite data and hosted language rewrites require connectivity.

Open [USER_GUIDE.md](USER_GUIDE.md) and [fieldpage.py](../fireline/fieldpage.py).

#### 38. What does the language model contribute?

A hosted model can rewrite a briefing from facts the planner has already computed. A check rejects unsupported numbers, but correct numbers alone cannot guarantee the wording is sound. Local templates remain available, and the Tamil crew page needs review by a fluent speaker.

Open [copilot.py](../fireline/copilot.py) and [briefing.py](../fireline/briefing.py).

#### 39. Why did you leave the fine-tuned model out?

The platform judge preferred the tuned model in only 20% of 200 held-out comparisons. We kept the result and excluded that model from the product. Checking numeric consistency and evaluating readability are separate tasks.

Open [README.md](../README.md) and [finetune_briefing_model.py](../scripts/finetune_briefing_model.py).

#### 40. What would you do with another month?

Test whether a crew can finish before the fire arrives using independent fire perimeters, measured fuels and actual travel records. Both dispatch changes we tried on simulated fires worsened the average area reached. I would test any replacement on fresh cases with the same fleet and a decision rule set in advance. Ask duty officers and Tamil-speaking crew leaders to review exercise orders, warnings and handoffs before any field trial.

Open [TEST_PROTOCOL.md](TEST_PROTOCOL.md) and [USER_GUIDE.md](USER_GUIDE.md).

## Rebuild and check the deck

The PDF works without the application or a network connection. Its editable sources are in [deck.json](deck/deck.json), [deck.css](deck/deck.css) and the [slide fragments](deck/slides). The [renderer](../scripts/render_deck.py) checks displayed figures against the local results and tests the print layout in headless Chromium. Speaker notes stay in the source fragments.

Run these commands from the repository root in an authoring environment. The two installation commands require a connection only for setup.

```sh
python -m pip install playwright pymupdf
python -m playwright install chromium
python scripts/render_deck.py
python scripts/render_deck.py --check
```

Pass `--browser` with the path to an installed Chromium executable to use it instead. The PDF comparison uses rendered pixels, so use the same browser version for both commands. Add `--html Fireline.html` to export a standalone, offline slide viewer. Use the arrow keys, space, Home or End to navigate.
