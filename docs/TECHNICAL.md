# Fireline technical guide

## Participant release update, 21 December

The synthetic bonus mission has a separate [development and evaluation procedure](BLACKOUT.md). Its brief permits development on CAL01. Only this new estimator learns from CAL01. It uses neither blind scenario for fitting. The original Fireline models remain frozen. The [reference experiment](ORGANISERS_TEST.md) uses the supplied static grid, weather and fleet with that freeze. Main challenge labels and blind outcomes are unavailable.

**What is the smallest line the available units can close in time?** Fireline estimates when fire
and units could reach each cell, chooses a set of cells that cuts the spread paths, and schedules
the work. A simulator then executes the orders and the planner responds to the new state.

The [model card](MODEL_CARD.md) explains how much trust to place in these estimates. The
[data sheet](DATA.md) lists sources and transformations. The [user guide](USER_GUIDE.md)
covers the desk. The scope here is the public-data prototype and its [frozen settings](../data/model/FROZEN.json).

## From a report to an order

1. The [local API](../fireline/server.py) makes a scenario from the selected position, ignition,
   units, dispatch delay and weather. It uses either a reference sheet or a 6.4 km square cut from
   the [district raster](../fireline/district.py). Each 100 m cell covers one hectare.
2. The [environment](../fireline/env.py) holds a fire state and a separate position, load, cooldown
   and assignment for each unit. Every ten minutes the policy issues orders, units move and act,
   exposed ground crews may retreat, then the fire advances.
3. The desk compares no response, nearest flame and minimum cut on the same fire. It shows the
   first order, the evolving plan and the recorded paths. An [incident log](../fireline/incidents.py)
   keeps subsequent reports. Replaying the reports can change wind, remove or delay a unit or add
   an ignition. The API records each revised order and what changed.
4. The [briefing](../fireline/briefing.py) describes the computed state. Optional hosted wording
   cannot change the plan. A number absent from the input triggers fallback to the template.
   Matching numbers alone cannot establish that a sentence is accurate.

## Fire spread

[Terrain conversion](../fireline/realdata.py) assigns density and typical moisture from land-cover
shares. A south-west exposure adjustment lowers moisture by up to 0.02. The hourly fuel-moisture
proxy approaches a humidity-dependent equilibrium with a temperature-dependent time lag.
Recorded-weather scenarios add its deviation from the site's typical afternoon to the cell baseline.
This avoids treating the proxy as a measured fuel sample.

The [directional model](../fireline/physics.py) uses a reduced Rothermel form and an Anderson
ellipse. For density $d$, moisture $m$ and $r$ clipped to the interval $[0,1]$,

$$
r = m / 0.30,\qquad
R_0 = R_{\mathrm{ref}}\,d\,\max(0, 1 - 2.59r + 5.11r^2 - 3.52r^3).
$$

The assumed dry reference rate is 1 m/min. The wind adjustment factor falls linearly from 0.4
in the open to 0.16 under full tree cover. Wind and upslope contributions are vectors pointing
downwind and uphill. Their sum sets the heading and multiplies $R_0$ by one plus the magnitude
of that sum. For eccentricity $e$ and angle $\theta$ from the heading, the directional rate is
$R(\theta)=R_{\rm head}(1-e)/(1-e\cos\theta)$. The length-to-breadth ratio is capped at six.

An edge of length $\ell$ between neighbours $a,b$ takes
$\ell(1/R_a+1/R_b)/2$ minutes in its direction. Both cells must carry fire. The
[simulator](../fireline/sim.py) tracks all eight directions, preserves fractional progress on
unfinished crossings and allows several crossings in one step. The 30-minute flaming window
controls exposure and navigation. An ignited cell can still transmit fire after that window until
extinguished. A treated unburned cell blocks ignition for the rest of the run.

When spotting is enabled, sufficiently intense new fire can throw an ember downwind. The
[assumptions](../fireline/config.py) include a 500 kW/m threshold, a 0.3 launch probability
and scatter in angle and distance. Moisture affects ignition at the landing cell. Per-cell random
draws stay the same across the responses to one scenario.

## Two different forecasts

The planner uses [shortest travel times](../fireline/forecast.py) from active cells under current
weather. This estimate omits partial edge progress and can give a unit too much time. The cut
also includes possible ember jumps along the wind direction. Those edges approximate the
simulator's random jumps.

The map's separate no-response overlay counts how many of 24 forecasts reach each cell within
one, two, four or eight hours. One uses the current wind. The others perturb direction by a
standard deviation of 15° and speed by 20%, with speed bounded below by zero. This overlay
omits spotting. Its percentages describe sensitivity to those wind draws.

## Choosing and scheduling a cut

The [planner](../fireline/mincut.py) splits each candidate cell into an entry and exit node.
It connects active edges of the fire to a source, and each burnable candidate's exit to a sink
with capacity equal to its loss value. Spread links have a large capacity. Cutting a cell's
internal edge pays for treating it. Leaving it reachable pays its loss value. For a fixed set of
eligible cells the objective is

$$
\min \left(\sum_{i\ \mathrm{left\ to\ burn}} (1 + 24 b_i)
+ \sum_{j\ \mathrm{treated}} c_j\right).
$$

Here $b_i$ is the built-up share. Treatment costs two units, reduced to 70% for retained eligible
line cells. The solver rounds capacities to tenths, solves maximum flow and reads the cut from
the residual graph. This is exact for the discretised graph. Travel, reassignments and changing
fire make the complete incident a different optimisation problem.

| Assumed capability | Ground crew | Helicopter |
|---|---:|---:|
| Movement per ten minutes off roads | 3 cells | 15 cells |
| Treatments per step | 1 | Up to 2 |
| Treatments before rest or refill | 12 | 2 |
| Rest or refill | 20 min | 40 min |
| Maximum edge rate for direct attack | 1.5 m/min | 4 m/min |

Ground paths use Dijkstra search around flame and water. Mapped tracks, minor roads and major
roads allow assumed speeds of 10, 20 and 30 km/h. Aircraft move directly. A unit may treat from
one cell away. The first approach uses routed travel costs. The scheduler approximates travel
between later jobs using distance, which can miss obstructions.

Each ground unit shares one movement budget between approach and retreat. After treatment,
the simulator advances a copy by one step from all active spread sources, even after visible
flames fade. The copy excludes future ember draws. From the crew’s current cell, a second
Dijkstra search uses the remaining time and the same eight-neighbour road costs. It excludes
flaming and imminently burning cells from the route after the start. Among reachable cells the
crew favours latest fire arrival, then lowest travel time. Travel records full path length.
The rule applies to every policy. An immobile crew or one without a reachable exit stays in place
and records a blocked retreat. Actual ground exposure is counted separately after spread.

Line cells require a ten-minute margin over the first possible treatment. The scheduler assigns
direct attacks first, fastest edge first, within a six-step window. It then assigns line by
earliest fire arrival, accounting for loads and rest. If jobs miss their deadlines it can rule
out failed attacks or try cuts farther from the fire. The desk flags an incomplete schedule.
The default policy re-plans every three steps, on a wind change over 10° or 1 m/s, and each
step during direct attack.

The [faster-spread check](ROBUST.md) separately replays the first desktop order with fixed jobs
and fixed weather. It offers a tested alternative for review when possible. The primary playback
continues to use the ordinary policy. A pull-back time uses the simulated burn times along the
initial route, subtracting return travel and a ten-minute margin. New obstacles, crew movement
and forecast errors can invalidate that calculation.

## What the tests measure

The [scorecard](../scripts/scorecard.py) compares six responses under identical terrain, weather,
ignition, events, units and ember draws. A fire counts as contained while at most 20 additional
cells are reachable under the driest conditions seen so far. This status can be lost. The final
area includes reachable unburned cells for contained runs. For an uncontained run it counts
only the area burned by the time limit. Containment time is measured from ignition and averaged
over contained cases.

The four reference sites each contribute 20 seeds under five conditions. Each run has up to
16 hours, with four crews and one helicopter available after an hour. The conditions cover a dry
afternoon, a worst day, two ignitions, a 90° wind turn and a lost crew. The last two surprises
occur after two hours. The second ignition occurs after four. Worst days are in the top 5% of
eligible afternoons by wind speed times the positive difference between 0.30 and fuel moisture.

### Worst days on the four reference sheets

These figures cover 80 paired simulated fires. The table comes from the
[recorded evidence](../data/results/evidence.json).

<!-- table: worst_days -->
| | Nearest flame | Minimum cut (ours) | Change |
|---|---|---|---|
| Area burned | 12.2 ha | **5.8 ha** | 52 % less |
| Firefighting actions | 11.3 | **7.5** | 34 % fewer |
| Distance travelled by units | 17.0 km | **11.3 km** | 33 % less |
| Time to containment | 199 min | **125 min** | 74 min sooner |
<!-- /table -->

Across all 400 cases the strongest area baseline was greedy line, which builds ahead of the
fire one cell at a time. It averaged 5.14 ha against 5.12 ha for minimum cut. The mean paired
saving of 0.02 ha has a 95% bootstrap interval of −0.20 to +0.24 ha. Greedy line had lower
weighted loss, 5.50 against 5.85. Minimum cut used 6.4 actions against 21.9.

### Coordination and optimality

The cumulative effort includes each withdrawn crew through its final active step. The live fleet contains only available units. [Accounting checks](ENGINEERING_LOG.md) compare the original and corrected runs.

The [coordination audit](../data/results/coordination.json) reproduced all 2,400 final areas.
It classifies each available unit's steps from dispatch to containment or timeout by action,
travel, mandatory rest or idle time. A duplicate means an extra able unit assigned the same
primary target in one step. Both minimum cut and greedy line had zero duplicate assignments.
Minimum cut used 456.0 unit-minutes per case against 574.7, but left units idle for 66.1% of
that time against 20.3%. Its advantage was fewer actions and less travel.

An [optimistic bound](../fireline/bound.py) counts the ground that must burn before any unit
could first affect the fire. It averages 2.90 ha on the 400 cases. Separately, a
[small-case search](../fireline/exact.py) solved 199 of 200 cases with one or two crews,
steady wind, no helicopter and no embers. Minimum cut matched the best area in 136 of 199,
averaging 0.66 cells above it. Greedy line matched 187. These [results](../data/results/gap.json)
show the cost of also pricing work and give no full-scale optimality guarantee.

### Twenty more district locations

The [district test](../scripts/district_benchmark.py) draws 20 fuel-bearing locations without
replacement using seed 167. Five conditions, three rates and six responses give 1,800 runs.
Each response knows the simulated rate. Each row below summarises 100 cases from the
[district record](../data/results/district.json).

<!-- table: district -->
| Spread rate | Minimum cut (ha) | Greedy line (ha) | Minimum cut contained | Greedy line contained |
|---|---:|---:|---:|---:|
| Half | 1.92 | 2.57 | 100% | 100% |
| Expected | 7.21 | 6.60 | 100% | 100% |
| Double | 85.01 | 79.14 | 95% | 80% |
<!-- /table -->

At expected spread, greedy line burned less ground while minimum cut required fewer actions
(8.18 versus 23.06). In a separate [first-order experiment](ROBUST.md) on the four reference
sheets, both checked and unchecked orders contained 392 of 400 fires at double rate.

## Validation against observations

The [growth check](../fireline/growth.py) matched VIIRS activity on two passes separated by
6–30 hours. It counted later detections within 3 km and estimated unrelated activity from passes
five to nine days later. Of 408 pairs, 393 had usable simulations. Median displacement was 550 m
simulated and 896 m observed. At the 90th percentile the estimates were 1,024 m and 2,489 m.
This check measures movement between detections. It cannot validate the suppression tactics,
crew speeds or route safety. Actual fires may have been fought and a satellite may miss the front.

Fitting a multiplier on 2017–2020 raised the average absolute log discrepancy across the 50th,
75th and 90th percentiles from 0.278 to 0.906 on 2021–2024. A separate
[rain and season correction](ROBUST.md) also increased error. Both were rejected.

## Regional risk and calibration

The [risk classifier](../fireline/risk.py) predicts a detection on a 1 km square-day. It trains
on all positive examples and a sample of negatives. For model output $p$ and retained negative
share $s$, the prevalence correction is $sp/(sp+1-p)$. Rolling validation tests each year from
2020 to 2024 using earlier years. A separate test also withholds 12 km blocks.

Across the [held-out predictions](../data/results/calibration.json), 879 square-days had detections
against 815.1 expected. A logistic adjustment fitted to 2018–2019 out-of-year predictions raised
expected detections to 3,317.4 and worsened log loss. The [bulletin](../fireline/bulletin.py)
therefore reports relative ranks. It uses forecast weather when available and sets recent-fire
inputs to zero. Its explanations describe model contributions. See the [risk evaluation](RISK_MODEL.md)
for the separate last-seen experiment and [model card](MODEL_CARD.md) for limits on interpretation.

## Reproducibility and scope

The [test protocol](TEST_PROTOCOL.md) keeps organiser evaluation separate from public-data experiments.
Run `python scripts/freeze_models.py` to compare the frozen values and `python scripts/doc_tables.py`
to check generated results tables. The [reproduction record](../data/results/reproduce.json) links
the scorecard commands to timing-independent digests. The desktop spread check, network requests,
map drawing and report generation fall outside the recorded minimum-cut solve timings.

**Field use has not been validated.** The finite sheet omits fire beyond its edges, canopy and
fuel are proxies, and a road mark says little about present access. The model has no live crew
tracking. A simulated time, route or containment label cannot certify safe entry, retreat or dispatch.
