# FIRELINE

[![tests](https://github.com/Don-Gabriel/fireline/actions/workflows/tests.yml/badge.svg)](https://github.com/Don-Gabriel/fireline/actions/workflows/tests.yml)

Fireline simulates wildfire response in the Nilgiris. On the [organisers’ reference grid](docs/ORGANISERS_TEST.md),
both nearest flame and Fireline reached 1 ha and 100 minutes to containment. Fireline travelled
3.00 km against 18.75 km. We also tested next-step ignition ranking on
[11,700 complete historical transitions](docs/TRANSITIONS.md).

Built during Ooty Hacks 2026 ("The Summit Expedition"), Mission 01: The Fireline, 19 to 22 December 2026,
by team Volente Dynamics (OTY167). What was built when: [CHANGELOG.md](CHANGELOG.md).

**Start here** · [17-slide PDF](docs/deck/Fireline.pdf) · [2:06 demo in 4K](docs/demo/Fireline-4K.mp4) · [Round 1 brief](docs/ROUND1.md) · [Technical guide](docs/TECHNICAL.md) · [Reproduce the results](docs/REPRODUCE.md)

This is a research prototype for simulated exercises. Field use would require validation of crew capabilities, road access, fire behaviour and language. The time estimates cannot establish a safe escape route.

**Try it locally.** With Python 3.11 installed, run `.\run.bat` on Windows or `./run.sh` on Linux or macOS. Open **Guided demo** for a three-report replay of the Coonoor exercise. Apply the wind report and crew delay to see how the projected fire and work assignments change. The replay leaves your incident records untouched. [Follow the exercise](docs/USER_GUIDE.md).

**Ignition validation.** On 11,700 complete participant transitions, the frozen spread equations ranked next-step ignition with 0.456 average precision. Fuel density alone scored 0.323. [See assumptions, uncertainty and a moisture-cutoff sensitivity check](docs/TRANSITIONS.md).

**Bonus mission · [The Blackout](docs/BLACKOUT.md)**. Open **Blackout → Run from ZIP**, choose the participant release and select **Download results**. The local desk computes four probability layers and six unit assignments per checkpoint. The two blind scenarios contain 40,960 cell forecasts. Their labels are unavailable. [Frozen reference comparison](docs/ORGANISERS_TEST.md) · [Dispatch method](docs/BLACKOUT_DISPATCH.md).

For a quick comparison, choose **CAL01 → 9 h → New in 30 min**. After the wind reversed, 41 of Fireline’s 100 highest-ranked cells became newly affected. The previous model found 16 and the wind baseline found 20. Across four later checkpoints, 30-minute average precision rose from 0.234 to 0.357 on this development scenario. [Forecast and sensor outage checks](docs/BLACKOUT.md#development-results)

**When can crews finish?** We compared two alternatives with the incumbent in [1,440 additional matched dispatch cases](docs/DISPATCH_STUDY.md). Both increased mean area reached during partial outages. The submission retains the original rule. A [private timing review](docs/BLACKOUT_DISPATCH.md#optional-timing-review) identifies work finishing at the forecast horizon.

**Live trial · [1,800 matched simulations](docs/TRIALS.md)**. After loading the participant ZIP, open **Live trial → Run trial**. Compare two maps at the same instant, inspect the 30-minute forecast and watch which lines finish before the front arrives. You can also run a practice version without the ZIP.

Under wind shifts and partial sensor failure, Blackout edge reduced mean burned area by **0.96 ha** against the previous forecast on 360 cases. The [follow-up comparison](docs/TRIALS.md#did-the-submitted-forecast-improve-again) found **1.26 ha** less on 360 new cases. On those same new fires, the trial-only terrain method reduced area by **1.81 ha** versus Blackout edge. None of the fires fully stopped by hour eight. [Read the one-page brief](docs/Live-Trial.pdf).

**Check the evidence without the participant ZIP.** After setup, run `python -m pytest tests/test_trial_report.py -q` in the project environment. This checks all 1,800 public rows, complete outage controls, paired intervals and generated tables. [Full reproduction instructions](docs/TRIALS.md#reproduce-or-audit)

![The same fire under three responses: left alone, nearest flame, and our minimum-cut planner](docs/img/compare.png)

**The idea.** What is the cheapest line that
separates the fire from everything else, using only ground a unit can reach *before the fire does*?
That is a minimum-cut problem with a race condition. We solve the graph cut exactly and schedule the units heuristically. We repeat the calculation every 30 simulated minutes and after wind changes.

**The result.** On 80 fires started on the worst days in eight dry seasons of recorded Nilgiris
weather, with the same fire, the same weather and the same units for both responses:

<!-- table: worst_days -->
| | Nearest flame | Minimum cut (ours) | Change |
|---|---|---|---|
| Area burned | 12.2 ha | **5.8 ha** | 52 % less |
| Firefighting actions | 11.3 | **7.5** | 34 % fewer |
| Distance travelled by units | 17.0 km | **11.3 km** | 33 % less |
| Time to containment | 199 min | **125 min** | 74 min sooner |
<!-- /table -->

Left alone, the same fires burn 157 ha. The saving is 6.4 ha per fire, 95 % interval 4.0 to 9.0.

**Against the strongest baseline we could build.** Nearest flame is a simple response, so we added
three more and kept whichever did best. That is *greedy line*: each unit builds line ahead of the fire
one cell at a time, with no joint plan. Across 400 paired simulations it averaged 5.14 ha
against Fireline’s 5.12 ha. The paired difference was 0.02 ha (95% interval −0.20 to 0.24).
**Fireline used 71% fewer actions and travelled 57% less.** Greedy line used 21.9 actions and 23.5 km
per fire. Fireline used 6.4 actions and 10.0 km.
Mean containment took 152 minutes with Fireline and 176 with greedy line. These totals include the work of crews
[before withdrawal](docs/ENGINEERING_LOG.md). Greedy line burned less at three of the four sites.
Fireline used fewer actions and travelled less at each. See the [movement correction](docs/ENGINEERING_LOG.md#ground-movement-correction) for the before-and-after comparison.

**How well does that travel?** On 20 additional locations at the expected spread rate, greedy line burned less area. At twice that rate, minimum cut contained more fires. Each row represents 100 paired cases drawn from five conditions. See [all six strategies and 1,800 runs](data/results/district.json) and the separate [test of underestimated spread](docs/ROBUST.md).

<!-- table: district -->
| Spread rate | Minimum cut (ha) | Greedy line (ha) | Minimum cut contained | Greedy line contained |
|---|---:|---:|---:|---:|
| Half | 1.92 | 2.57 | 100% | 100% |
| Expected | 7.21 | 6.60 | 100% | 100% |
| Double | 85.01 | 79.14 | 95% | 80% |
<!-- /table -->

The marked tables are generated by [a script](scripts/doc_tables.py) from the [measured results](data/results). Tests check the tables against those records.

## What is in the box

| Part | What it does | Where |
|---|---|---|
| Fire simulator | 64 × 64 grid, 100 m cells, 10-minute step. Rothermel wind and slope factors, Anderson's fire ellipse, canopy wind sheltering, ember spotting. Each cell stores the minute it ignites. | [sim.py](fireline/sim.py), [physics.py](fireline/physics.py) |
| Forecast | Minutes until fire reaches every cell, solved as a shortest-path problem. | [forecast.py](fireline/forecast.py) |
| Units | Ground crews and a helicopter with speed, capacity and cooldown. Crews are faster along the roads on the map. | [env.py](fireline/env.py) |
| Containment planner | Exact minimum cut over cells a unit can reach before the fire. Averaged 8.3 ms per plan on the local timing run. | [mincut.py](fireline/mincut.py) |
| Baselines | Four responses the planner is compared with: nearest flame, head attack, protect values, greedy line. | [policies.py](fireline/policies.py) |
| Fire-risk model | Chance of a detected fire per 1 km square per day, from weather, terrain, land cover and satellite records. Each year is predicted from earlier years only. | [risk.py](fireline/risk.py), [RISK_MODEL.md](docs/RISK_MODEL.md) |
| Data-quality pipeline | Checks every table and map layer before use and writes down what it found and did. | [dataquality.py](fireline/dataquality.py), [DATA_QUALITY.md](docs/DATA_QUALITY.md) |
| The whole region | Elevation, land cover, roads, water and 464 named places for 79 × 72 km at 100 m. A fire can be planned at any point in it. | [district.py](fireline/district.py), [DISTRICT_DATA.md](docs/DISTRICT_DATA.md) |
| Check against real fires | Runs 393 fires the satellite saw twice and compares how far they moved. | [growth.py](fireline/growth.py), plan section 15i |
| Today's forecast | The hourly forecast for the region, checked and stored. A fire can be planned on it hour by hour. With no connection the stored copy is used and every screen says how old it is. | [live.py](fireline/live.py) |
| Daily bulletin | Two dated maps rank 1 km squares and identify ten priority areas. Recent satellite reports can be loaded separately from a local file or NASA FIRMS. | [bulletin.py](fireline/bulletin.py), [detections.py](fireline/detections.py) |
| Incident record | Open an incident with named units from a roster. Each report from the field (wind changed, unit delayed, unit withdrawn or added, line completed, fire seen elsewhere) re-makes the plan and shows what changed. Nothing on record can be altered. Ends in a one-page after-action report. | [incidents.py](fireline/incidents.py), plan section 15q |
| What leaves the desk | The order as text or a one-page PDF with its map; the fire edge and the line to build as GeoJSON and KML for any map tool. | [exports.py](fireline/exports.py) |
| Order on a phone | One page per unit, opened by a code scanned from the desk: task, map, when to be on task, when the fire is expected at its line, and the time to leave by when the fire is expected to cut the way out. English or Tamil with the same numbers. Stays readable when the signal drops and says when a newer order is issued. | [fieldpage.py](fireline/fieldpage.py), plan section 15r |
| Duty-desk interface | Click anywhere on a map of the region, or type a latitude and longitude, and get an order sheet: who builds what, where, starting when. Runs offline. | [server.py](fireline/server.py), [web/](web/README.md) |
| Briefing writer | Optional English or Tamil drafts of briefings and closing summaries. Numeric tokens are checked against the input. A human must check their meaning. | [copilot.py](fireline/copilot.py), [briefing.py](fireline/briefing.py) |

![The duty desk: a fire marked on the map, the forecast if nobody acts, and the order for each unit](docs/img/desk.png)

![An open incident after two reports from the field: the order in force, what changed, and each unit's state](docs/img/incident.png)

<p>
<img src="docs/img/phone_en.png" width="270" alt="One crew's order on a phone, in English: task, place, times and map">
<img src="docs/img/phone_ta.png" width="270" alt="The same order in Tamil, with the same numbers">
</p>

![A fire typed in by latitude and longitude near Coonoor: the region map on the left, roads and village names on the sheet](docs/img/desk_anywhere.png)

## Results on real terrain

Four Nilgiris sites (Masinagudi, Ooty, Coonoor, Mukurthi), 20 fires per site and condition, 4 ground
crews and 1 helicopter. Ground crews walk at 1.8 km/h across country and drive along the roads on the
map (10, 20 or 30 km/h by class of road, which are assumptions). Every response gets the same roads.
Hectares burned.

<!-- table: real -->
| Condition | Left alone | Nearest flame | Minimum cut | Saved, 95 % interval |
|---|---|---|---|---|
| A dry afternoon | 84.0 | 4.2 | **3.1** | 1.1 (0.4 to 2.1) |
| One of the worst days on record | 157.0 | 12.2 | **5.8** | 6.4 (4.0 to 9.0) |
| A dry afternoon, second fire after four hours | 117.3 | 6.4 | **4.3** | 2.1 (0.6 to 4.6) |
| A worst day, wind turns 90° after two hours | 165.9 | 14.2 | **6.4** | 7.8 (4.4 to 11.8) |
| A worst day, a crew is withdrawn after two hours | 157.0 | 12.4 | **6.0** | 6.4 (4.1 to 9.2) |
<!-- /table -->

On these runs both responses contain every fire. The wind turn, the lost crew and the second fire
are not told to the planner in advance; it re-plans when they happen.

The same 80 fires per condition against all four baselines. Hectares burned, then actions in
brackets. The least of each is in bold.

<!-- table: baselines -->
| Condition | Nearest flame | Head attack | Protect values | Greedy line | Minimum cut |
|---|---|---|---|---|---|
| A dry afternoon | 4.2 (4.1) | 4.1 (4.0) | 4.2 (4.8) | 3.2 (17.2) | **3.1** (**3.7**) |
| One of the worst days on record | 12.2 (11.3) | 11.8 (11.0) | 12.1 (12.7) | 5.9 (20.5) | **5.8** (**7.5**) |
| A dry afternoon, second fire after four hours | 6.4 (6.2) | 6.4 (6.1) | 6.5 (6.8) | 4.4 (30.6) | **4.3** (**5.4**) |
| A worst day, wind turns 90° after two hours | 14.2 (12.6) | 14.7 (12.6) | 13.6 (13.8) | **6.1** (20.7) | 6.4 (**7.8**) |
| A worst day, a crew is withdrawn after two hours | 12.4 (11.6) | 11.8 (11.0) | 12.4 (12.9) | **6.0** (20.4) | **6.0** (**7.6**) |
<!-- /table -->

Minimum cut against greedy line, the strongest baseline. Greedy line first, ours second.

<!-- table: against_greedy -->
| Condition | Area: greedy line, ours | Difference, 95 % interval | Actions | Minutes to containment | Distance, km |
|---|---|---|---|---|---|
| A dry afternoon | 3.2, 3.1 | 0.1 (−0.1 to 0.4) | 17.2, **3.7** | 131, **101** | 18.6, **6.2** |
| One of the worst days on record | 5.9, 5.8 | 0.1 (−0.5 to 0.6) | 20.5, **7.5** | 143, **125** | 20.3, **11.3** |
| A dry afternoon, second fire after four hours | 4.4, 4.3 | 0.1 (−0.2 to 0.5) | 30.6, **5.4** | 318, **281** | 38.8, **10.1** |
| A worst day, wind turns 90° after two hours | 6.1, 6.4 | −0.3 (−0.9 to 0.3) | 20.7, **7.8** | 144, **126** | 20.3, **11.3** |
| A worst day, a crew is withdrawn after two hours | 6.0, 6.0 | 0.0 (−0.5 to 0.7) | 20.4, **7.6** | 147, **127** | 19.6, **11.2** |
<!-- /table -->

All 400 fires together.

<!-- table: pooled -->
| Response | Area burned, ha | Fires contained | Actions | Distance, km | Minutes to containment, where contained |
|---|---|---|---|---|---|
| Left alone | 136.3 | 0 % | 0.0 | 0.0 | none |
| Nearest flame | 9.9 | 100 % | 9.2 | 17.2 | 203 |
| Head attack | 9.8 | 99.75 % | 8.9 | 17.7 | 198 |
| Protect values | 9.8 | 100 % | 10.2 | 17.7 | 202 |
| Greedy line | 5.1 | 100 % | 21.9 | 23.5 | 176 |
| Minimum cut (ours) | 5.1 | 100 % | 6.4 | 10.0 | 152 |
<!-- /table -->

On area, greedy line and our planner cannot be told apart on any kind of day. By site they can: on
the three sheets with many roads greedy line burns a little less (Ooty 0.5 ha, Coonoor 0.6 ha, both
with intervals clear of zero; Masinagudi 0.2 ha, not clear of zero), and on Mukurthi, which has 62
cells of track and no road, our planner burns 1.3 ha less (0.6 to 2.1). Head attack sends every unit
to the fastest-moving edge it can put out. Protect values rings a valuable place when the fire is
within two hours of it and otherwise attacks the nearest flame; in these fires it rarely gets the
chance, and it is no better than nearest flame. On generated terrain, which has no roads, and when
fires start where the risk model says they are likely, our planner again burns about half the area of
nearest flame (240 paired fires each).

**What roads changed.** Until 20 December crews moved at walking speed everywhere. Putting them on
the roads cut the area burned by every response (nearest flame from 13.5 to 9.9 ha a fire, ours from
8.6 to 5.1) and it removed a lead we had reported: on dry afternoons our planner used to burn less
than greedy line (3.8 against 5.5 ha). With roads greedy line reaches its line in time and the two
are level. We changed the published numbers rather than keep the better-looking ones. The earlier
figures are in the history of this file at commit `13da8ae`.

**How close to the best possible.** Two measurements ([gap.py](scripts/gap.py), plan section 15v).

*A floor under every plan.* The fire is the same whatever anyone does until the first moment a unit
can be at a cell the fire has reached. What has burned by then burns under every plan. Over the 400
fires that floor averages 2.9 ha. None of the 2,400 runs came out below it.

| Response | Area burned, ha | Above the floor, ha (95 % interval) | Fires exactly at the floor | Fires within 1 ha of it |
|---|---|---|---|---|
| Nearest flame | 9.9 | 7.0 (5.7 to 8.4) | 103 | 192 |
| Head attack | 9.8 | 6.9 (5.4 to 8.5) | 105 | 200 |
| Protect values | 9.8 | 6.9 (5.6 to 8.3) | 100 | 183 |
| Greedy line | 5.1 | 2.2 (1.8 to 2.8) | 187 | 283 |
| Minimum cut (ours) | 5.1 | 2.2 (1.8 to 2.8) | 162 | 278 |

So no plan, however good, could save more than 2.2 ha a fire on average over ours, and on 162 of the
400 fires ours burned the least that is possible. Greedy line reaches the floor on more fires (187).
The floor is not the best plan: the best plan lies somewhere between the floor and these figures.

*The best plan itself, on small cases.* On 200 patches of 12 to 48 cells with one or two ground crews,
a search tried every plan (which cells each crew treats, in what order) and proved the best one in 199;
one was not finished and is left out. The best plan burns 2.03 cells on average.

| Response | Cells burned | Above the best plan | Cases where it is the best plan | Actions |
|---|---|---|---|---|
| Nearest flame | 4.65 | 2.63 | 82 of 199 | 4.0 |
| Greedy line | 2.09 | 0.07 | 187 | 6.9 |
| Minimum cut as shipped | 2.69 | 0.66 | 136 | 3.6 |
| Minimum cut, work costs nothing | 2.13 | 0.10 | 183 | 3.9 |

Our planner prices one action at 2 hectares, so on a patch this small it sometimes judges the last
few cells not worth the work. Told that work costs nothing it is within a tenth of a cell of the best
plan with a little over half of greedy line's actions. On the 400 real fires the price makes no
measurable difference (5.08 ha at the lowest price against 5.12 as shipped; difference 0.04, interval
-0.10 to 0.17), so the shipped setting stays.

**Coordination, measured.** Each run was watched step by step from the call-out to containment
([coordination.py](scripts/coordination.py), plan section 15w). A doubled order is a unit told to treat
a cell another unit was sent to in the same step. A unit is idle in a step when it was free to act and
neither acted nor moved. Area saved is against the fire left alone. 400 fires.

<!-- table: coordination -->
| Response | Doubled orders a fire | Idle unit-minutes a fire (share of unit time) | Actions | Hectares saved per action | Hectares saved per unit-hour |
|---|---|---|---|---|---|
| Nearest flame | 13.39 | 371 (53 %) | 9.2 | 13.8 | 10.9 |
| Head attack | 16.01 | 352 (51 %) | 8.9 | 14.2 | 11.1 |
| Protect values | 13.04 | 361 (52 %) | 10.2 | 12.4 | 10.9 |
| Greedy line | 0 | 117 (20 %) | 21.9 | 6.0 | 13.7 |
| Minimum cut (ours) | 0 | 302 (66 %) | 6.4 | 20.5 | 17.3 |
<!-- /table -->

The three reactive responses send units to the same cell about 13 to 16 times a fire; the two that
plan a line never do. Our planner saves the most per action and per unit-hour. It also leaves its
units idle more than greedy line does (185 minutes a fire more, interval 168 to 204): it contains
the fire with a few units and gives the others nothing to do. Greedy line keeps everyone busy and
ends with the same area.

**Historical fire-risk ranking.** The test used recorded weather from the target day, including
afternoon wind and total rain. Live forecast accuracy is unknown. Of 2,570,976 square-days from
2020 to 2024, 879 had a fire.
ROC AUC is 0.869 when each year is predicted from earlier years, and 0.843 when whole blocks of the
map are also held out. The riskiest 5 % of square-days hold 53 % of the fires, against 40 % for the
rule "fire stays where it was last seen".

![The regional risk map and how the model compares with simple rules](docs/img/risk.png)

## How we checked ourselves

Every claim above is on simulated fires, so we looked for ways it could be wrong.

- **Against real fires.** 393 fires seen by the VIIRS satellite on two passes in a row were run in the
  simulator under the recorded weather. The simulated distance moved is 0.4 to 1.8 times the real one
  depending on the year (0.61 over all years). The scale is right; the year-to-year differences are
  not explained. A spread rate fitted on 2017–2020 made 2021–2024 worse, so we did not fit it.
- **At half and double the spread rate.** At half the rate every response stops every fire at about
  the same size (1.6 to 1.9 ha) and minimum cut travels a third as far as nearest flame. At double the rate
  the fires are much larger and the difference between responses grows:

<!-- table: doubled -->
| Response | Area burned, ha | Fires contained | Actions | Distance, km | Minutes to containment, where contained |
|---|---|---|---|---|---|
| Left alone | 454.8 | 0 % | 0.0 | 0.0 | none |
| Nearest flame | 173.8 | 89 % | 85.9 | 65.5 | 503 |
| Head attack | 209.1 | 78 % | 92.1 | 105.5 | 497 |
| Protect values | 165.5 | 89.25 % | 89.0 | 69.4 | 493 |
| Greedy line | 39.7 | 92.75 % | 41.4 | 41.8 | 224 |
| Minimum cut (ours) | 46.1 | 98.25 % | 27.0 | 26.8 | 212 |
<!-- /table -->

  At double the rate, greedy line burned less area on average. Fireline contained 393 fires
  against 371. Fireline recorded 65 ground-unit exposure events in 41 incidents, compared with
  118 in 60 incidents for greedy line. [The simulator cannot establish crew safety](docs/ENGINEERING_LOG.md#doubled-spread).
- **Data quality.** A test plants known errors in a clean table and measures what the cleaner
  recovers: 1,889 planted faults found and repaired.
- **The briefing writer.** On 40 incident states the hosted model's English passed the number check
  40 times out of 40, and its Tamil 39 out of 40. A failed answer, or no connection, leaves the
  template text.
- **Tests.** Automated checks cover these behaviours. Fire runs faster downwind and upslope, a closed line holds, the same
  request gives the same answer.

![The evidence page: every comparison with its interval](docs/img/evidence.png)

## What did not work

We report these because they are results too.

- A wind-ensemble forecast did not improve the planner. It is off by default.
- The risk map does not place a fire station better than a plain central point does
  ([RISK_LINK.md](docs/RISK_LINK.md)).
- On average precision the risk model loses to "fire stays where it was last seen". It earns its place
  on fires that are not next to a known one.
- With only two crews in strong wind the planner has no measurable advantage.
- Greedy line can burn less area than Fireline. The clearest advantages across the four core sites
  are fewer actions, less travel and earlier containment. The area comparison varies by site.
- On small cases solved exactly, greedy line is nearer the best plan than our planner as shipped
  (0.07 against 0.66 of a cell above it), because ours counts the work. It uses about half the actions.
- Our planner leaves units standing idle for two thirds of the unit time between call-out and
  containment, against one fifth for greedy line. We found no use for them that reduced the area.
- Our planner loses slightly more of what is worth protecting than greedy line does (0.4 units a fire
  on a scale where one ordinary cell is 1; interval 0.0 to 0.7).
- A 2-billion-parameter model fine-tuned on 1,200 number-checked briefings (Adaption AutoScientist)
  was preferred by the platform's judge in only 20 % of 200 held-out comparisons against its untuned
  base. It is not used in the product.

## Limits

- Simulated fires. The spread rate is the right scale against satellite records and is not fitted to
  them. Ember rules and what a crew can do in ten minutes are assumptions.
- The baselines are ours. A fire service's own practice was not available to compare with.
- The planner assumes the current wind persists. It re-plans after a change; it does not foresee one.
- The intervals treat fires as independent although they share four sites.
- Road speeds are assumptions, and a crew is assumed to have a vehicle wherever a road is mapped.
  Roads come from OpenStreetMap and were not checked on the ground. Fire does not close a road until
  it is burning on it.
- The floor under every plan is not the best plan; how far the best plan is above it on a real fire
  is not known. The best plan was found only on small cases: ground crews only, steady wind, no
  embers, patches of at most 48 cells. One of 200 was not solved within the search limit.
- The pull-back time on an order covers only the way a crew came in, in one simulated run with the
  order carried out and the wind as given. In 80 example fires, 2 of 109 ground units got a time to
  leave by and 6 a warning that the fire would be across their way in first; for the other 101 the
  way stayed open. It does not look for another way out.
- No Tamil text here, on the phone page or in the briefing, has been read by a Tamil speaker.
- The phone page has not been tried on a real phone or outdoors; its contrast was measured instead.
- The [bonus reference comparison](docs/ORGANISERS_TEST.md) uses one synthetic start. Main challenge labels and blind scores are unavailable.

## Run it

You need Python 3.11 or newer. On Windows, in PowerShell or the command prompt (or double-click the file):

```
.\run.bat
```

On Linux or macOS:

```
./run.sh
```

The first run makes its own environment in `.venv-run` and installs the libraries in
[requirements-run.txt](requirements-run.txt) (no GPU, no deep-learning stack); that is the only step
that needs a connection. It then starts the duty desk and opens http://localhost:8000. Everything the
desk shows is already in the repository: terrain, weather record, models and the built interface. No
Node is needed.

The same by hand, with the tests:

```
python -m venv .venv-run
.venv-run\Scripts\python -m pip install -r requirements-run.txt
.venv-run\Scripts\python -m pytest tests
.venv-run\Scripts\python -m fireline
```

In a container:

```
docker build -t fireline .
docker run --rm -p 127.0.0.1:8000:8000 -v fireline-record:/record fireline
```

The container runs offline and shares the desk with anyone who can reach the published port. Keep the loopback binding. Use the native launcher for the phone exercise.

To put each crew's order on its leader's phone, start with `.\run.bat --lan` (or `./run.sh --lan`) and
join the phones to the same Wi-Fi or hotspot. The incident screen then shows a code to scan for each
unit. Another device is shown its order page and nothing else; the desk and the record answer only on
this machine.

`requirements.txt` with `constraints.txt` is the larger environment the models were trained in and the
experiments below were run in; the desk does not need it.

## Reproduce the experiments

Run this from a Python environment with `requirements-run.txt` installed.

```sh
python scripts/reproduce.py --all --check --jobs 4
```

The [reproduction guide](docs/REPRODUCE.md) describes all 23 steps and the shorter `--check` option for the original 16,620 runs. The full check trains copies on public data in a temporary directory. It preserves the frozen model files. The hosted evaluation uses archived measurements. The [local briefing model comparison](docs/STUDENT_EVAL.md) requires separate weights.

<!-- table: timing -->
| Operation on the test laptop | Measurement |
|---|---:|
| One re-plan, mean | 8.31 ms |
| One 16-hour simulation with minimum cut | 0.295 s |
| Bulletin from a stored forecast, median | 296.5 ms |
| Bulletin from recorded weather, median | 353.8 ms |
<!-- /table -->

The timings measure local calculation. The [bulletin benchmark](data/results/bulletin_timing.json) uses warm runs and excludes downloads.

The desk works offline after installation. Set `FIRELINE_OFFLINE=1` before launch to suppress external requests. The [user guide](docs/USER_GUIDE.md) covers weather refresh, optional NASA FIRMS reports and opt-in Adaption features. The [experiment record](docs/ADAPTION.md) explains their costs and limitations.

## Data

[Data sheet and credits](docs/DATA.md) · [Model card](docs/MODEL_CARD.md) · [Disclosure](docs/DISCLOSURE.md) · [Project rights](LICENSE)

| Source | What we use it for |
|---|---|
| Copernicus DEM GLO-30 | elevation and slope |
| ESA WorldCover 2021 | fuel type from land cover |
| Open-Meteo ERA5, hourly, January to April 2017–2024 | wind, humidity, temperature, fuel dryness |
| Open-Meteo forecast, hourly, fetched when online (not stored in the repository) | today's wind, humidity, temperature and rain |
| NASA FIRMS, MODIS and VIIRS | where and when fires were detected |
| OpenStreetMap (© OpenStreetMap contributors, ODbL) | roads, water bodies, streams and named places for the whole region |
| Our own simulator | 2,513 situation-to-briefing pairs; 1,200 rewritten by a hosted model and number-checked |

## Layout

```
fireline/   physics, landscape, realdata, sim, forecast, env (units), policies, mincut, scenarios,
            dataquality, ingest (reads a dataset we did not make), region,
            live (today's forecast, with a stored copy for when there is no connection),
            district (a working sheet anywhere in the 79 x 72 km region), risk,
            portable (risk model from seven plain inputs), risklink,
            growth (check against satellite records), briefing,
            incidents (the record: roster, reports, orders; rows are only added),
            exports (order as text and PDF, lines as GeoJSON and KML, after-action report),
            fieldpage (one unit's order as a page for a phone, English or Tamil, and its QR code),
            bound (the least any plan can burn), exact (the best plan on small cases, by search),
            coordination (idle unit time, doubled orders, area saved per action),
            server (local API), copilot (optional hosted model)
web/        the interface (Next.js); web/out is the built site the Python server serves
scripts/    scorecard, render_compare, render_sites, build_risk_model, risk_link_experiment, fetch_real_data,
            fetch_fire_records, make_briefing_dataset, adaption_tools, build_evidence, copilot_eval,
            make_teacher_dataset, finetune_briefing_model, validate_growth, freeze_models,
            build_portable_risk_model, make_mock_organisers_data, evaluate_on_organisers,
            fetch_district_data, reproduce (every run again, with a record), doc_tables (result tables
            in the documents, from the evidence file), check_docs (links), gap (how far from the best possible), coordination
tests/      physics and simulator consistency, spotting and safety, planner, real data,
            data quality and risk features, risk link, growth check, briefing number check, the local API
docs/       FIRELINE_PLAN.md (research, design, results, audit), ROADMAP.md (plan to the deadline),
            TEST_PROTOCOL.md, ROUND1.md, DATA_QUALITY.md, RISK_MODEL.md, RISK_LINK.md, DISCLOSURE.md
            deck/: source of the 17-slide presentation (one HTML file per slide)
            img/: screenshots of the running interface
data/       briefings.csv: situation-to-briefing pairs generated by our own simulator
            briefings_teacher.csv: the same situations written up by a hosted model, number-checked
            real/: cached elevation, land cover, weather and fire records for the Nilgiris
            model/: the trained fire-risk model and its risk maps
            results/: evidence.json, the measured results the interface shows
```

## Read next

- [Submission checklist](docs/SUBMISSION.md) and [40 rehearsal questions](docs/QUESTIONS.md).

- [docs/USER_GUIDE.md](docs/USER_GUIDE.md): for the duty officer. One fire from the first report to the
  report afterwards, button by button, and what to do when something goes wrong.
- [docs/ROUND1.md](docs/ROUND1.md): where to look for each thing the judges score.
- [docs/TEST_PROTOCOL.md](docs/TEST_PROTOCOL.md): how the organisers' dataset is used for testing only,
  with the models frozen before it was released.
- [docs/RISK_PORTABLE.md](docs/RISK_PORTABLE.md): a smaller risk model from seven plain inputs, so that
  something honest can be run on a dataset that lacks our own inputs.
- [docs/REHEARSAL.md](docs/REHEARSAL.md): the test run rehearsed on a stand-in dataset with planted
  faults, before the organisers' data arrived.
- [docs/ROADMAP.md](docs/ROADMAP.md): what is being built between now and the deadline.
- [docs/FIRELINE_PLAN.md](docs/FIRELINE_PLAN.md): the full plan, what is fact and what is
  assumption, measured results and what is still wrong.
- [docs/DISCLOSURE.md](docs/DISCLOSURE.md): libraries, models, platforms and AI tools used.
