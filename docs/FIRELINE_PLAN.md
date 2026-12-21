# FIRELINE — research and build plan

> **Historical record.** The [22 December engineering log](ENGINEERING_LOG.md) supersedes earlier resource totals. The [submission checklist](SUBMISSION.md) gives the revised deadlines. Preserve the original figures below for provenance.


Ooty Hacks 2026, Mission 01: Autonomous Wildfire Simulation & Containment Intelligence.
Written 19 Dec 2026, 17:30 IST. Hackathon clock: 16:00 on 19 Dec to 16:00 on 20 Dec.

This is a working plan, not a contract. Where the data, the released metrics or a measured
result says something different, the plan changes and this file is updated.

**How to read the labels used below**

| Label | Meaning |
|---|---|
| FACT | Read directly in the problem statement, the kickoff notes, or a source opened today (linked in section 14) |
| DESIGN | Our decision. Can be defended, can be changed |
| ASSUMPTION | A number or rule we had to invent because nobody has given it to us yet. Replaced the moment the dataset spec arrives |
| NOT BUILT | Planned, no code exists yet |

Nothing in this document is a measured result. No experiment has been run yet. Every number
that looks like a result will come from `scripts/scorecard.py` and will be reported with the
command that produced it.

---

## 1. The mission in plain words

Build software that (1) cleans messy multi-source data, (2) predicts where fire will start and
where it will go, (3) simulates the fire with real physics on a 64 × 64 grid, (4) moves a
limited set of firefighting units around under realistic constraints, (5) decides where those
units should work, (6) shows all of it on an interactive map, and (7) proves with numbers that
its decisions beat a baseline starting from the same conditions.

### 1.1 What is fixed (FACT, from `PS1_1.pdf`)

- Grid 64 × 64 cells, 100 m per cell (6.4 km × 6.4 km), one simulation step = 10 minutes.
- Firefighting units have movement constraints, operational capacity and cooldown periods.
- The core simulation datasets are mandatory. Supplementary historical wildfire datasets are optional.
- The core simulation must work without continuous internet. Software only.
- Baseline and optimised strategies must be compared under identical initial conditions.

### 1.2 How it is judged (FACT)

From the problem statement, eight evaluation parameters:

1. Data quality and preprocessing effectiveness
2. Predictive model performance and validation
3. Accuracy and consistency of simulation logic
4. Resource allocation and coordination efficiency
5. Total burned area and containment time
6. Resource consumption and unit travel distance
7. Adaptability to changing environmental conditions
8. Functional implementation and technical understanding

From the kickoff briefing (team notes): round 1 is judged through the official evaluation
portal and leans on the AI/ML model, innovation, technical complexity, research, relevance to
the problem statement, dataset work and impact. The [final announcement](SUBMISSION.md#final-schedule)
subsequently confirmed 60 teams for re-evaluation. Git
and research data are submitted through the portal with the team ID. The hour-12 mission is a
side quest that a well-aligned design should already be able to solve. 1,250 Adaption credits
are provided, must be used, and carry a special track prize.

From the team lead, after the briefing: **efficiency is what the organisers care about most**,
and the exact metrics will be released.

### 1.3 What we still do not know

| Unknown | Why it matters | What we do meanwhile |
|---|---|---|
| The datasets and their specification | Decide the model inputs, the cleaning work, and whether pretrained models apply | Build against a stand-in terrain generator behind the same interface |
| The released evaluation metrics | Decide what the optimiser's objective weights should be | Track every candidate metric so any weighting can be reported |
| Unit rules: how many, speed, capacity, cooldown | Decide the whole coordination problem | Units are data-driven; our numbers are placeholders in one config |
| Round 1 deadline and upload format | Decides when we freeze | Target a submittable package by 06:00 |
| Adaption credit prices | Decide how large a fine-tune we can afford | Every paid call is priced first with `estimate=True` |

---

## 2. What "efficiency" means here, and how we design for it

The word has three possible meanings in this problem. Until the metrics are released we design
for all three, because they do not conflict.

**Resource efficiency (evaluation parameters 4, 5, 6).** Less burned area and faster
containment using fewer actions and less travel. We will report, for every strategy:

- burned area (ha), value lost (weighted by what is in the cell), containment time, share of runs contained
- actions used, kilometres travelled, unit-hours deployed
- **hectares saved per action** and **hectares saved per unit-kilometre**, measured against the no-intervention run from the same start
- an **efficiency frontier**: the same scenario solved with 2, 3, 4, 6, 8 units, so a judge can see what each extra unit buys and where returns flatten

**Computational efficiency.** The platform must run offline on a laptop and respond while a
person is looking at it. Targets (to be measured, not yet measured): one simulation step in
about a millisecond, a full re-plan in well under a second, the whole 24-hour scenario faster
than a judge can ask the next question. The design choices that make this possible are in
sections 5 and 8: vectorised NumPy, compiled shortest-path and max-flow solvers from SciPy, no
neural network in the control loop.

**Model and data efficiency.** Small models that train in minutes on the data provided,
validated honestly, instead of a large network that cannot be defended. See section 6.

---

## 3. What makes this entry different

Most teams will build a cellular automaton with made-up probabilities, a classifier, and units
that chase the nearest flame. Four things separate FIRELINE from that. All four are DESIGN and
NOT BUILT; they are the reason for the architecture.

1. **One currency for everything: the fire arrival time.** The simulator, the forecast, the
   risk map and the optimiser all speak in "minutes until fire reaches this cell". That makes
   the system consistent by construction, and lets us test the simulator against the forecast.

2. **Containment as a race, solved as a minimum cut.** A containment line is a wall of treated
   cells that separates the fire from everything else. Finding the cheapest wall is a classic
   minimum-cut problem that a computer solves exactly in milliseconds. We add the part that
   makes it a firefighting problem: a cell can only be part of the wall if a unit can get
   there and finish before the fire does. Details in section 8.

3. **Decisions that hold under uncertainty.** The planner does not trust one forecast. It runs
   an ensemble with perturbed wind and plans against the pessimistic arrival time, then
   re-plans every few steps. A wind shift is not a special case; it is the normal loop.

4. **Proof, not a demo run.** Every claim comes from many paired scenarios with confidence
   intervals, and from an ablation that removes one idea at a time to show what each one
   contributes.

We do not claim the min-cut formulation is new to science. A quick literature search today
found graph-theoretic firefighting (the Firefighter and Firebreak problems) and reinforcement
learning approaches, and did not find this exact race-constrained cut used for unit dispatch.
A quick search is not proof of novelty, and the pitch must say "our formulation", not "first ever".

---

## 4. Architecture

```
 core datasets ─┐
 historical     ├─► 1 DATA PIPELINE ─► clean 64×64 layers + weather series + data-quality report
 fire data ─────┘            │
                             ├─► 2 RISK MODEL ─────────► ignition probability per cell
                             │
                             ▼
                    3 FIRE PHYSICS ──► spread rate in 8 directions per cell
                             │
              ┌──────────────┼──────────────────────┐
              ▼              ▼                      ▼
      4 SIMULATOR     5 FORECAST + ENSEMBLE   (calibration against
      (ground truth    (arrival time,           historical fires)
       of the run)      burn probability)
              │              │
              ▼              ▼
      6 UNITS  ◄──── 7 CONTAINMENT OPTIMISER ◄── risk + asset values
              │
              ▼
      8 SCORECARD (baselines vs ours, paired, with confidence intervals)
              │
              ▼
      9 INTERFACE (live map, timeline, what-if controls)   10 BRIEFING COPILOT (Adaption)
```

Planned repository layout:

```
fireline/            Python package: config, physics, landscape, sim, forecast, units, env,
                     policies, mincut, data (loaders + cleaning), risk (models)
scripts/             preprocess.py, train_risk.py, scorecard.py, serve.py
tests/               physics, simulator consistency, units, optimiser
app/                 the web interface
docs/                this plan, references, disclosure, data-quality report
data/                organisers' data (not committed if large), outputs/ for results
```

---

## 5. The fire model

### 5.1 Physics (FACT for the formulas, ASSUMPTION for the fuel values)

Spread rate out of a cell follows the structure of Rothermel's 1972 surface-fire model:

```
R = R0 × (1 + φ_wind + φ_slope)
φ_wind  = C × (β/β_op)^(−E) × U^B            U = midflame wind speed, ft/min
          C = 7.47 exp(−0.133 σ^0.55)   B = 0.02526 σ^0.54   E = 0.715 exp(−3.59e−4 σ)
φ_slope = 5.275 × β^(−0.3) × tan²(slope)
β_op    = 3.348 × σ^(−0.8189)
η_M     = 1 − 2.59 r + 5.11 r² − 3.52 r³     r = fuel moisture / moisture of extinction
```

Fire shape follows Anderson's 1983 ellipse, the one used by FARSITE:

```
length/breadth = 0.936 exp(0.2566 U) + 0.461 exp(−0.1548 U) − 0.397      U in mph
rate at angle θ from the heading direction = R_head × (1 − e) / (1 − e cos θ)
e = sqrt(LB² − 1) / LB
```

Wind and slope are added as vectors: wind pushes downwind, slope pushes uphill, and the fire
heads along the combined direction. All seven constants above were checked today against the
Wildfire Level-Set Solver documentation (the page saved in the project folder), which restates
both models. We have not opened Rothermel's or Anderson's original reports.

**What is not from the papers.** Rothermel computes the no-wind spread rate `R0` from a full
fuel-bed description: fuel load, bed depth, heat content, particle density. The problem
statement names vegetation density and moisture, not a fuel bed. So we use

```
R0 = r_ref × density^k × η_M(moisture)
```

where `r_ref` and `k` are fitted to the historical fire data. This is a deliberate
simplification and the documentation will say so. If the dataset turns out to contain real
fuel-model codes or fuel loads, we switch to the full Rothermel `R0` (the saved page has every
equation needed: reaction intensity, propagating flux ratio, heat of preignition).

**One-line defence for a judge:** "Wind and slope effects use the published Rothermel
equations, fire shape uses Anderson's ellipse as FARSITE does, and the one thing we fit to
data is the base spread rate, because the data does not describe the fuel bed."

### 5.2 Simulation: an arrival-time model (DESIGN)

The usual hackathon simulator is a probabilistic cellular automaton: each burning cell ignites
each neighbour with some probability every step. That has two problems on this grid. A fire
can never move more than one cell (100 m) per 10-minute step, which caps spread at 10 m/min,
slower than a wind-driven grass fire. And its probabilities are not physical quantities, so
they cannot be checked against anything.

FIRELINE stores, for every cell, the exact minute it ignited. Travel time between two
neighbouring cells is distance divided by spread rate (half the distance at the source cell's
rate, half at the target's). Inside one 10-minute step, fire can cross several cells if it is
fast, or a fraction of one cell if it is slow; the fraction is remembered and carried into the
next step. When the wind changes, the distance already travelled is kept and the rest is
travelled at the new rate.

This is the Minimum Travel Time idea used in operational fire modelling. The saved
documentation notes MTT's standard limitation: the spread field is frozen at the start, so
changing wind is not captured. Carrying edge progress between steps is how we avoid that.

Properties we get, each of which becomes a test:

| Property | Test |
|---|---|
| Under constant weather the stepped simulator equals the shortest-path forecast | cell-by-cell comparison, tolerance of floating-point error |
| No wind, flat, uniform fuel gives a symmetric fire | arrival time equal in all four axis directions |
| Downwind is faster than upwind, uphill faster than downhill | ordering of arrival times |
| Wetter fuel is slower, fuel at extinction moisture does not burn | monotonicity |
| Head-fire speed along the wind axis equals the analytic rate | distance / time against the formula |
| Water, rock and treated cells never ignite | mask check |
| Same seed, same result | bit-identical rerun |

**Known limitation, stated up front.** Fire moves between 8 neighbours, so a "circle" is
really an octagon. Geometry gives the worst case: 8.2 % too slow at 22.5° off the grid axes.
If the scorecard shows it matters, the fix is a 16-neighbour stencil.

**Not modelled unless the data supports it:** crown fire, spotting (embers jumping ahead),
fire-generated wind. Spotting is the most likely one to add because it is what defeats
containment lines in reality; the saved page has a probability-based spotting model we can
adapt. It goes in only with a test and a flag in the scorecard.

### 5.3 Calibration (NOT BUILT, needs the historical data)

Fit `r_ref`, `k`, the moisture of extinction and the wind adjustment factor so that simulated
perimeters match observed ones. Measure with intersection-over-union of burned area and with
arrival-time error where timestamps exist. Fit on some fires, report on others. If the
historical data is daily fire masks at coarse resolution, calibration is limited to spread
direction and overall rate, and the documentation will say that.

---

## 6. Predictive intelligence

The problem statement asks for three predictions. Each gets the smallest model that does the job.

### 6.1 Ignition probability (BUILT on public fire records, see section 15c; the text below is the original design)

- **Target:** did a fire start in this cell in this time window.
- **Features:** terrain (elevation, slope, aspect), vegetation density, moisture, weather at
  the time (wind, temperature, humidity, rain, days since rain), distance to roads or
  settlements if given, neighbourhood averages, time of day and season.
- **Models, compared on the same split:** logistic regression (the floor), LightGBM (the
  workhorse), and TabPFN (a pretrained model, see 6.4).
- **Validation that cannot be accused of leakage:** neighbouring cells are near-copies of each
  other, so a random split inflates every score. We split by spatial block and by time: train
  on some regions and earlier dates, test on others.
- **Metrics:** area under the precision-recall curve (ignitions are rare, so accuracy and
  ROC-AUC flatter the model), Brier score and a reliability curve (a probability must mean
  what it says), recall at the top 5 % of cells by risk (what a patrol planner needs).
- **Explanation:** SHAP values, shown per cell in the interface.

### 6.2 Propagation (physics first, learning second)

The forecast is the physics model run forward: a shortest-travel-time solve from the current
fire gives minutes-to-arrival for every cell. An ensemble of 12 to 20 members with perturbed
wind speed and direction gives a burn probability per cell and a cautious arrival time (the
20th percentile across members).

If the historical data has enough paired before/after fire maps, we add a learned correction:
a small convolutional network that takes the physics forecast plus the input layers and
predicts where the physics is wrong. Physics stays in charge of the control loop; the network
is an accuracy upgrade that is switched on only if it beats physics alone on held-out fires.

### 6.3 Vulnerable regions

```
risk(cell) = P(ignition) × P(burns | fire nearby, from the ensemble) × value(cell)
```

Shown as a map layer and used by the optimiser as the cost of letting a cell burn.

### 6.4 Pretrained models: what fits this problem and what does not

The rules allow pretrained models if disclosed. A pretrained model only helps if its input
matches our data. Verdicts:

| Model | What it is | Fits? | Plan |
|---|---|---|---|
| **TabPFN v2** | Pretrained transformer for tabular data; predicts in one forward pass with no training. Published in Nature, January 2025. Built for up to 10,000 rows, 500 features, 10 classes | **Yes** for ignition probability if the training table is small, or on a 10,000-row sample | Benchmark against LightGBM. Use v2 weights (Apache 2.0 with attribution). Later versions are non-commercial licensed; avoid |
| **Chronos-Bolt small** | Pretrained time-series forecaster from Amazon, 48 M parameters, Apache 2.0, zero-shot | **Yes** if the dataset includes weather time series | Forecast wind, temperature and humidity for the planner. Compare with persistence ("tomorrow = today"), which is hard to beat at short range |
| Small U-Net on Next Day Wildfire Spread | Not pretrained; we would train it. The dataset is 18,545 fire events, 11 variables, 64 km × 64 km at 1 km | **Maybe.** The 64 × 64 shape matches our grid, the 1 km scale does not | Only if the organisers' historical data looks like it. No confirmed downloadable checkpoint was found |
| YOLO11 (already cached) | Object detection in photos | **No.** There are no images in this problem | Not used. Would only matter if camera or satellite imagery appears |
| Prithvi burn-scar model, other satellite models | Segment burn scars from multi-band satellite images | **No**, unless satellite bands are in the dataset | Not used |
| DINOv2, CLIP, BioCLIP, CLAP (already cached) | Image and audio encoders | **No** | Not used (those were for Mission 02) |
| **Qwen 3.5 2B via Adaption** (0.8B is not offered by the live API) | Small language model we fine-tune | **Yes**, for the briefing copilot | Section 10 |

Decision rule: a pretrained model enters the product only if it beats the simple alternative
on held-out data. Using one that loses, just to say we used one, would cost marks on
"predictive model performance and validation" and on "technical understanding".

A strong hint, not a fact: the organisers' "supplementary historical wildfire datasets" may be
derived from Next Day Wildfire Spread. Its patches are exactly 64 × 64 and its variable list
(elevation, wind direction, wind speed, temperature, humidity, precipitation, drought index,
vegetation, population density, energy release component, previous fire mask) lines up with
the problem statement. If that is what arrives, we already know its structure and its quirks
(uncertain-label pixels, fires centred in the patch).

---

## 7. Data pipeline (checks and report BUILT, see section 15c; the text below is the original design)

One command, `python scripts/preprocess.py`, from raw files to model-ready layers. It writes
a data-quality report that is itself a deliverable.

| Problem named in the PS | What we do | What the report shows |
|---|---|---|
| Missing values | Spatial layers: fill from neighbouring cells, and keep a "was missing" mask. Time series: interpolate short gaps, flag long ones. Never fill a target label | Count and map of filled cells per layer |
| Duplicate records | Exact duplicates dropped. Near-duplicates (same place and time, different values) resolved by a stated rule: most recent, or median | Rows removed, rule used |
| Inconsistent measurements | Detect units from value ranges (m/s against km/h, °C against K or °F, percent against fraction, degrees against radians, wind "from" against "to"). Convert to one standard. Range checks against physical limits | Before/after histograms, list of conversions |
| Heterogeneous formats | One loader per format (CSV, JSON, GeoTIFF, NetCDF, Excel), all producing the same in-memory structure | Schema table |
| Spatial integration | Reproject and resample everything onto the 64 × 64, 100 m grid. Continuous layers by averaging, categories by majority | Alignment check image |
| Temporal integration | Align everything to the 10-minute clock; interpolate hourly weather; never use future information | Timeline coverage chart |
| Feature engineering | Slope and aspect from elevation, wind-slope alignment, moisture deficit, neighbourhood statistics, distance transforms | Feature list with definitions |

Reproducibility: fixed random seeds, a hash of the raw inputs and of the outputs in the
report, pinned package versions (`requirements.txt`, `constraints.txt`).

Until the data arrives, the simulator runs on `synthetic_landscape(seed)`: hills, patchy
vegetation, drier ridges, a river with a gap, one settlement. It exists so everything else can
be built and tested. No result from it will be presented as a result about the mission data.

---

## 8. Firefighting units and the containment optimiser

### 8.1 Units (DESIGN, with ASSUMPTION numbers)

Each unit has a type, a speed (cells per step), a capacity (actions before it must stop), a
cooldown (steps out of action while it rests or refills), and a position. Placeholder fleet
until the spec arrives:

| Type | Speed | Capacity | Cooldown | Notes |
|---|---|---|---|---|
| Ground crew | 3 cells/step (1.8 km/h) | 12 actions | 2 steps | Walks around flames and water; can retreat while cooling down |
| Helicopter | 15 cells/step | 2 drops | 4 steps | Flies straight; cooldown stands for the refill trip |

One action treats one 100 m cell. On an unburned cell it creates fireline (the cell can no
longer ignite). On a burning cell it extinguishes (the cell stops spreading fire). Ground
units cannot enter flaming cells; a unit caught by fire is recorded as a burnover, which every
strategy is scored on. Movement uses shortest paths on the grid, recomputed each step because
the fire changes what is passable.

All of this lives in one config object. When the organisers' rules arrive, we change numbers,
not code.

### 8.2 Why this is hard, and what others do

Deciding where to place defenders against a spreading fire on a graph is the Firefighter
problem, introduced by Hartnell in 1995. It is NP-hard even on trees where every node has at
most three neighbours, and hard to approximate. The related Firebreak problem is NP-complete
on bipartite graphs. So no method finds the perfect dispatch on a 4,096-cell grid in real time.

Published approaches we looked at today: cell-based fire simulators built for planning
(Cell2Fire), and reinforcement learning with single or multiple agents (SimFire/SimHarness, a
graph-network multi-agent method, WARP-CA). Reinforcement learning needs long training, is
hard to explain to a judge, and tends to break when rules change at hour 12. We are not using
it for the main controller.

### 8.3 Our method: race-constrained minimum cut (DESIGN, NOT BUILT)

**Step 1 — Forecast the fire.** From the current fire and current wind, compute
minutes-to-arrival for every cell, using the cautious ensemble value.

**Step 2 — Forecast the units.** For every unit, compute minutes to reach every cell,
including any cooldown it is serving.

**Step 3 — Mark where a wall can be built.** A cell is eligible if some unit can reach it and
treat it before the fire arrives, with a safety margin.

**Step 4 — Find the best wall.** Build a network: the fire is the source, every cell that
could burn is a node, neighbours are connected. Cutting an eligible cell (treating it) costs
`λ`. Letting a cell burn costs its value. The minimum cut of this network is the set of cells
to treat that minimises

```
value of everything that burns  +  λ × number of cells treated
```

It automatically uses rivers, roads, the map edge and line already built, because those cost
nothing. It automatically closes diagonal gaps, because fire spreads diagonally in the network.
`λ` is the exchange rate between effort and area: how many hectares we accept losing to save
one cell of work. That is the efficiency dial, and it will be set from the released metrics.

**Step 5 — Check the crews can actually build it.** Eligibility in step 3 treats each cell on
its own. A wall of 60 cells cannot be built by four crews if they are all needed at once. So
we schedule it: cells in order of how soon the fire arrives, each given to the unit that can
finish it earliest, tracking travel, capacity and cooldown. If any cell would be finished too
late, the wall is infeasible.

**Step 6 — Step back until it is feasible.** We solve steps 3 to 5 for a series of stand-off
times: give up everything the fire reaches in the next 20 minutes, then 40, 60, 90, 120 and so
on. A larger stand-off means a longer wall but more time to build it. We take the tightest
wall the schedule says can be finished. If none can, we take the one that protects the most
value and keep re-planning.

**Step 7 — Re-plan.** Every three steps (30 minutes), and immediately if the wind changes or a
target cell burns, the whole procedure runs again from the true current state. Line already
built is reused because it is free in the cut.

**One-line defence for a judge:** "We forecast where the fire will be, forecast where our
crews can be, and solve for the cheapest wall they can finish before the fire gets there. When
the wind shifts, we solve it again."

Implementation notes: shortest paths with `scipy.sparse.csgraph.dijkstra`, minimum cut with
`scipy.sparse.csgraph.maximum_flow`, both compiled. Planned upgrade if travel distance needs
improving: hand the chosen wall to OR-Tools as a vehicle-routing problem with time windows.

### 8.4 What could go wrong with it

| Risk | Sign | Response |
|---|---|---|
| Plans flip between re-plans and waste work | High share of line cells that end up not on the final wall | Discount cells from the previous plan; reuse of built line is already free |
| Wall hugs the fire too tightly and gets overrun | Burnovers, breached line | Larger safety margin; plan against a more pessimistic ensemble quantile |
| The greedy schedule says infeasible when a better order exists | Stand-off larger than needed | OR-Tools routing |
| Fire too fast to enclose at all | No feasible wall | Fall back to protecting high-value cells and attacking the slow flanks |
| Spare units stand idle after the wall is done | Low utilisation | Use them to extinguish slow-moving edges inside the wall, which reduces burned area further |

### 8.5 Baselines (same units, same rules, same scenarios)

- **No intervention.** What the fire does alone. The reference for "hectares saved".
- **Nearest flame.** Every unit goes to the closest burning edge cell and puts it out. This is
  what a simple reactive agent does and what most teams will build.
- **Ours.**

If Nearest Flame beats us on some scenario class, that goes in the report, and we find out why.

---

## 9. Evaluation protocol

- **Paired runs.** Every strategy sees the same terrain, ignition point, weather and units,
  from the same random seed. Differences are computed per scenario, then averaged.
- **Many scenarios.** At least 30 seeds per condition to start. Confidence intervals by
  bootstrap over scenarios.
- **Conditions.** Calm, steady wind, wind shift mid-run, second ignition mid-run, a unit lost
  mid-run, dry against moist fuel.
- **Metrics per run.** Burned area, value lost, contained yes/no, containment time, actions
  used, travel distance, unit-hours, burnovers, hectares saved per action, hectares saved per
  kilometre, planning time per step.
- **Uncontained runs.** If a fire is still spreading at the end, containment time is reported
  as "not contained", never silently averaged in as the end time.
- **Ablations.** Ours without the ensemble; without re-planning; without the feasibility
  check; with λ at several values. Each row shows what that idea is worth.
- **Efficiency frontier.** Burned area against number of units, for each strategy.
- **Model validation.** Section 6.1 metrics on spatially and temporally held-out data.
- **Simulator validation.** Section 5.2 tests, plus calibration error against historical fires.
- **Runtime.** Measured on this laptop, CPU model stated.

Everything comes from one command and lands in `outputs/` as a table and charts, so a judge
can rerun it.

---

## 10. Adaption credits

### 10.1 What the platform is (FACT, from docs.adaptionlabs.ai and the logged-in dashboard)

Adaption is a data and training platform for **language models**. It has two products:

- **Adaptive Data** takes a dataset (CSV, JSON, Parquet, or documents such as PDF and HTML),
  maps prompt and completion columns, optionally deduplicates, rephrases, adds reasoning
  traces, augments or translates, and then scores quality before and after on a 0–10 scale.
  It can also invent a dataset from a text description (up to 5,000 rows per request on the
  free plan).
- **AutoScientist** fine-tunes a model on that dataset in a loop of up to 5 iterations and
  lets us download the best checkpoint as a LoRA adapter. Supported base models include
  Qwen 3.5 0.8B, Gemma 3 4B and Mistral 7B according to the documentation (the live API list
  differs, see 10.2). An instruction fine-tune needs at least 1,000 rows.

The dashboard is empty: no datasets, no runs. Credit prices are not in the pages read; the API
has an `estimate=True` option that prices a request without running it. Adaption also offers
a Claude plugin and an MCP server that sign in through the browser without an API key.

It is not a tool for tabular or geospatial models. It cannot train our ignition model or our
simulator. Using it well means finding the part of this problem that is a language task.

### 10.2 Our use: the Incident Briefing Copilot (steps 1 and 5 built; step 2 running; 3 and 4 not started; hosted inference added, see 15f)

Status at 19:20 on 19 Dec: 2,513 situation-and-briefing pairs generated and uploaded; the
Adaptive Data run was launched at about 18:32 for an estimated 26 credits and 42 minutes and
had not reported any processed rows 50 minutes later. The number check (step 5) is built and
tested. The dataset in the repository was generated before the later planner and scenario
fixes, so re-running the generator now gives different rows.

A decision-support platform is only useful if a commander can understand why it recommends
something. The optimiser outputs cells and numbers. A briefing turns that into words:

> "Fire is 3.1 km west of the settlement, heading east at 4 m/min under a 5 m/s westerly.
> Crews 1 and 2 are building 1.4 km of line along the ridge, 55 minutes ahead of the front.
> Helicopter holds the northern flank. If the wind backs to the north-west, the line is
> flanked in about 40 minutes; Crew 3 is positioned for that."

Pipeline:

1. **Generate the dataset from our own simulator.** Run a few thousand scenarios. At sampled
   moments, write the situation as structured text (fire position, speed, wind, units, the
   plan, forecast risks) and a reference briefing produced by a deterministic template from
   the true numbers. Every number in every briefing is therefore correct by construction.
2. **Adaptive Data.** Upload the pairs. Use it to deduplicate, diversify the wording and add
   reasoning traces, with a Blueprint instruction that forbids any number not in the prompt.
   Record the before/after quality score it reports.
3. **AutoScientist.** Fine-tune the smallest model the live API offers. The documentation
   lists Qwen 3.5 0.8B, but the account's model list does not: the smallest trainable model
   is `Qwen/Qwen3.5-2B`. Two billion parameters is about 4 GB at half precision, which does
   not fit the laptop's 4 GB GPU comfortably, so offline use needs 4-bit quantisation or the
   CPU. NOT TESTED yet. Price the run first.
4. **Run it offline.** Download the adapter, load it locally with the base model, generate the
   briefing for the current state in the interface.
5. **Guardrail.** Every number in a generated briefing is checked against the simulator state.
   If any number does not match, the interface shows the template briefing instead. The model
   never gets to state a figure the simulator did not produce.

Why this is a good use of the credits: it is a real language task inside the problem, the
training data is something only our simulator can produce, the result runs offline, and there
is a measurable before/after (the platform's quality score, plus our own number-accuracy check
on held-out situations).

What it does not do: it makes no decisions. Remove it and the platform still works. That
matters for the offline requirement and for the demo.

### 10.2a Second pass through the platform (19 Dec, about 17:50) — FACT unless marked

Read in the logged-in app and the documentation:

- **Balance: 1,000 credits, free plan, 1 credit = $1, credits do not expire.** The briefing said
  1,250; the extra 250 are not on the account yet.
- Free plan includes every feature but lists "public export"; the paid plan adds "private
  export" and "data not used for training". Treat anything uploaded as non-private. Our
  simulator-generated data is fine; nothing personal goes up.
- A third product, **Inference Stacks**: hosted models behind an API, with file search over
  our datasets, web search, code execution, memory and connectors. A stack is created in the
  app and called from code. Some models accept images. Prices are per million tokens, for
  example `qwen4-35b-a3b` at 0.06 credits in and 0.36 out, `gemma-4-31b-it` at 0.09 and 0.34.
  At those prices text generation is close to free against a 1,000-credit balance.
- **Expand**: augment from a curated pool, generate similar rows, translate, localise.
- **Documents to dataset**: PDFs, HTML, spreadsheets and slide decks are extracted into rows.
- **Visualize Data**: charts from a dataset through chat.
- **MCP server and Claude plugin**: lets an assistant run datasets and training directly,
  signing in through the browser.
- Not priced anywhere we read: an adaptation run and a fine-tune. Both support `estimate=True`.

What this adds to the plan (DESIGN):

1. Use a hosted model as the **teacher** that writes varied briefings from the simulator's
   structured state. Cheap, and it gives the fine-tune better targets than a template.
2. **Tamil and Hindi briefings** through translate/localise, for field crews in the Nilgiris.
   Supported languages not yet checked.
3. An online **"ask the copilot"** panel backed by a stack with file search over our own
   documentation and results. Online only, so it is an extra, never part of the core.
4. Turn the problem statement and fire-behaviour reference pages into a small question-answer
   dataset so the copilot knows the doctrine.

### 10.3 What is needed and what could stop it

- A way for the tools to reach the account. Two options: the team lead creates an API key in
  the Adaption app and sets it as the `ADAPTION_API_KEY` environment variable in their own
  terminal (it must not be pasted into chat or committed), or installs the Adaption plugin in
  Claude and signs in.
- Training time is unknown. Fine-tunes can take from minutes to hours. The dataset should go
  up **tonight**, as soon as the simulator and optimiser can generate it, so training runs
  while we build the interface.
- The base model must be downloaded while we have internet. Its exact size is not verified.
- If the credits do not cover a fine-tune, the fallback is Adaptive Data alone: the improved
  dataset and its quality report, with the template briefing in the product.

---

## 11. Interface (first version BUILT, see section 15e; the text below is the original design)

A local web application; nothing loads from the internet at run time.

- **Map.** Terrain, vegetation, fire (burning, burned out), predicted arrival contours,
  burn-probability cone, risk layer, built line, planned line, units with their paths.
- **Timeline.** Play, pause, scrub through the run.
- **What-if controls.** Change wind speed and direction, drop a new ignition, remove a unit,
  then watch the re-plan. This is the adaptability evidence a judge can trigger by hand.
- **Compare.** The same scenario under baseline and under our strategy, side by side, with
  the metric gap counting up.
- **Explain.** Click a cell: why is it risky (SHAP), when does fire arrive, who is assigned to
  it and by when. The briefing panel.
- **Scorecard.** The aggregate results table and efficiency frontier.

Stack: Python core and FastAPI server; React front end built once and served locally. A
visual direction and design tokens are set before any interface code is written.

---

## 12. Schedule

Hour 12 of the hackathon is 04:00. The side quest lands then, so the system must be stable
before it, not after.

| When | What | Done means |
|---|---|---|
| 17:30 – 19:30 | Simulator, forecast, units, baselines, tests | Tests pass; no-intervention and nearest-flame runs complete |
| 19:30 – 21:30 | Min-cut optimiser, scorecard | First paired comparison table on stand-in terrain |
| as soon as data lands | Data pipeline, risk model, calibration | Quality report; held-out model metrics |
| 21:30 – 22:30 | Generate briefing dataset, upload to Adaption, price and start the fine-tune | Run started, credits spent recorded |
| 22:30 – 02:30 | Interface | Live map, timeline, what-if, compare |
| 02:30 – 04:00 | Hardening, full offline run with Wi-Fi off | End-to-end demo with no network |
| 04:00 – 06:00 | Side quest | Solved inside the existing architecture |
| 06:00 – 08:00 | Round 1 package: repository, documentation, results, research data | Submitted through the portal |
| 08:00 – 13:00 | Polish, ablations, slides, rehearsal | Presentation run twice with a timer |
| 14:00 | Feature freeze | Only fixes after this |
| 15:30 | Final submission | 30 minutes of slack before 16:00 |

If the data arrives late, the data work takes priority over the interface, because four of the
eight evaluation parameters depend on it.

---

## 13. Rules, disclosure and risks

**Rules.** The project is built during the event; the git history starts at 16:50 on 19 Dec.
Open-source libraries, public datasets, pretrained models and AI tools are allowed if
disclosed. `docs/DISCLOSURE.md` will list all of them.

**Disclosure list so far.**
- AI development tool: Claude Code (Anthropic), used for research, code and documentation.
- Libraries: NumPy, SciPy, pandas, scikit-learn, LightGBM, SHAP, OR-Tools, FastAPI, and
  others as they are used.
- Pretrained models: none in use yet. Candidates are in section 6.4.
- Platforms: Adaption (sponsor credits).
- Reference material: Wildfire Level-Set Solver documentation (equations cross-checked).

**Project risks.**

| Risk | Mitigation |
|---|---|
| Dataset arrives late or in an unexpected shape | Everything upstream of the loader is behind one interface; stand-in terrain keeps work moving |
| Unit rules differ from our placeholders | Units are configuration |
| The optimiser does not beat the baseline | We find out at 21:30, not at 15:00. Fallbacks in 8.4 |
| Side quest needs something we did not build | The what-if controls already cover wind shift, new ignition and lost unit |
| Demo fails live | Offline rehearsal at 02:30; a recorded run as backup |
| Team cannot explain a part | One-line defences in this file; nothing ships that is not understood |

---

## 14. Sources

Opened and read today (19 Dec 2026):

- Problem statement `PS1_1.pdf` and team kickoff notes (in the project folder).
- Wildfire Level-Set Solver, Mathematical Models (Rothermel, Anderson, MTT, Byram, spotting):
  https://hgopalan.github.io/wildfire_levelset/mathematical_models.html — also saved locally by the team.
- Adaption documentation: https://docs.adaptionlabs.ai/ (overview, Adaptive Data,
  AutoScientist, supported models, FAQ, Claude plugin, getting started).
- Next Day Wildfire Spread, Huot et al., IEEE TGRS 2022: https://ar5iv.labs.arxiv.org/html/2112.02447

From search-result summaries today (the original was not opened; treat as leads and re-check
before quoting in the presentation):

- TabPFN v2, Nature 637, 319–326 (2025): https://pubmed.ncbi.nlm.nih.gov/39780007/ — licence notes: https://pypi.org/project/tabpfn
- Chronos-Bolt small model card: https://huggingface.co/amazon/chronos-bolt-small
- Firefighter problem complexity: https://arxiv.org/pdf/1310.2322 — Firebreak problem: https://ar5iv.labs.arxiv.org/html/1901.07842
- Cell2Fire: https://arxiv.org/abs/1905.09317
- SimFire and SimHarness: https://arxiv.org/abs/2311.15925
- Multi-agent RL for wildfire resources: https://arxiv.org/abs/2204.11350 — WARP-CA: https://arxiv.org/abs/2407.02613

Looked for and not confirmed:

- A downloadable pretrained checkpoint for next-day wildfire spread. Leads exist; none verified.
- Constants of the Alexandridis et al. (2008) cellular-automaton model. Not used.
- Finney's (2002) minimum travel time paper. The method is described in the level-set
  documentation; the original paper was not found by search.
- Suppression limits by flame length (the "hauling chart"). Known from general knowledge, not
  checked today, and needs fuel load we may not have. Not used unless verified.

---

## 15. Build log and measured results (19 Dec, 18:45)

Everything in this section was measured on **generated stand-in terrain with placeholder unit
rules**. It shows the method works; it is not a result about the mission data.

**Built and tested (18 tests pass, `python -m pytest tests`):** physics, arrival-time
simulator, shortest-path forecast and wind ensemble, units and environment, two baselines, the
min-cut planner, briefing generator and its number check, ember spotting, safety retreat.

**Changes made while building, and why:**

- *Direct attack has a limit.* One action instantly putting out the head of a fire made the
  reactive baseline unbeatable and is not realistic. A unit can now extinguish a burning edge
  cell only if that edge is advancing slower than the unit's limit (crew 1.5 m/min, helicopter
  4 m/min; ASSUMPTION). Intensity is proportional to spread rate, so heads are too hot and
  flanks and rear are workable.
- *The cut mixes both tactics.* Burning edge cells that are weak enough and close enough are
  cuttable too, so one optimisation decides where to extinguish and where to build line.
- *"Contained" means enclosed.* A fire is contained once it can reach at most 20 more cells
  however long it burns. Final area counts what is sealed inside the line as lost.
- *Extinguished cells pass no fire* in the forecast (a bug found by a failing run, now a test).
- *Ember spotting.* Intense cells throw embers downwind (Albini lofting form). A 100 m line no
  longer stops a head fire in strong wind. The planner adds the ember jumps to its network, so
  the cut builds thicker line where it is needed.
- *Safety retreat,* applied to every strategy alike: a ground unit standing where the fire
  will be this step moves to the safest cell within one move.
- *Strong-wind fixes (18:45), each found by tracing a losing run:*
  - Units an hour's travel away may now be planned onto a direct attack (was: only units
    already next to the fire). Before this, a planner with distant crews could only choose
    line building, and in strong wind an ember-proof line is three to four cells thick, so it
    built dozens of cells of line around a fire the baseline put out with six actions.
  - Attacks are scheduled fastest edge first. Only the helicopter can put out a fast head, and
    it was spending its two drops on flank cells that any crew could handle.
  - The wind ensemble uses the same perturbations at every re-plan. Plans used to flip between
    re-plans because the random draws changed, not because the fire did.
  - Scenario bug: one seed ignited the fire on the cell where the units are stationed, which
    was being counted as crews caught by fire. Ignitions are now at least 600 m from the station.

*The two tables below were measured at 18:45, before the audit in section 15b changed the
safety rule, the ember draw and the containment test. They are kept as the record of that
stage. The current numbers are in section 15b.*

**Scorecard v3** (`python scripts/scorecard.py --seeds 20 --conditions steady windshift
second_ignition severe`; 240 paired runs, 4 crews + 1 helicopter, spotting on, after the
strong-wind fixes; mean final area):

| Condition | No intervention | Nearest flame | Min-cut | Min-cut vs nearest flame (95 % CI) | Better / worse |
|---|---|---|---|---|---|
| Steady wind | 177.8 ha | 9.6 ha | 6.2 ha | 3.4 ha less (0.7 to 7.1) | 5 / 1 of 20 |
| Wind shift | 310.0 ha | 16.4 ha | 5.0 ha | 11.3 ha less (1.2 to 26.8) | 6 / 0 |
| Second ignition | 281.9 ha | 19.0 ha | 9.4 ha | 9.5 ha less (2.8 to 16.9) | 7 / 2 |
| Strong wind, late call-out | 208.8 ha | 28.8 ha | 19.8 ha | 9.1 ha less (−0.5 to 21.2) | 10 / 2 |

Resources used per run (nearest flame → min-cut): actions 9.6 → 12.3, 15.6 → 10.5, 18.8 → 19.0,
26.8 → 21.8; travel 8.0 → 5.6 km, 10.4 → 4.3 km, 16.7 → 9.2 km, 17.9 → 12.9 km. Containment
time 180 → 155 min, 226 → 152 min, 363 → 292 min, 306 → 261 min. No unit is caught by fire in
any run. Planning takes 22 to 32 ms per re-plan; a full run takes under a second.

Before the fixes (scorecard v2, same seeds) strong wind was 8 better / 7 worse and one
scenario counted a crew as caught by fire.

**Same scorecard on 60 scenarios per condition** (720 paired runs, 364 s; `--seeds 60`):

| Condition | No intervention | Nearest flame | Min-cut | Min-cut vs nearest flame (95 % CI) | Better / worse of 60 |
|---|---|---|---|---|---|
| Steady wind | 188.4 ha | 11.6 ha | 5.3 ha | 6.3 ha less (3.1 to 10.3) | 18 / 1 |
| Wind shift | 309.2 ha | 20.2 ha | 4.3 ha | 15.9 ha less (6.6 to 27.6) | 17 / 1 |
| Second ignition | 277.6 ha | 20.9 ha | 7.8 ha | 13.1 ha less (7.5 to 19.4) | 21 / 4 |
| Strong wind, late call-out | 230.6 ha | 47.0 ha | 33.6 ha | 13.5 ha less (3.1 to 26.4) | 33 / 9 |

With 60 scenarios every interval excludes zero. Min-cut also uses fewer actions (9.8, 7.9,
14.6, 27.0 against 11.4, 17.5, 20.6, 39.8), less travel (5.2, 3.9, 8.5, 16.3 km against 9.4,
10.7, 17.9, 18.9 km) and contains sooner (136, 130, 299, 271 min against 208, 225, 390, 332).
Area saved per action against no intervention: 18.8, 38.6, 18.4, 7.3 ha for min-cut and 15.5,
16.6, 12.5, 4.6 ha for nearest flame.

### Real Nilgiris data (19 Dec, 19:05)

Fetched once with `python scripts/fetch_real_data.py`, cached in `data/real/` (4.2 MB), read
offline from then on. Four sites of 64 x 64 cells at 100 m:

| Site (centre) | Elevation | Mean slope | Land cover (largest shares) | Afternoon wind, median / max | Afternoon humidity, median |
|---|---|---|---|---|---|
| Masinagudi (11.570 N, 76.640 E) | 683 to 1,050 m | 4° | grass 54 %, tree 40 %, shrub 4 % | 3.3 / 5.9 m/s | 31 % |
| Ooty (11.405 N, 76.725 E) | 1,945 to 2,629 m | 14° | tree 55 %, grass 28 %, built-up 12 % | 2.6 / 6.0 m/s | 48 % |
| Coonoor (11.345 N, 76.795 E) | 975 to 2,118 m | 15° | tree 66 %, grass 22 %, built-up 11 % | 2.6 / 4.5 m/s | 54 % |
| Mukurthi (11.380 N, 76.530 E) | 1,300 to 2,540 m | 19° | tree 53 %, grass 43 %, water 4 % | 1.2 / 3.9 m/s | 58 % |

- FACT (providers' data): elevation from Copernicus DEM GLO-30; land-cover class per 10 m
  pixel from ESA WorldCover 2021; hourly weather for January to April 2017 to 2024 from the
  Open-Meteo archive (ERA5), 23,088 rows per site with no missing values.
- ASSUMPTION (our mapping, `fireline/realdata.py`): vegetation density and fuel moisture per
  land-cover class, extra drying on slopes facing the afternoon sun, a fully built-up cell
  worth 25 ordinary cells, water impassable, units stationed in the most built-up block.
- Fuel moisture responds to humidity through the Nelson (2000) form given in the level-set
  documentation. Its absolute level looked too wet to us and we could not check the original
  paper, so only the difference from each site's typical afternoon is used.
- Limits: the weather grid is tens of kilometres wide, so it does not see valley and ridge
  winds; recorded winds are light (afternoon maximum 6 m/s), far below the 9 to 13 m/s used
  in the generated strong-wind scenarios. The site centres were picked by us without a map check
  of the area; the data confirms the terrain (the Ooty site reaches 2,629 m, Doddabetta is
  2,637 m) but the place names are labels, not surveyed boundaries.
- Still missing: historical fire records. NASA FIRMS needs an account key, which we do not have.

Results on these sites are in section 15b.

**Known weaknesses as listed at 18:45 (the current list is in section 15b):**

- Strong wind is where we are weakest: worse than nearest flame in 9 of 60 scenarios, and the
  interval is wide (3.1 to 26.4 ha) because the gain is carried by a few large fires.
- The strong-wind losses traced so far are fires that were already about 50 ha when the units
  were called out. The planner hedges with line ahead of a head that then dies on its own,
  and ends 1 to 6 ha behind plain direct attack. The other losses have not been traced.
- The result for a large fire changes with the planner's ensemble seed (70 to 105 ha on the
  same scenario). Small and medium fires are stable.
- The reactive baseline also contains nearly every fire, so the scenarios are still too easy
  to separate the strategies sharply. Harder cases are needed.
- On the 20-scenario set our planner uses more actions than the baseline in steady wind (12.3
  against 9.6); on the 60-scenario set it uses fewer (9.8 against 11.4).
## 15b. Audit of our own work (19 Dec, 19:30)

A review of everything built so far, looking for mistakes, shortcuts and waste.

**Defects found and fixed in this audit**

| # | Defect | Effect | Fix |
|---|---|---|---|
| 1 | The safety retreat looked one step ahead with the simulator's own ember random numbers, so units knew where embers would land | Unrealistic, and it hid a real hazard | The look-ahead now ignores embers; a unit standing in flames steps out |
| 2 | Real-weather windows starting on 30 April ran past the end of the season table into 1 January of the next year | About 2 % of candidate start hours used spliced weather | A window must be 18 unbroken hours |
| 3 | "Contained" was judged in the current weather | A fire lying down in damp night air could be counted as contained, and the run ended early | Judged under the driest conditions seen so far in the run |
| 4 | Whether an ember caught depended on a random number tied to the landing cell | A cell that failed to catch once could never catch from any later ember | The number belongs to the ember |
| 5 | The planner itself had no tests | A broken cut could have gone unnoticed | Three planner tests: the cut seals the fire, runs are repeatable, end-to-end result |
| 6 | The retreat check stepped a copy of the simulator every step for every run | Wasted about half the simulation time | Only done when a ground unit is within 600 m of flames |
| 7 | The scorecard ran one scenario at a time | 6 minutes per 720 runs | `--jobs N` runs scenarios in parallel (timings are only valid with `--jobs 1`) |
| 8 | Plan sections still named a 0.8B model the live API does not offer | Document disagreed with reality | Corrected in sections 6.4 and 10 |
| 9 | The wind ensemble was on by default without ever being tested against the plain forecast | It cost burned area and planning time | Ablation run, then switched off by default (see below) |

**Known shortcomings, not fixed (with the intended fix)**

1. *Forest burns faster than grass in our model.* Spread rate rises with vegetation density,
   and we map tree cover to the highest density. Real surface fire runs faster in grass than
   under closed canopy. Fix: a spread-rate parameter per land-cover class (standard fuel
   models), fitted to the organisers' fire records.
2. *The base spread rate is not calibrated.* `r_ref`, the moisture of extinction, the ember
   parameters and every unit rule are our assumptions. Fix: fit to the hour-12 dataset.
3. *The baseline is simple.* Nearest flame is a fair reactive baseline but not a strong one.
   Fix: add a second baseline (line built at a fixed stand-off) so the comparison has two
   reference points.
4. *Delayed direct attack is planned optimistically.* The cut counts today's edge cells as
   cut although the edge will have moved when a travelling unit arrives. Re-planning every
   step corrects it, but the predicted loss is too low until then. Fix: a short forward
   simulation of the candidate plan before committing.
5. *Weather is coarse.* One reanalysis grid cell covers each whole site and winds are light
   (afternoon maximum 6 m/s). Elevation is a surface model, so tree canopy is included in it.
6. *The fuel-moisture formula is unverified* in absolute level (see `fireline/realdata.py`).
7. *The planner assumes today's wind persists.* It hedges with an ensemble but does not use
   a forecast of the daily cycle. Fix: feed it the recorded next hours as a forecast.
8. *The briefing dataset in the repository predates the later fixes*, and the paid Adaption
   run on it had not reported progress when this was written.
9. *Not started:* data-cleaning pipeline and data-quality report, the predictive risk model
   and its validation, the interface, the unit-loss adaptability test, slides.

**Decision taken from the ablations: the wind ensemble is switched off by default.** We had
listed it as a strength. Measured on 240 generated and 240 real-terrain pairs, the planner
without it burned less (1.8 ha, 95 % CI 0.6 to 3.4, on generated terrain; 0.7 ha, CI 0.3 to
1.0, on real terrain) and planned four times faster. The reason is plain once seen: in every
scenario the planner already knows the current wind exactly, so insurance against wind error
only costs ground. It stays in the code as an option for the day forecasts carry real error.
The stand-off feasibility sweep makes no measurable difference to area (tie on both sets); it
is kept because fewer units were caught by fire with it on real terrain (2 runs against 6).

**Current results (audited code, plain forecast).** Commands:
`python scripts/scorecard.py --seeds 60 --conditions steady windshift second_ignition severe --ablations --jobs 12`
and `python scripts/scorecard.py --sites masinagudi ooty coonoor mukurthi --seeds 20 --ablations --jobs 12`.
4 crews + 1 helicopter, ember spotting on, mean final area.

Generated terrain, 60 scenarios per condition:

| Condition | No intervention | Nearest flame | Min-cut | Min-cut vs nearest flame (95 % CI) | Better / worse | Actions | Travel | Time to contain | Area saved per action |
|---|---|---|---|---|---|---|---|---|---|
| Steady wind | 187.9 ha | 10.8 ha | 5.3 ha | 5.6 ha less (2.9 to 8.9) | 19 / 0 | 10.8 → 9.6 | 9.4 → 5.2 km | 205 → 137 min | 16.3 → 18.9 ha |
| Wind shift | 307.7 ha | 19.4 ha | 4.0 ha | 15.4 ha less (7.3 to 25.0) | 17 / 1 | 17.1 → 7.2 | 11.1 → 3.9 km | 228 → 124 min | 16.8 → 41.9 ha |
| Second ignition | 276.8 ha | 20.3 ha | 7.8 ha | 12.6 ha less (6.9 to 19.1) | 22 / 3 | 20.1 → 14.4 | 17.8 → 8.4 km | 389 → 310 min | 12.8 → 18.7 ha |
| Strong wind, late call-out | 231.2 ha | 53.9 ha | 27.7 ha | 26.2 ha less (12.3 to 43.0) | 37 / 4 | 43.5 → 26.4 | 19.2 → 16.4 km | 332 → 283 min | 4.1 → 7.7 ha |

Real Nilgiris terrain and recorded weather, 4 sites x 20 scenarios per condition:

| Condition | No intervention | Nearest flame | Min-cut | Min-cut vs nearest flame (95 % CI) | Better / worse of 80 | Actions | Travel | Time to contain | Area saved per action |
|---|---|---|---|---|---|---|---|---|---|
| Afternoon drier than typical | 117.1 ha | 11.2 ha | 6.2 ha | 5.0 ha less (2.3 to 8.4) | 31 / 8 | 10.6 → 7.2 | 11.3 → 7.2 km | 192 → 147 min | 10.0 → 15.4 ha |
| Worst 5 % of recorded afternoons | 224.0 ha | 41.8 ha | 19.3 ha | 22.5 ha less (17.0 to 28.6) | 64 / 8 | 34.3 → 20.2 | 20.8 → 15.7 km | 335 → 213 min | 5.3 → 10.1 ha |
| Two fires | 161.1 ha | 15.3 ha | 7.7 ha | 7.5 ha less (3.3 to 12.9) | 33 / 9 | 14.2 → 9.0 | 17.6 → 10.5 km | 320 → 292 min | 10.3 → 17.1 ha |

In the columns with an arrow the first number is nearest flame and the second is min-cut.
Value lost on real terrain (settlements weighted) averages 30.0 for nearest flame and 13.2
for min-cut. By site the gain is largest at Masinagudi and smallest at Mukurthi; at Ooty on
ordinary dry afternoons the two strategies are level.

Fleet size (generated terrain, 30 scenarios, strong wind; mean final area):

| Crews (+1 helicopter) | Nearest flame | Min-cut | Difference (95 % CI) |
|---|---|---|---|
| 2 | 53.6 ha | 50.3 ha | 3.3 ha (−16.6 to 23.5), not distinguishable |
| 4 | 40.6 ha | 21.6 ha | 19.0 ha (4.3 to 39.9) |
| 6 | 36.5 ha | 18.8 ha | 17.7 ha (8.6 to 28.2) |
| 8 | 33.3 ha | 17.7 ha | 15.7 ha (7.1 to 25.9) |

Min-cut with 4 crews (21.6 ha) burns less on average than nearest flame with 8 (33.3 ha);
this compares means across runs and has no interval of its own yet. With only 2 crews in
strong wind we have no advantage and contain fewer fires (90 % against 97 %).

Components (difference in favour of the default planner, 240 pairs each):

| Variant | Generated terrain | Real terrain |
|---|---|---|
| With the wind ensemble | default better by 1.8 ha (0.6 to 3.4) | default better by 0.7 ha (0.3 to 1.0) |
| Without the stand-off sweep | 0.4 ha worse (−1.7 to 0.4), a tie | 0.0 ha (−0.5 to 0.6), a tie |
| Planning once, never re-planning | default better by 214 ha | default better by 129 ha |

The last row is not a fair test of re-planning: the single plan is made before the units are
dispatched, so it mostly shows that a plan made too early is useless.

Speed, measured one run at a time: 7.5 ms per re-plan on average (worst 51.5 ms); a full
16-hour scenario with the planner runs in 0.26 s.

Safety: with embers no longer foreseen, a unit ends a step on a burning cell in 5 of 240
min-cut runs on generated terrain (nearest flame 4, no intervention 3) and in 2 of 240 on
real terrain (nearest flame 0). These are mostly embers landing on a crew working ahead of
an intense head, which is where our planner sends crews. Not fixed. Intended fix: keep ground
crews out of the ember throw zone of intense edge cells and give those cells to the helicopter.

## 15c. Data quality and the fire-risk model (19 Dec, 20:20)

Two of the eight judged items had nothing behind them: data quality, and predictive model
performance and validation. Both now have code, tests and a generated report. The numbers
live in [DATA_QUALITY.md](DATA_QUALITY.md) and [RISK_MODEL.md](RISK_MODEL.md), which
`scripts/build_risk_model.py` rewrites on every run (about one minute, offline). They are
not copied here so that they cannot go stale.

**What was built**

| Piece | File | State |
|---|---|---|
| Fire records for the Nilgiris region, 2017 to 2024 | `scripts/fetch_fire_records.py` | MODIS (634 detections) and VIIRS (3,358 detections) fetched and cached; the download is resumable year by year |
| Regional layers on a 1 km grid, 79 x 72 cells | `fireline/region.py` | Built from the same elevation and land-cover sources as the simulation sites |
| Generic checks for tables and grids | `fireline/dataquality.py` | Types, ranges, allowed values, duplicates, time gaps, isolated spikes, missing values; every finding and action is logged |
| Fault-injection test | `scripts/build_risk_model.py` | Plants known faults in a clean weather table and measures the repair against the original |
| Cell-day table, features, models, scoring | `fireline/risk.py` | 29 inputs; gradient boosting and logistic regression; three baselines |
| Using the map to site bases | `fireline/risk.py`, `choose_bases` | Greedy p-median, judged on later years |

**How leakage is prevented (each point has a test)**

- Rain and dryness history for a day stops at the day before.
- Fire-history inputs for a year count earlier years only.
- Recent-detection inputs use the previous one to three days only.
- Every test year is predicted by a model trained on earlier years only.

**What the results say, without polish (MODIS and VIIRS; numbers in RISK_MODEL.md)**

- The public sources were clean: zero findings in 92,352 weather rows and all terrain
  layers. The only records removed were low-confidence fire detections (33 MODIS, 379
  VIIRS). So the evidence that the cleaner works is the fault-injection test, not the real
  data.
- With knowledge of the last three days' detections, the model beats persistence on how many
  fires fall in the riskiest 5 % and 10 % of cell-days, and loses to persistence on average
  precision. It adds value away from known fires, not next to them.
- Without any knowledge of current fires it ranks cells several times better than chance.
  That is a ranking aid. It is not a forecast of individual fires.
- The fire-history inputs add little on top of weather and terrain.
- Total predicted and observed fire cell-days agree to within a quarter. With MODIS alone
  (a first run, 189 test fires) the total was low by a factor of 1.8, so this agreement
  should not be read as guaranteed for a new year.
- **Siting is a mixed result, and we say so:** bases placed from the model's risk map put
  more later fires within 10 km than every simple rule, but on mean distance the gain over
  the best simple rule is under a kilometre and it loses one of the four cases. With MODIS
  alone it showed no gain at all. The report words its verdict from the numbers.

**Changed after seeing results:** the recent-detection inputs and the persistence baseline were
added after the first run. Model settings were not tuned. This is stated in RISK_MODEL.md.

**Not done**

- ~~The risk model and the simulator are not yet connected.~~ Done, see section 15d.
- No spatial-block validation; the test is split by year only.
- No calibration fix (a yearly level correction would need a season-severity input).
- No SHAP explanations; only the model's gain shares.
- The organisers' dataset will need its own rule sets (`WEATHER_RULES` and `FIRE_RULES` are
  the templates) once its columns are known at hour 12.

## 15d. Risk model linked to the simulator (19 Dec, 21:00)

The risk model (1 km cells, whole region) and the simulator (100 m cells, 6.4 km sites) now
share data through `fireline/risklink.py`. Generated report with every number:
[RISK_LINK.md](RISK_LINK.md), rewritten by `scripts/risk_link_experiment.py`.

**What crosses over**

| Link | How to use it | Default |
|---|---|---|
| Fires start where the model says they are likely | `make_real_scenario(..., ignition="risk")`, `scorecard.py --ignition risk` | off: `uniform` |
| Fires start where satellites really saw one | `make_real_scenario(..., ignition_cell=(r, c))` with `risklink.recorded_fires(site, y0, y1)` | off |
| Units wait where the risk-weighted distance to fuel is least | `make_real_scenario(..., station="risk")`, `scorecard.py --station risk` | off: `built` |

With the defaults every scenario is identical to before, so all earlier scorecards still stand
(there is a test for this). `data/model/risk_map.npz` holds three maps: `all_years` for use, and
two held-out maps for fair tests (`held_out`: trained to 2021, tested on fires of 2022 to 2024;
`held_out_early`: trained from 2020 on weather and terrain only, tested on fires of 2017 to 2019).

**Finding 1: the planner's advantage does not depend on where fires start.** Real terrain, 4
sites x 20 scenarios per condition, 4 crews and 1 helicopter (`outputs/scorecard_real_riskign.csv`
against `outputs/scorecard_real_v3.csv`). Area burned in ha; min-cut against nearest flame with a
95 % interval:

| Condition | Uniform ignitions: none / nearest flame / min-cut | min-cut better by | Risk-drawn ignitions: none / nearest flame / min-cut | min-cut better by |
|---|---|---|---|---|
| dry_day | 117.1 / 11.2 / 6.2 | 5.0 (2.3 to 8.1) | 112.4 / 12.9 / 6.8 | 6.1 (2.0 to 12.0) |
| worst_days | 224.0 / 41.8 / 19.3 | 22.5 (17.2 to 28.3) | 217.3 / 38.0 / 18.5 | 19.4 (14.2 to 25.3) |
| two_fires | 161.1 / 15.3 / 7.7 | 7.5 (3.4 to 13.0) | 155.4 / 17.7 / 8.9 | 8.7 (2.9 to 18.0) |

**Finding 2: where the units wait matters, but the risk map is not what makes the difference.**
84 recorded fires the maps never saw, each under four recorded weather windows, same planner,
three stations (336 like-for-like cases, 1,008 runs):

| Station | Mean area burned | Mean distance to the fire |
|---|---|---|
| built (most built-up block; the rule used so far) | 14.6 ha | 3.3 km |
| risk (least risk-weighted distance to fuel) | 12.3 ha | 2.7 km |
| even (least distance to fuel, no risk) | 11.8 ha | 2.5 km |

- Risk-sited against built: 2.3 ha less burned (1.3 to 3.2).
- Risk-sited against even: 0.6 ha MORE burned (0.0 to 1.1). The plain central station is at
  least as good. The gain over the built station comes from being central, mostly at Mukurthi,
  where the old rule left the units on the southern edge.
- By site it goes both ways: at Masinagudi the risk station is the best of the three, at
  Coonoor the built station is.
- Our reading (not tested): inside a 6.4 km site the 1 km map has only about 40 values, which is
  too coarse to place one station within the site. The model is a regional tool; its regional
  siting test (section 15c) is where it shows a modest edge.

**What we do with this**

- We do not claim that the risk model improves the response inside a site. The honest claim is:
  station siting is worth about a fifth of the burned area in these runs, and a simple central
  rule captures it.
- The default station stays `built` so that the earlier scorecards remain comparable. Moving to
  `even` would lower every strategy's numbers; it is a scenario choice, not planner skill.
- The intervals above treat cases as independent, which they are not (few fire clusters, each
  reused under several weather windows). Read them as optimistic.

## 15e. The interface (19 Dec, 21:30)

A local web application served by one Python process. Run
`.venv\Scripts\python -m uvicorn fireline.server:app --port 8000` and open `http://localhost:8000`.

**How it is put together**

| Piece | Where | Notes |
|---|---|---|
| API over the simulator | `fireline/server.py` (FastAPI) | `/api/run` runs the three strategies on one scenario and returns per-cell burn, put-out, line and plan times, unit tracks, burned-area series, metrics and hourly dispatches. Also `/api/meta`, `/api/site/{site}`, `/api/region`, `/api/evidence` |
| Front end | `web/` (Next.js, TypeScript, Tailwind, shadcn/ui) | Built once to static files in `web/out`, which the Python server serves. No Node at run time |
| Results for the evidence view | `scripts/build_evidence.py` writes `data/results/evidence.json` | Gathered from the scorecard runs and reports; nothing typed by hand |

**What a judge can do with it**

- *One fire, three responses.* Pick a place, a kind of weather and a fire number; the same fire
  runs with no response, nearest flame and minimum cut on three synchronised maps (real contours
  and land cover, fire, built and planned line, units), with one shared clock, the burned-area
  curves, an end-of-fire table and the written dispatch with its number check.
- *Make it harder.* Turn the wind 90 degrees, withdraw a crew, or start a second fire (by clicking
  a map) at a chosen hour, and watch the re-plan. This is the adaptability evidence, triggered by hand.
- *Change the response.* Number of crews and helicopters, where the units wait, and whether
  fires start anywhere or where the risk model expects them.
- *Where fire is likely.* The regional risk map with recorded fires and the held-out validation,
  including what the model does not do.
- *The evidence.* Paired differences with 95 % intervals for every scorecard, fleet size, the
  station test, speed, data quality, and a list of what is not shown.

**Design** (tokens in `web/src/app/globals.css`): a printed survey map sheet rather than a dark
dashboard, because it has to read on a projector. Cool paper, indigo ink, sepia contours; flame
orange is reserved for fire that is burning. One type family (Archivo, using its width axis) plus
Newsreader italic for the written dispatch; both bundled, no font service. The two response
colours were checked with a colour-blindness validator; the no-response fire is drawn dashed in
grey as context.

**Checked**

- Rendered and looked at in a browser at 1440, 768 and 375 pixels wide; no horizontal overflow,
  no console errors. On a phone one map shows at a time with a switch between responses.
- A what-if run through the interface (wind turn at 2 h, crew withdrawn at 3 h): minimum cut 24 ha,
  nearest flame 300 ha, no response 629 ha on that fire.
- The built files contain no address outside this machine; fonts are bundled.
- Keyboard: the sliders and the play key (space) were driven from the keyboard; arrow keys step the
  clock. Focus styles are defined for every control but not every control was tabbed through.
- A second fire placed by clicking a map (worst day at Masinagudi, two hours in): minimum cut 193 ha,
  nearest flame 213 ha, no response 783 ha. A hard case where the planner's lead is small.
- Reduced motion: written so that a run opens on its final state and does not auto-play. Not tested.
- `tests/test_server.py` (4 tests): timelines agree with the metrics, the same request gives the same
  answer, what-if events reach the simulator on time, bad requests are refused.

**Not done**

- No Lighthouse or frame-rate measurement, and no screen-reader test.
- (Closed in 15f) No predicted arrival contours or burn-probability cone on the map.
- (Partly closed in 15f) The dispatch was the template text only; a hosted model can now rewrite it. The
  fine-tuned model is still not connected.
- The what-if controls apply from the start of a run; they cannot be injected into a run in progress.

## 15f. Second pass: gaps closed (19 Dec, 22:20)

The team lead's review of the first interface was that nobody would use it. This pass makes the platform
something a duty officer could operate, fixes a physics fault we had missed, and adds the tests the audit
in 15b listed as missing. **The real-terrain numbers in 15, 15b and 15d are superseded by the ones here**:
the physics changed, so every real-terrain run was repeated.

### What was wrong and what was done

| Gap | Fix | Where |
|---|---|---|
| Forest burned as fast as grass in wind. Wind at flame height was the same share of the 10 m wind everywhere | Tree canopy now shelters the fuel under it: the wind adjustment factor falls from 0.40 in the open to 0.16 under closed canopy, in proportion to the cell's tree-cover share (ESA WorldCover). Sheltered factors of 0.1 to 0.2 are the published range for forest stands (Albini and Baughman 1979; Andrews 2012). ASSUMPTION within that range | `fireline/physics.py` (`canopy_waf`), `config.py`, `realdata.py` |
| Adaptability was only tested on generated terrain | Two new real-terrain conditions: an unforecast 90 degree wind turn and a withdrawn crew, both two hours in, on the same fires and weather as the worst-days condition | `fireline/scenarios.py` |
| The risk model was held out by year but not by place | A second test holds out 12 km blocks of ground as well as the year | `scripts/build_risk_model.py` |
| No account of what drives the risk model's predictions | SHAP values (LightGBM's TreeSHAP) alongside the gain table | `docs/RISK_MODEL.md` |
| The interface compared strategies; it did not help anyone decide anything | A duty desk: mark the fire, enter the weather and units, get an order | `web/src/components/incident-view.tsx`, `fireline/server.py` |
| Adaption was used for one stalled dataset run | A hosted model writes the briefing, in English or Tamil, behind the number check; measured on 40 incident states | `fireline/copilot.py`, `scripts/copilot_eval.py` |

### Results after the physics change (FACT: outputs/scorecard_real_v4.csv, 2,400 runs)

Four real sites, 20 fires per site and condition, 4 crews and 1 helicopter. Area burned in hectares.

| Condition | No response | Nearest flame | Minimum cut | Minimum cut saves, 95 % interval | Contained |
|---|---|---|---|---|---|
| A dry afternoon | 84.0 | 5.4 | 3.8 | 1.6 (0.6 to 2.9) | both 100 % |
| One of the worst days on record | 157.0 | 17.3 | 10.7 | 6.6 (4.2 to 9.3) | both 100 % |
| Dry afternoon, second fire after four hours | 117.3 | 8.1 | 5.2 | 2.9 (0.8 to 6.5) | both 100 % |
| Worst day, wind turns 90 degrees after two hours | 165.9 | 19.2 | 11.8 | 7.4 (3.9 to 11.6) | both 100 % |
| Worst day, a crew withdrawn after two hours | 157.0 | 17.3 | 11.4 | 5.9 (3.7 to 8.4) | both 100 % |

Reading: fires are smaller than before, because most of these sites are part forest and forest now
burns slower in wind. The planner's lead over nearest flame is smaller in hectares (6.6 on the worst days,
was 22.5) and still clear of zero in every condition. On the worst days it burns 38 % less with 28 % fewer
actions. With fires this small both responses contain everything; the older, larger gaps came partly from
fires that the old physics made too fast.

**What a surprise costs** (the same 80 worst-day fires, with and without the change):

| Surprise | Response | Without | With | Extra hectares, 95 % interval |
|---|---|---|---|---|
| Wind turns 90 degrees | Nearest flame | 17.3 | 19.2 | +1.9 (-0.8 to 5.2) |
| | Minimum cut | 10.7 | 11.8 | +1.1 (0.1 to 2.1) |
| A crew is withdrawn | Nearest flame | 17.3 | 17.3 | 0.0 (-0.8 to 0.6) |
| | Minimum cut | 10.7 | 11.4 | +0.7 (0.3 to 1.2) |

The planner pays a little for a surprise because it commits to a line; it re-plans and still finishes
below nearest flame. Every fire was still contained.

**Ablations on real terrain** (worst days, hectares): full planner 10.7; with the wind ensemble 11.1; without
the feasibility check 11.2; without re-planning 130.3 (1 % contained). Re-planning is what the planner
cannot do without. The ensemble still does not help, and the feasibility check matters little now that
fires are slower.

**Fires started by predicted risk** (outputs/scorecard_real_riskign_v2.csv): dry afternoon 6.6 against 4.1,
saving 2.6 (0.3 to 6.5); worst days 15.7 against 10.7, saving 5.0 (2.5 to 8.1); two fires 9.0 against 5.2,
saving 3.9 (0.5 to 9.2).

**Where the units wait** (docs/RISK_LINK.md, 336 cases from recorded fires): old station 8.1 ha, station from
the risk map 6.3, central station 6.2. Risk map against old station: 1.7 ha less (1.2 to 2.3). Risk map
against a plain central station: 0.15 ha more burned (interval from 0.52 more to 0.19 less), which includes zero. The earlier
conclusion stands: the gain comes from being central.

**Risk model held out in space as well as time** (docs/RISK_MODEL.md):

| Model | ROC AUC, new year | New year and new place | Fires in riskiest 5 %, new year | New year and new place |
|---|---|---|---|---|
| Next-day fire | 0.869 | 0.843 | 53 % | 46 % |
| New-fire risk | 0.817 | 0.791 | 31 % | 29 % |

About 0.026 of ROC AUC is knowing the place. The right-hand columns are the fairer figures for ground the
model has no history of. Largest SHAP shares: detections nearby in the last three days 13 %, detections
nearby yesterday 11 %, fires nearby in earlier years 7 %, elevation 6 %, three-day maximum temperature 5 %.

### The duty desk (the interface's first view)

1. Pick a map sheet and click where the fire is. The plan is computed at once (about 3 s).
2. Say what the weather is: wind speed, the direction it blows from, and one of three fuel-dryness levels
   taken from the site's own record (median afternoon, driest 10 %, driest 1 %). Or pick a recorded day.
   Observed weather is held constant; that is stated on the page.
3. Say what there is to send: crews, helicopters, how long before they set out, where they wait.
4. Read the order: a headline (for example "Build 1.3 km of fire line and put out 2 burning edges"),
   what each unit does, in which direction, how far, and when it can start; the outcome with this plan
   against nearest flame and against nobody acting; when fire reaches built-up ground if nobody acts.
5. The map opens as a close-up of the fire with numbered units, the line still to be built, and an orange
   shading of where the fire goes if nobody acts within 1, 2, 4 or 8 hours. The shading is the share of
   24 forecasts with the wind varied by 15 degrees and 20 %. Travel-time forecasts ignore ember spotting.
6. Play the plan forward on the clock. Copy or print the order.

Default incident (Masinagudi, 8 m/s from the east, driest 1 %, units out after 60 minutes): planner 15 ha
contained after 3 h 10 min; nearest flame 834 ha, not contained in 16 h; nobody acts 939 ha. This default was
chosen to show a plan with a line in it; it is one case, not a result.

### Adaption (FACT unless marked)

- **Adaptive Data run** (2,513 briefing pairs, launched 18:32): still `running`, 1,000 of 2,513 rows processed
  at 22:14. The platform's interim evaluation on 100 rows scores the dataset 7.0 before and 6.5 after:
  prompt quality up (7.84 to 9.02), completion quality down (5.86 to 4.06). We report that as it is.
- **Hosted inference, in the product.** The order's briefing can be rewritten, or put into Tamil for field
  crews, by `gemma-4-31b-it`. Every number in the answer must be in the incident state or the answer is
  dropped and the template text stays. Without a key or a connection the buttons do nothing harmful and
  the rest of the page is unaffected. One call costs about 0.0001 credits and takes about 4 s.
- **Measured** (`scripts/copilot_eval.py`, 40 incident states from 14 fires not used in any scorecard):

  | Writer | Answered | Passed the number check | Mean words | Numbers quoted | Seconds each |
  |---|---|---|---|---|---|
  | Fixed template | 40 of 40 | 40 | 91 | 12 | |
  | gemma-4-31b-it, English | 40 of 40 | 40 | 115 | 20 | 3.9 |
  | gemma-4-31b-it, Tamil | 39 of 40 | 39 | 100 | 22 | 4.7 |
  | deepseek-v4.1-flash-1017, English | 1 of 40 | 1 | 126 | 18 | 4.3 |

  Reading: the Gemma model kept every number right in all 79 answers it gave, in both languages, and one
  Tamil request failed with a server error. The DeepSeek model returned an empty answer 39 times: it spent
  its whole output allowance (700 tokens) reasoning. It is not usable as configured and is not offered in
  the interface. The number check proves a number in the answer exists in the state; it does not prove the
  number is attached to the right thing, and it says nothing about the quality of the Tamil. A first run
  with four parallel requests was mostly refused by the service's rate limit; the script now waits.
  This test cost 0.046 credits, of which 0.038 went on the empty DeepSeek answers.
- **Fine-tune (AutoScientist): not started.** The smallest trainable models on the account are 4 billion
  parameters (Gemma 3 4B, Qwen3 4B), which will not run on the laptop's 4 GB card, so a tuned model would
  be served online like the hosted one. The API gives no price before launch. It needs the team lead's
  go-ahead and a dataset that has finished processing.
- Credits used in this pass: about 0.06 (inference only: the test above, a first attempt, and a few trial calls).

### Checked

- 58 tests pass (`pytest tests`), including: canopy sheltering, the surprise conditions reuse the worst-day
  fire, the order sheet's jobs come from the plan, the forecast probability never falls with time, a marked
  fire starts where it was marked or is refused, and a hosted-model answer with a number that is not in
  the state is rejected.
- The interface was opened in a browser at 1440, 768 and 390 pixels: no horizontal overflow, no console
  errors. A fire was marked by clicking the map, the plan was played forward, and the Rewrite and In Tamil
  buttons returned answers that passed the number check.
- With reduced motion set in the browser, the comparison opens on its final state and does not auto-play.
  Keyboard focus shows a solid outline.

### Still open

- Nothing is calibrated against real fire behaviour. The organisers' data arrives at 04:00.
- The planner assumes the wind persists.
- Observed weather in the duty desk is constant; there is no forecast feed.
- No road data: ground units travel across country at one speed.
- The Tamil briefing has not been read by a Tamil speaker on the team. NOT VERIFIED.
- No Lighthouse measurement and no screen-reader test.
- Slides and rehearsal are not started.
## 15g. The fine-tune: a small briefing model taught by a checked teacher (19 Dec, 22:45 to 23:26)

The team lead asked for the fine-tune to be started. This section records what was decided and why, and
the state of the run when it was launched.

### Why not train on the first dataset

- The 2,513 pairs uploaded at 18:32 are still being processed by Adaptive Data (1,000 rows after four hours),
  and AutoScientist refuses a dataset that has not finished (`TRAINING_NOT_ELIGIBLE`).
- Their completions come from our own template. A model trained on them learns to reproduce a template we
  already have as code. That is not worth a training run.

### What is trained instead (DESIGN, built)

Teacher and student, with our number check as the filter between them:

1. **States** from our simulator: the incident states in `data/briefings.csv` (shuffled with a fixed seed).
2. **Teacher**: Adaption's hosted `gemma-4-31b-it` writes a briefing for each state under the rules in
   `fireline/copilot.py` (use only the facts given, keep every number as given, 60 to 130 words).
3. **Filter**: a briefing is kept only if every number in it appears in the state
   (`fireline.briefing.unsupported_numbers`). Nothing else reaches the training set.
4. **Student**: `Qwen/Qwen3.5-2B`, the smallest model the account can train, fine-tuned with LoRA by
   AutoScientist on the kept pairs. Two billion parameters is small enough to try on the laptop in 4-bit
   form, which a 31-billion-parameter teacher never could be.

Scripts: `scripts/make_teacher_dataset.py` (paced to the service's limit of 25 requests a minute, resumable),
`scripts/finetune_briefing_model.py` (upload, recipe, start, status, cancel), `tests/test_finetune_set.py`.

What this is for: the hosted teacher needs a connection; the event's rule is that the core must work
without one. The template already covers that rule. The student is an attempt to have natural wording
offline as well. It stays behind the same number check, so a wrong figure still cannot reach the page.

### Facts found on the way

- The platform's CSV reader refuses fields that contain line breaks (this is why the upload called
  `briefings_upload` failed at 18:03). JSON Lines works.
- A training-ready ("raw") upload skips Adaptive Data and is ready in under a minute.
- Price, read from the app's order page for a 1,200-row dataset: AutoScientist training is listed at
  150 credits (one NVIDIA H100 for training, one for evaluation). The account carries an activated voucher,
  "a full month of free AutoScientist", and the order total shown is **0 credits**. Balance 973.9 credits.
- The app's own recipe for models under 10 billion parameters proposes Qwen3 4B Base, 4 epochs, LoRA rank 64.
  The API's recipe for Qwen3.5-2B is 1 epoch, LoRA rank 16. AutoScientist searches from its starting recipe.
- A dataset uploaded only to read that price (`wildfire_briefs_price_probe`, 1,200 template rows) is still
  on the account, with two failed uploads. They hold simulator output only.

### Status

**Teacher set (FACT, `outputs/teacher_run.txt`).** Run from 22:29 to 23:21, 3,149 s at about 23 requests a
minute. 1,200 states asked, 1,200 briefings kept, 0 rejected by the number check, 0 left unanswered.
Cost 0.126 credits. Briefings are 97 to 146 words, median 116. File: `data/briefings_teacher.csv`.
A caution on reading "0 rejected": it says the teacher copied every number faithfully on these states. It
does not say the filter is idle; `tests/test_finetune_set.py` plants a wrong number and checks the row is
dropped.

**Upload (FACT).** 23:22, JSON Lines, training-ready. Dataset `wildfire_briefs_teacher_checked`,
id `d4da6704-08ec-48a9-837e-6979a57fbdd1`, 1,200 rows, ready in 13 seconds.

**Run (FACT, read from the app and the API).** Launched from the app at 23:25 on 19 Dec.

| Setting | Value |
|---|---|
| Run id | `ef7401b8-7819-47fe-a631-9cede208b699` |
| Method | Instruction tuning, "Tiny AutoScientist" (models under 10 billion parameters) |
| Model | `Qwen/Qwen3.5-2B` (the app first proposed Qwen3.5 4B; changed by hand) |
| Starting recipe | LoRA rank 16, alpha 32, 1 epoch, learning rate 5e-5, cosine schedule, warm-up 0.03, 5 evaluations |
| Added data | 0 same-domain rows and 0 other-domain rows (the app proposed 9,400 of each; set to zero so the model sees only our checked rows) |
| Search | up to 3 iterations, target win rate 0.7 (the platform's defaults) |
| Price | 150 credits listed, voucher applied, order total 0 credits. Balance 973.822 before and after launch |
| Status at 23:26 | `running`, 0 iterations completed |
| **Finished 00:21, 20 Dec** | `succeeded` after 56 minutes. 3 of 3 iterations. **Best win rate 0.199 against the target of 0.7.** |
| Best recipe found | LoRA rank 16, alpha 32, dropout 0.05, 3 epochs, learning rate 1e-4, warm-up 0.06 |
| Adapter | available to download; not downloaded, not run by us |

Check it with `python scripts/finetune_briefing_model.py status` (the run id is in
`outputs/finetune_state.json`; `adopt` re-reads it from the account). The platform says it will send an
email when the run is ready.

**Result (FACT, read from the platform at 00:30 on 20 Dec).** The run took 56 minutes and did not reach
its target: best win rate 0.199 where the platform aims for 0.7. Read plainly, the tuned 2B model did not
beat the bar on held-out rows, so it has no place in the product and the template plus the hosted model
stay as they are. NOT KNOWN: why. Candidates, none tested: 1,200 rows is a small set; a 2B model may be
too small for 100 to 150 word briefings with exact figures; the judge may prefer longer answers than ours.

**What the win rate is (FACT, read from the run's page in the app at about 00:55 on 20 Dec).** The page shows two
bars, "base 80" and "adapted 20", with the note: win rates are computed on a held-out sample of 200
datapoints, and the judge model is Gemini 3.1 Pro. So on 200 held-out rows a general-purpose judge
preferred the **untuned** Qwen3.5 2B four times out of five. That is a negative result for this fine-tune
as the platform scores it. It is not our criterion: the judge is not told that an invented number is a
failure, and a rubric of our own is a paid-plan feature. Our criterion is the number check, and it has not
been run on either the base or the tuned model, because neither is on this laptop (the base model is a
download of several GB, the adapter a download from the account). Until that is run we claim nothing for
the small model in either direction beyond the platform's figure.
What we can still claim for the sponsor track: hosted inference inside the product, a measured number
guardrail, and a complete teacher-filter-student run with its result reported as it came out.

### Not done, and honest limits

- The student has not been run offline. That needs the base model (several GB) downloaded on the venue
  network and the adapter from the finished run. NOT TESTED.
- The platform's win rate compares the tuned model with its own base on held-out rows. It is the platform's
  measure, not ours. Ours is the number check on states the student never saw, and it can only be run once
  the student can be called.
- If the run fails or finishes too late, nothing else depends on it: the template and the hosted teacher
  both work today.

## 15h. The presentation deck (19 Dec, 23:08)

Built as 15 slides, 16:9 (16 since section 15i added the real-fires slide). Source in `docs/deck/` (one HTML file per slide, `deck.css`, `deck.json`); the
pictures in it are screenshots of the running interface.

| # | Slide | What it has to carry |
|---|---|---|
| 1 | Cover | The planned response at Masinagudi as the picture. Team name and ID are placeholders. |
| 2 | Problem | 157 ha if left alone, 5 units, a decision every 10 minutes; the baseline we must beat. |
| 3 | Idea | Do not chase the flames: cut the fire off where a crew can still arrive first. |
| 4 | System | Data, risk model, simulator, planner, duty desk, and the re-planning loop. |
| 5 | Data | The five sources, rows and problems found, and the planted-fault test (1,889). |
| 6 | Risk model | 53 % of fires in the top 5 % of square-days against 40 % for the last-seen rule; where it loses. |
| 7 | Physics | Spread, fuel and wind, embers; what is assumed; 60 tests. |
| 8 | Result | One worst-day fire in three maps; 10.7 against 17.3 ha, 179 against 242 minutes. |
| 9 | Conditions | The five real-terrain conditions with intervals; surprise costs; no re-planning collapses. |
| 10 | Efficiency | Fewer actions and less travel; 7.5 ms per re-plan, 0.26 s per fire, about 3 s per answer. |
| 11 | Duty desk | The order a duty officer gets, with the who-does-what table. One example, said as such. |
| 12 | Briefing model | Hosted model behind the number check; 40 / 39 / 1 passed; teacher and student. |
| 13 | Criteria | One row for each of the eight judged criteria. |
| 14 | Limits | What is not shown, and what comes next. |
| 15 | Close | Invite a judge to pick the fire; idea, evidence, caveat; repository address. |

Checks made (FACT): every slide rendered at 1920 x 1080 with the deck's own fonts; content stays inside the
margins on all 15; every figure on slides 8 to 13 was read back against `data/results/evidence.json`, the
plan's tables or the running interface. Two loose wordings were corrected on the way ("2,400 paired runs",
"unseen" incident states).

Not done: no rehearsal, no timing of the talk, team name and ID not filled in. The slide on the briefing
model said the fine-tune "is now training" (true from 23:25); since 00:31 on 20 Dec it carries the result
(win rate 0.20, target 0.70, not in use). The slides were checked in a local render, not inside the hosted viewer.
An offline copy for the venue is `outputs/deck/Fireline_deck_offline.pdf` (pictures of the slides, 2.2 MB,
not committed).

## 15i. The fire model against real fires (20 Dec, 00:28)

The largest gap named in every earlier section was that nothing had been compared with a real fire. The
organisers' data is not here yet, so this uses what is: the satellite fire record we already hold.

### Method (built: `fireline/growth.py`, `scripts/validate_growth.py`, `tests/test_growth.py`)

1. **What real fires did.** VIIRS passes about every 12 hours with 375 m pixels. Where a fire seen on one
   pass is seen again on the next (6 to 30 hours later, within 3 km), the distance of the later detections
   from the earlier ones says how far it moved.
2. **Taking out fires that only started nearby.** The rate of unrelated detections is measured on passes
   5 to 9 days later, ring by ring, separately for each year, and subtracted.
3. **The same fires in the simulator.** Each is started from its first-pass detections, run for the same
   hours under the recorded weather (nearest of the four weather points), free-burning, with embers as in
   the scorecards. Its active cells are grouped into 375 m pixels and measured the same way.
4. **Fit and test.** The base spread rate is multiplied by 0.25 to 4. The multiplier is chosen on
   2017 to 2020 and judged on 2021 to 2024. Misfit = mean absolute log ratio of simulated to observed
   distance at the 50th, 75th and 90th percentiles.

### What the record holds (FACT, `outputs/growth_validation.json`)

- 3,358 VIIRS detections; 2,979 after dropping low confidence, in 713 overpasses.
- **408 fires seen twice**; 393 have an unbroken weather record. Median 12.6 hours between passes.
- The re-sightings are real: within 250 m of the earlier fire, next-pass detections are 27 times as dense
  as the chance rate; at 2 to 3 km still 3.3 times.

### Result, simulator as built (FACT)

Distance within which half, and nine in ten, of the later detections lie. Satellite / simulator, metres.

| Year | Fires | Half within | Nine in ten within | Simulator ÷ satellite (half) |
|---|---|---|---|---|
| 2017 | 60 | 983 / 492 | 2,329 / 927 | 0.50 |
| 2018 | 42 | 414 / 545 | 1,131 / 1,072 | 1.32 |
| 2019 | 113 | 1,435 / 581 | 2,696 / 973 | 0.40 |
| 2020 | 13 | 494 / 258 | 1,909 / 698 | 0.52 |
| 2021 | 3 | 698 / 175 | 1,721 / 812 | 0.25 |
| 2022 | 6 | 1,466 / 477 | 2,792 / 980 | 0.33 |
| 2023 | 30 | 650 / 659 | 1,673 / 1,474 | 1.01 |
| 2024 | 126 | 311 / 558 | 785 / 1,290 | 1.79 |
| All | 393 | 896 / 550 | 2,489 / 1,024 | 0.61 |

Reading it:

- **The scale is right.** In every year with 30 or more fires the simulated distance is between 0.4 and
  1.8 times the observed one. A model wrong by a factor of ten would show here, and it does not.
- **The detail is not.** The simulated half-distance stays between 490 and 660 m in those years. The real
  one runs from 311 m (2024) to 1,435 m (2019). Recorded wind and humidity do not explain the difference.
  INFERENCE, not tested: fuel state after a dry monsoon, how hard the fires were fought, or many separate
  ignitions on the same days in the busy years (which our chance allowance would under-count).
- **A single correction does not hold.** Fitted on 2017 to 2020 the best multiplier is 2.0 (400 of 400
  bootstrap resamples; unchanged with a 180-minute "still hot" time and with embers off). On 2021 to 2024
  that makes things worse: misfit 0.28 as built, 0.91 fitted, simulated distances 2.1 to 2.8 times the
  observed ones. So the base rate stays at 1.0 m/min and the uncertainty is carried as a range instead.
- The simulated fire is also wider than the real one looks: 7 active pixels at the second pass against 2
  seen (medians). Real fires here are patchy or fought; ours burn as one free front.

### Does the planner's result survive that range (FACT)

The five real-terrain conditions again, same 80 fires each, with every spread rate halved and doubled
(`outputs/scorecard_real_spread05.csv`, `outputs/scorecard_real_spread2.csv`, 1,200 runs each;
`scripts/scorecard.py --spread`). Hectares burned, nearest flame / minimum cut.

| Condition | Half the rate | As built | Double the rate | Saved at double (95 % CI) | Contained at double |
|---|---|---|---|---|---|
| Dry afternoon | 1.1 / 1.1 | 5.4 / 3.8 | 102 / 52 | 49 (17 to 89) | 94 % / 98 % |
| Worst days | 1.6 / 1.6 | 17.3 / 10.7 | 225 / 167 | 58 (25 to 96) | 88 % / 94 % |
| Second fire | 2.2 / 2.1 | 8.1 / 5.2 | 151 / 73 | 78 (40 to 126) | 91 % / 94 % |
| Wind turn | 1.6 / 1.6 | 19.2 / 11.8 | 292 / 242 | 50 (11 to 89) | 80 % / 84 % |
| Crew lost | 1.6 / 1.6 | 17.3 / 11.4 | 244 / 245 | -2 (-43 to 47) | 81 % / 79 % |

- At half the rate the fires are small enough that both responses stop them at the same size. Minimum cut
  travels about half as far (2.8 against 5.3 km on worst days) and that is its only advantage.
- At double the rate minimum cut burns less in four conditions, with intervals clear of zero, using about
  half the actions (58 against 105 on worst days). With a crew withdrawn the two cannot be told apart.
- At double the rate not every fire is contained in 16 hours by either response.
- So the headline (38 % less burned) is a statement about the rate as built. Across the range the record
  supports, the honest claim is: equal when fires are slow, better in four of five conditions when they
  are fast, and no different in the fifth.

### Limits of this check

- Real fires may have been fought; the simulated ones are not. That biases the real distances short.
- In busy years unrelated fires on the same day may be counted as spread. That biases them long.
- Terrain away from the four cached sites is interpolated from 1 km layers. Measured cost on the four
  sites, 48 fires: burned area 0.96 times that on the detailed terrain at the median (quartiles 0.76 to
  1.11; Mukurthi 0.69).
- Each fire counts in proportion to its detections, so a few large fires weigh heavily (2019 above all).
- A 375 m pixel cannot resolve movement much below 400 m, which is where most fires sit.
- This is a check of scale. It is not a calibration, and the fuel, ember and crew parameters are still
  assumptions.

### Made ready for Round 1 (20 Dec, 01:00)

Round 1 is judged through the portal from the repository, so the repository's front page was rewritten
for a reader with two minutes: the idea, the headline table, four screenshots of the running interface
(`docs/img/`), the results, how we checked ourselves, what did not work, limits, how to run it.
`docs/ROUND1.md` answers each thing Round 1 is said to score (model, innovation, technical complexity,
research, relevance, dataset, impact) in a few lines with the file to open, lists the use of Adaption
with its results, and gives a two-minute demo order. Every link in both files was checked to exist, and
every figure was read back from `evidence.json`, `RISK_MODEL.md` or this document.

### Where it shows

Evidence page of the interface (section "Does the fire move the way real fires here did"),
`data/results/evidence.json` (`growth`), and the deck: a new slide 8 ("Checked against 393 real fires"), with
slides 7, 14, 15 and 16 corrected to match. The deck now has 16 slides. 67 tests pass.

## 15j. Deadline moved; plan to Tuesday; models frozen (20 Dec, 01:40)

At the time of this entry the team was planning for 22 December and awaiting the evaluation dataset.
The [final announcement](SUBMISSION.md#final-schedule) distinguishes the development cutoff on 22 December
from the submission cutoff on 24 December, both at 23:59 IST. The original models remain frozen.
Team name Volente Dynamics, team ID OTY167.

- The plan for the remaining time is [ROADMAP.md](ROADMAP.md): what the judges will expect, the system a
  real duty officer would use, fourteen work packages with how each is checked, a schedule, a cut order
  and a 24-item finish line.
- [TEST_PROTOCOL.md](TEST_PROTOCOL.md) fixes, before the data is seen, what will be measured on it and
  what may and may not be done after it is opened.
- `scripts/freeze_models.py` wrote `data/model/FROZEN.json` at 01:52 (text files hashed with Unix line endings, so a fresh clone gives the same values): SHA-256 of the two model files,
  the value of every simulator, planner and fuel setting, and for the record the hashes of 17 training
  files and 19 code files. `tests/test_frozen.py` (4 tests) fails if a model file or frozen value
  changes. 71 tests pass.
- Committed, tagged `frozen-before-organisers-data` and pushed at about 01:55 on 20 Dec. The tag's time on
  GitHub is the proof that the freeze came before the data.

## 15k. A risk model that can run on somebody else's data (20 Dec, 02:05)

**The problem.** The main risk model needs 29 inputs. Several exist only in our own data (how often each
square burned before, distance to farmland, thirty-day rain). If the organisers' dataset has only plain
fields, the main model cannot be run on it, and we may not train on theirs. We would have had no
predictive-model result at all on their data.

**What was built** (`fireline/portable.py`, `scripts/build_portable_risk_model.py`, 6 tests). Six small
models trained on our own data from seven plain inputs: temperature, humidity, wind, rain, fuel moisture,
slope, vegetation density. Which one is used is decided by which inputs a dataset has, in a fixed order,
never by score.

**Directions fixed before training.** Left free, the model learned that hotter days are safer: in the
Nilgiris the cool highland grassland burns more than the warm lowland forest, so temperature stands in
for altitude. That would point the wrong way elsewhere. Each physical input may now only push the risk
the way physics says (LightGBM monotone constraints). Slope and vegetation density are free.

**Scores (FACT, `docs/RISK_PORTABLE.md`).** Same test as the main model: 2,570,976 square-days from 2020
to 2024, each year predicted from earlier years.

| Model | Inputs | ROC AUC | With directions left free | Fires in riskiest 5 % |
|---|---|---|---|---|
| all seven | 7 | 0.778 | 0.785 | 25 % |
| no rain | 6 | 0.775 | 0.787 | 23 % |
| land three (fuel moisture, slope, vegetation) | 3 | 0.757 | 0.746 | 20 % |
| land two (slope, vegetation) | 2 | 0.692 | 0.692 | 15 % |
| weather four | 4 | 0.597 | 0.709 | 6 % |
| weather three | 3 | 0.600 | 0.692 | 8 % |
| rule: driest fuel first | 1 | 0.646 | | 11 % |
| main model | 29 | 0.869 | | 53 % |

With 12 km blocks of the map also held out, all seven scores 0.745.

Reading it: fixing the directions costs the full model almost nothing (0.778 against 0.785). It costs the
weather-only models a great deal (0.60 against 0.70), which says that most of what weather alone seemed
to know was really altitude. Weather-only is now worse than the one-line rule "driest fuel first", and we
say so. The portable model is clearly weaker than the main one; it exists so that there is something
honest to run on a foreign dataset.

**Frozen.** `FROZEN.json` rewritten at 02:05 with the six new model files; committed and tagged
`frozen-before-organisers-data-2`. The first tag stays.

## 15l. The test on the organisers' data, rehearsed on a fake (20 Dec, 02:30)

**Why.** When the real dataset arrives there will be one chance to run it cleanly. The path from raw
files to a report had never been run.

**What was built.**

- `fireline/ingest.py`: lists every file with its hash, shape and probable content; proposes a mapping
  from file and column names; loads GeoTIFF, CSV, JSON, NumPy, Excel and Parquet into the simulator's
  terms. The mapping holds names, units and orientation only. A layer mostly outside its possible
  range is refused, so a wrong unit stops the run.
- `scripts/make_mock_organisers_data.py`: a stand-in dataset with planted faults, and the truth kept
  beside it.
- `scripts/evaluate_on_organisers.py`: one command. Freeze check, file list, data-quality report,
  every scenario under three responses and four conditions, the frozen risk model against the
  dataset's own fire history, and a report. 7 new tests; 84 pass.

**What the rehearsal showed (FACT, `docs/REHEARSAL.md`; the stand-in is ours, so these are not results).**

- 159 planted problems found and listed. Repaired layers against the truth: elevation off by 0.76 m
  (root mean square), vegetation density by 0.0017, fuel moisture by 0.0001. Wind speed after
  untangling two units, a spike and a gap: 0.29 m/s off.
- Two runs wrote byte-identical reports. About 20 seconds for 24 scenarios under three responses.
- On the stand-in's fires both responses put the fire out at 2 to 4 ha, so there was nothing to
  separate them on area; the planner travelled less (4.0 against 9.5 km). With the fire reported an
  hour late the planner was better in 2 scenarios and worse in 2. This matches what we wrote in the
  protocol beforehand: no gain on small fires.
- The risk model scored at chance, as it must: the stand-in's fire history was placed at random.

**Added to the protocol before the data:** the four conditions every scenario is run under, and what
we assume where a dataset is silent (units sent after 60 minutes, and the rest).

## 15m. Three stronger baselines, and what they do to the headline (20 Dec, 02:40)

**Why.** Until now the planner was compared with one simple response. A judge can fairly say that
beating a weak baseline proves little. The baselines were added before the organisers' data arrived, so
that the test on their data cannot be accused of choosing its comparison afterwards.

**The four baselines** (`fireline/policies.py`, 13 tests).

| Name | What every unit does |
|---|---|
| Nearest flame | Goes to the closest burning edge cell it is able to put out |
| Head attack | Goes to the fastest-moving edge cells it is able to put out (within a quarter of the fastest), nearest first |
| Protect values | When the fire is within two hours of a valuable place, rings it with line two cells out; otherwise nearest flame |
| Greedy line | Builds line on the cell the fire will reach soonest among those it can get to first. No joint plan |

**Result (FACT, `outputs/scorecard_real_six.csv`, in `evidence.json` under `baselines`).** The same 80
fires per condition as the main table. Hectares burned; actions; minutes to containment.

| Condition | Nearest flame | Head attack | Protect values | Greedy line | Minimum cut |
|---|---|---|---|---|---|
| Dry afternoon | 5.4; 5.2; 145 | 5.2; 5.0; 143 | 5.6; 5.6; 147 | 5.5; 20.0; 194 | 3.8; 4.2; 126 |
| Worst days | 17.3; 15.7; 242 | 16.7; 15.1; 238 | 17.4; 16.6; 244 | 11.2; 25.4; 219 | 10.7; 11.3; 179 |
| Two fires | 8.1; 7.7; 300 | 8.7; 7.4; 293 | 8.7; 7.9; 300 | 7.5; 35.7; 385 | 5.2; 5.8; 292 |
| Wind turn | 19.2; 16.5; 243 | 20.5; 16.6; 249 | 19.3; 17.6; 245 | 11.7; 26.5; 224 | 11.8; 12.0; 186 |
| Crew lost | 17.3; 15.6; 242 | 16.8; 15.0; 238 | 17.4; 16.6; 245 | 11.7; 24.9; 235 | 11.4; 11.5; 186 |

Minimum cut against greedy line, hectares saved per fire with 95 % interval: dry afternoon 1.7 (1.3 to
2.1); worst days 0.5 (−0.4 to 1.4); two fires 2.3 (1.6 to 3.0); wind turn −0.2 (−1.3 to 0.9); crew lost
0.3 (−0.9 to 1.4). Travel on the worst days: 10.4 km against 19.5.

The three strategies that were already there give exactly the numbers they gave before (1,200 shared
runs, largest difference 0.0 ha).

**What this means.**

- Building line ahead of the fire is what wins on the worst days. A planless version of it reaches the
  same area as the exact plan. The plan's advantage there is economy: less than half the actions, half
  the travel, containment 40 minutes sooner.
- On smaller fires (dry afternoon, two fires) the plan also burns less than every baseline.
- Head attack is no better than nearest flame. Protect values is no better either: in these fires the
  units can catch the fire, so guarding places instead costs area.
- The headline is restated in the README and the Round 1 brief. "38 % less than nearest flame" stays
  true and is now followed by the comparison with greedy line.

**A mistake caught on the way.** The first version of protect values ringed every valuable place the
fire could ever reach. It burned 80 ha on the worst days and lost more value than nearest flame: a straw
man. It now acts only when the fire is within two hours of a place. Both versions were run on our own
data, before the organisers' data.

The organisers' test run (`scripts/evaluate_on_organisers.py`) now runs all six responses and names the
baseline that burned least; on the stand-in dataset that takes about 40 seconds.

**Not done yet.** The evidence page and the deck still show three strategies. The half-rate and
double-rate runs have not been repeated with the new baselines.

## 15n. The whole region at 100 m (20 Dec, 03:30)

**Why.** The system knew four 6.4 km sheets. A duty officer's fire will not be on one of them.

**What was fetched** (`scripts/fetch_district_data.py`, decision D1 answered yes). FACT, from
`docs/DISTRICT_DATA.md`:

- Elevation (Copernicus DEM) and land-cover shares (ESA WorldCover) for 790 × 720 cells of 100 m, on
  the grid the 1 km risk map already uses. Highest cell 2,629 m (Doddabetta is 2,637 m).
- From OpenStreetMap: 8,827 km of roads and paths in three classes, water bodies, streams, and 464
  named places (8 towns, 386 villages, 61 hamlets). All 8 towns sit on built-up ground in the
  land-cover layer, which is an independent source.
- About 54 MB received; 2.8 MB kept in the repository. The main Overpass server was at capacity and
  two mirrors were broken, so the answer came from the French community server.
- The rectangle also covers parts of Wayanad and Nilambur (Kerala) and Bandipur (Karnataka).

**What was built** (`fireline/district.py`, 10 tests; 107 passed in all at that time). A sheet around any latitude and
longitude, moved inward at the edge; the roads, water and places on it; the nearest named place with
distance and bearing; a fire scenario at the point under recorded weather.

**Checked.**

- Cut around the four original centres, the store gives sheets in exactly the old positions. The
  ground is close and not identical: mean elevation differs by 0.02 to 0.31 m and at most 2.5 m,
  land-cover share by 0.0003 on average. The cause is the re-projection, done in one piece here and
  in four there. The four sheets keep their own files; 72 earlier runs were repeated and none moved.
- A fire planned at 20 random points on a worst day: every one contained. Left alone 146 ha, nearest
  flame 18.8 ha, minimum cut 8.4 ha on average. These 20 are a smoke test, not a result: one fire
  per point, weather borrowed from the nearest of four places.

**Limits.** Weather for four places only. Roads are stored and not yet used for movement. OpenStreetMap
is volunteer-drawn; forest tracks and hamlets will be missing in places.

## 15o. The region map on the duty desk (20 Dec, 03:45)

**Why.** Section 15n made a fire anywhere possible from Python. A duty officer does not write Python.

**What was built.**

- `GET /api/district`: the region at 500 m (158 × 144 cells): relief, land cover, built-up ground,
  main roads, the 8 towns, the four original sheets, and the latitude and longitude of its corners.
- `GET /api/sheet?lat=&lon=`: the working sheet around a point, in the same form as a named site, plus
  road class and the named places on it.
- `POST /api/run` takes an optional `lat` and `lon`. With both, the sheet is cut around the point and
  the fire starts there (or at a cell then clicked on that sheet). The answer says where the fire is
  in words, from the nearest named place: "3.0 km south-east of Gudalur".
- On the desk: a small map of the region with the sheet in use outlined, two boxes for a typed
  position, and the four named sheets kept as shortcuts. The large map draws roads (main firm, minor
  light, tracks dashed) and place names.

**Checked.** In a browser at 1440, 768 and 390 px: click on the region map, typed position, a point
outside the region (refused with the limits stated), no console errors, no sideways scroll. 4 new API
tests; 111 passed in all at that time.

**A mistake found by looking.** Roads were first stored as every cell a road touches. Drawn, they
looked like circuit-board traces two cells thick. They are now stored as a chain one cell wide
(9,852 main, 50,391 minor, 6,517 track cells; 11.7 % of cells have a road). Road lengths in km are
unchanged, since they are measured from the lines and not the cells. Water bodies now take the cells
whose centre they cover (3,507 cells) instead of every cell they touch.

**Limits, stated on the screen where they bite.**

- Weather and the dryness scale come from the nearest of four places, up to about 40 km away. The
  desk prints which place and how far.
- Units wait at the most built-up block of the sheet. A real station list is package D.
- The fire-risk map and recorded fires are drawn only on the four original sheets.
- The corners of the region are joined by straight lines to turn a click into latitude and
  longitude. NOT MEASURED against the exact projection; over 79 km the error should be a few metres,
  and the point is then snapped to a 100 m cell.

## 15p. Today's forecast, and working without a connection (20 Dec, 04:00)

**Why.** Until now the desk knew a typed wind held constant, or a day from the record. A duty
officer's first question is what the wind will do in the next hours.

**What was built** (`fireline/live.py`, roadmap C1 and C3).

- The hourly forecast for 16 points across the region (a 4 × 4 grid, about 20 km apart), two days
  back and three days ahead, from the Open-Meteo forecast service (no key). One request, about 2 s,
  70 KB stored in `data/live/forecast.json` (not committed).
- Every answer is checked before it replaces the stored copy: the right number of points, every
  variable present, at least 48 hours, hours in order one hour apart, no more than 5 % missing,
  every value inside physical limits. A bad answer is refused with its reason and the old copy
  stays. A damaged copy counts as no copy.
- Fuel moisture is computed from the forecast with the same formula as the record
  (`fuel_moisture_1h`), over the two past days first so it has settled by "now", and enters the
  simulator as a difference from the site's typical afternoon, exactly as recorded weather does.
- `POST /api/run` takes `forecast_start` (an hour). Wind speed, wind direction and fuel moisture
  then follow the forecast through the 16-hour run. `GET /api/live` reads what is stored and never
  goes online; `POST /api/live/refresh` tries a fetch and reports why it failed if it did.
- On the desk: a third weather choice, "Today's forecast", with the start hour from now to 24 hours
  ahead. The run is described by what the forecast says ("wind 2.8 m/s from the east, 26 °C,
  humidity 40 %") and by where its fuel moisture sits among recorded afternoons at that place.
- One line on every screen: when the forecast was fetched and how old it is; if a fetch failed, that
  the stored copy is in use; if the copy is over six hours old, to check it against what you see;
  that satellite detections are not connected (C2, decision D2).
- `FIRELINE_OFFLINE=1` stops every attempt to go online.

**Checked.** 29 tests (140 pass in all): a saved answer from the service is replayed into the
simulator and comes out number for number; 16 kinds of bad answer are refused and leave the copy in
place; no connection, a timeout and a damaged copy raise nothing. In a browser at 1440, 768 and
390 px in three states: fresh, nine hours old with no connection, nothing stored. No console errors,
no sideways scroll.

**What the first forecast said (FACT, fetched 20 Dec 03:47; one fetch, not a result).** At
Masinagudi at 14:00 today: wind 2.8 m/s from the east, 26 °C, humidity 40 %, fuel wetter than on
62 % of recorded January-to-April afternoons. A fire left alone burns 11 ha in 16 hours and both
responses hold it at 1 ha. December is outside the fire season, so a small fire is what the system
should say.

**Limits.**

- NOT MEASURED: how the forecast model differs from the ERA5 record the dryness scale was written
  from. The two are different weather models. A humidity bias between them would shift every
  forecast run wetter or drier. There is no overlap yet to measure it: the record ends in April.
- NOT VERIFIED: the forecast's own skill here. Mountain wind changes over hundreds of metres; the
  forecast points are 20 km apart and the screen says how far the one used is.
- The start snaps to the hour. Past the end of the forecast the last hour is held.
- The cable was not pulled. "No connection" was produced with the offline switch, which raises the
  same error the network library raises.
- The what-if controls (wind turn, crew lost, second fire) still apply on top of a forecast.

## 15a. Status at the first draft (about 17:15)

| Item | State |
|---|---|
| Environment: Python 3.11, GPU stack, solvers, 13 cached models | Ready, verified offline on 19 Dec |
| Git repository | Initialised, nothing committed yet |
| `fireline/config.py`, `fireline/physics.py` | Written, not yet tested |
| Simulator, forecast, units, optimiser, scorecard | Designed (this file), not built |
| Data pipeline, risk model | Waiting for data |
| Interface, briefing copilot | Not started |

## 15q. An incident on record, from the first report to the report afterwards (20 Dec, 04:35)

**Why.** Until now the desk answered one question once: "a fire here, in this weather, with these
units: what is the order?" A real fire does not stay as first reported. The wind turns, a crew is
late, smoke is seen somewhere else, and at the end somebody has to write down what happened. The
problem statement asks for resource management and for re-planning; roadmap package D is that.

**What was built.**

- **The record** (`fireline/incidents.py`). One SQLite file holds the roster, the incidents, every
  report from the field and every order issued. Rows are only added: the database itself refuses a
  change or a removal (triggers on every table), so the record can be trusted afterwards. A unit is
  on one open incident at a time. Time on an incident cannot run backwards, and a closed incident
  takes no more entries.
- **Re-planning** (`fireline/server.py`). Opening an incident fixes where the fire is and the weather
  as then known, and issues order 1 by unit name. Each report (wind changed, unit delayed, unit
  withdrawn, fire seen in a new place) re-makes the plan from the whole record and stores the new
  order together with what changed from the last one, in words: who moved, how far, who starts
  later, what the expected area and containment time now are. A note is recorded without a re-plan.
- **Units that are not there yet.** A unit based off the map sheet arrives late: a crew at 30 km/h
  over 1.4 times the straight distance, a helicopter at 150 km/h straight (ASSUMPTIONS, printed on
  the screen). The roster shipped is an example and says so; units can be added and removed.
- **The screen** (`web/src/components/incidents-view.tsx`, `open-incident.tsx`). On the desk, under
  the order sheet, the officer ticks units from the roster (nearest free ones are pre-ticked, busy
  ones cannot be ticked) and opens the incident. The Incidents view shows the list, the roster, the
  map and timeline of the chosen incident, the order in force with what changed, who does what with
  each unit's state, the form for a report from the field, and the whole record in order of time.
- **What leaves the desk** (`fireline/exports.py`). The order as plain text and as one A4 page with
  a map cut to the working area (ReportLab, Pillow); the fire edge and each unit's line as GeoJSON
  and KML with real coordinates (rasterio, Shapely), which open in any map tool or on a phone; and
  the after-action report as one page to print: expected at the first order, outcome with every
  report on record, what nobody acting would have cost, the timeline, every order, the units.

**Checked.**

- 167 automated tests pass, 27 of them on incidents: the database refuses a change or removal; a
  restart gives the same plan from the file alone; two open incidents do not share units or
  reports; an incident opened on a forecast keeps that weather after the forecast is gone; the
  exported coordinates are longitude-first, lie inside the region and near the fire; text typed
  into a report is shown in the after-action report and never run as markup.
- In a browser at 1440 px, on a throwaway record: a fire typed in near Coonoor, opened with five
  units; a wind change and a delayed crew entered, each producing a new order with its changes; a
  second fire at Masinagudi opened while the first was open (the five busy units could not be
  ticked; three free ones were offered); the first closed; the page reloaded with both incidents
  and the freed units as left. No console errors. At 768 and 390 px the page has no sideways scroll
  and reads in the order map, order, report form, record.
- The 120 earlier scorecard runs were repeated after the engine change (a unit can now be held)
  and none moved in area, actions or distance.

**A mistake found by looking.** The first browser run opened the second incident on the first
fire's plan: the "Open the incident" button could be pressed while the desk was still re-planning
for the new place. The button now waits until the plan on screen matches the form, and says why.
A second one: the briefing called a crew that was still driving to the fire "out of action". It
now says "still on the way".

**Not done, and said so.**

- Of the eight steps in roadmap 3.2, this covers 2 (fire reported, by click or typed position), 3,
  4, 6, 7 and 8, and the printing half of 5. Step 1 (the morning risk bulletin from the forecast,
  package F), the satellite detection in step 2 (C2, needs decision D2) and the phone page with QR
  code and Tamil in step 5 (package E) are not built yet.
- There is no report kind for "a unit has joined" or "this stretch of line is finished". The fire
  between reports is the simulator's, corrected only by "fire seen in a new place"; a reported fire
  edge cannot yet be drawn in.
- The forecast block of a re-plan is still computed from the ignition, not from the fire as it now
  stands.
- Units move in straight lines on the sheet; roads are drawn but not yet used for speed (H4).
- Areas and times in orders and reports are simulated. Every exported page says so.
- A re-plan takes about 3 to 6 s on this laptop (three strategies and a 24-member forecast).
  NOT MEASURED on other hardware.

## 15r. The order in the crew leader's hand (20 Dec, 04:48)

**Why.** An order that stays on the duty officer's screen has not reached anybody. The people who
act on it are crew leaders on a hillside with a phone, bright sun and a signal that comes and goes,
and many of them read Tamil before English. Roadmap package E.

**What was built.**

- **A page per unit** (`fireline/fieldpage.py`, served at `/order/<incident>/<unit number>`). It
  always shows the latest order for that unit: the task in large type (how many metres of line, how
  many burning edges), distance and direction from where the unit stood when the order was given,
  the coordinates of the start of its line with a link that opens a map app on the phone, when to be
  on task, when the fire is expected at its line, a map cut to its own stretch with the other units
  in grey, the wind, and what the other units are doing. Times are given both as time since the
  first report and as time on the clock.
- **"Fire at your line from".** For each unit this is the first time the fire would reach any cell
  of its line, or a neighbour of one, in the run where nobody acts, under the weather as reported.
  It is not called a pull-back time because a crew can rightly still be working further along its
  line after the fire has reached the near end. If the fire is there before the unit, the page says
  so in a marked sentence.
- **One file.** Style, text and map arrive in a single answer of about 29 kB in English and 32 kB in Tamil; the page fetches
  nothing else to be readable. Once a minute it asks the desk which order is the latest. If the
  answer is a newer one, it says so with a button; if there is no answer, it says since when and
  keeps showing the order it has.
- **Tamil** (`?lang=ta`). The same facts through fixed Tamil sentences; unit and place names stay
  as written. Before a Tamil page is sent, every number on it is compared with the English page; if
  they differ, the English page is sent instead.
- **Codes to scan.** The incident screen has a block "On the crews' phones" with one QR code per
  unit (made with the encoder that ships with ReportLab; no new library). The codes appear only if
  the desk can be reached on the local network, which the server checks by connecting to its own
  network address. Otherwise the block says how to start it (`--host 0.0.0.0`, same Wi-Fi or
  hotspot) and offers plain links.
- **What another device may see.** A request that does not come from the desk's own machine gets an
  order page or its version and nothing else: not the desk, not the record, and no way to enter a
  report. Everything else answers 403.
- **Paper.** The page has a print layout; the one-page PDF of the whole order is in 15q.

**Checked.**

- 176 automated tests pass, 9 of them here: text colours against the page (ink 17.3 to 1, secondary
  text 10.4 to 1; 7 to 1 is the stricter WCAG level and was taken as the floor for sunlight); every
  sentence exists in both languages with the same blanks and the same digits; the QR code reads back
  as the address (decoded with OpenCV); each unit's page carries its own task, place and times; a
  Tamil page with one changed number is not served; another device gets 403 for everything but its
  order page, and nothing it sends is entered.
- In a browser at 390 px, English and Tamil: no sideways scroll, body text 18 px, every button at
  least 48 px high, one network request per page. With the connection cut, the page kept its order
  and showed "no signal since" within a minute; after a report at the desk it showed "a newer order
  has been issued" within a minute, and the button loaded order 3.

**Not done, and said so.**

- **The Tamil has not been read by a Tamil speaker.** It was written by the AI tool we build with.
  The number check guards the figures, not the grammar or the choice of words.
- **Not tried on a real phone.** The server was not started on the network during this work, so no
  phone has scanned a code yet; the first start with `--host 0.0.0.0` will also make Windows ask
  whether to allow it through the firewall. The "open in a map app" link uses the `geo:` form, which
  Android understands and iPhones do not.
- The page stays readable without a signal only while it is open. It is not installed on the phone:
  a browser allows that only over HTTPS, which a laptop on a hotspot does not have.
- "Fire at your line from" comes from one simulated run with no response. The margin for a fire
  that moves faster than forecast (package G) is not in it yet.
- Readability in sunlight was measured as contrast, not tried outdoors.

## 15s. Anybody can run it (20 Dec, 05:09)

**Why.** Round 1 is judged from the repository. Until now the README told a judge to install
`requirements.txt`, which is the environment we trained in: PyTorch for a GPU, transformers and some
forty other packages, several gigabytes, none of which the duty desk uses. A judge who follows the
front page should have the desk on screen in minutes. Roadmap package K.

**What was built.**

- **`requirements-run.txt`**: the 20 libraries the desk, the simulator, the planner, the stored risk
  models, the exports and the tests need. No GPU and no deep-learning stack.
- **`run.bat` and `run.sh`**: the first run makes an environment in `.venv-run`, installs that file,
  and starts the desk; later runs start at once. `python -m fireline` is the same without the
  bootstrap, with `--lan` for the crews' phones, `--port` and `--no-browser`.
- **`Dockerfile`** and a `docker run` line, with the record of incidents kept in a volume. In a
  container every browser is another device, so the rule of 15r (other devices get order pages only)
  is lifted there by `FIRELINE_SHARE_DESK=1`, on purpose and in one place.
- **Tests on every push** (`.github/workflows/tests.yml`): install the short file on Linux, run the
  tests, check the freeze, start the desk and ask it for a plan. A badge on the front page shows the
  result.
- **`CHANGELOG.md`** (what was built when, from the commits) and **`VERSION`**.

**Checked: a clean copy.** The repository was cloned into an empty folder (20.7 MB), a new
environment was made with nothing in it, and the front page was followed.

| Step | Time on this laptop |
|---|---|
| `.\run.bat`, from the command to the desk answering (environment made, 635 MB installed, server up) | 56 s |
| The same two steps by hand on the first try: make the environment, install | 6 s, 75 s |
| First plan asked of the desk (three responses to one fire) | 2.1 s |
| The tests: 175 passed, 2 skipped because they need optional libraries | 174 s |
| Freeze check | matches |

**What the clean copy found, all fixed before this was pushed.**

- The loader for a dataset we did not make reads Excel and Parquet files, and neither reader was in
  the short requirements. Seven tests failed. On a judge's machine, and on ours with the organisers'
  data, an Excel file would have stopped the test run. `openpyxl` and `pyarrow` are now listed.
- One test imported the hosted-model client, which is optional. It now skips without it.
- `run.bat` typed without `.\` is not found in PowerShell. The front page says `.\run.bat`.
- pandas 3.1, which the clean install picked up, warns that one call in `fireline/risk.py` will be
  removed in pandas 4. It was replaced by the current name for the same thing (`day_of_year`); the
  requirements also stop below pandas 4.

**Not done, and said so.**

- **The container was written but not built.** Docker is installed on this laptop but was not
  running, and starting it and pulling a base image was left for a moment when somebody is at the
  machine. NOT TESTED.
- `run.sh` was not run: there is no Linux or macOS here. The automatic tests on GitHub run the same
  install and `python -m fireline` on Linux, which covers everything in it but the bootstrap lines.
- The install time depends on the connection. pip's own cache on this laptop already held some of
  the packages, so a machine that has never installed them will need longer, by the time it takes to
  download a few hundred megabytes. NOT MEASURED on such a machine.
- There is no licence file yet. Which licence to publish under is the team's decision, not a default.
- A hosted copy with a public link (K5) waits for decision D3.

## 15t. Crews on the roads, and every published number run again (20 Dec, 06:34)

Roadmap H4 (the road half) and package I. **This section replaces the result figures in sections 15b
to 15p wherever a ground crew is involved.** Those sections stay as the record of what was measured
when crews walked everywhere.

**What changed in the engine (FACT).** A step along a mapped road now costs a ground unit less than
its length. The cost of crossing a cell is the walking speed divided by the road speed: 1.8 km/h on
foot (3 cells in a 10-minute step, as before), 10 km/h on a track or path, 20 on a minor road, 30 on
a main road. A step between two cells costs its length times the mean of the two. Shortest ways are
found on those costs, so a crew goes round by road when that is quicker. Helicopters are unchanged.
The distance a unit has travelled is still counted on the ground. Code: `ROAD_KMH`, `road_factor`,
`FirelineEnv.refresh`, `_move` and `route_cells` in `fireline/env.py`.

**ASSUMPTIONS.** The three road speeds. That a crew has a vehicle wherever a road is mapped, with no
time to mount or dismount. That a road is open until fire is burning on it. Roads are from
OpenStreetMap and were not checked on the ground.

**Where the roads come from (FACT).** The region store (section 15n). The four original sheets take
their road layer from it: the two share a footprint, and their elevations differ by 0.02 to 0.31 m
on average with no shift of a cell. Road cells per sheet (track, minor, main): Masinagudi 19, 314,
69; Ooty 86, 1,270, 351; Coonoor 27, 1,405, 347; Mukurthi 62, 0, 0.

**Every strategy gets the same roads.** Travel is part of the environment, not of a planner.

**Checked.**

- Eight tests in `tests/test_roads.py`: the cost factor; a layer with no road in it changes nothing;
  a crew covers 5 km of main road in one step and 300 m on foot; a helicopter is unaffected; distance
  is counted on the ground; a withdrawn unit does not break the route lookup (a fault the incident
  tests found in the first version).
- **Generated terrain has no roads, so nothing there may change.** All 1,620 earlier runs that have a
  counterpart (1,440 of the 60-fire run, 180 of the two-crew run) were run again and are equal in
  every column: area, value lost, contained, actions, line cells, distance.
- **The whole evaluation, twice.** `python scripts/reproduce.py` runs twelve steps with fixed
  arguments and seeds: 16,620 fire runs in 1,013 s on 12 processes. It was run once on the working
  copy and once on the committed code (`f15ed7d`). The eleven tables of runs came out identical in the two, timing columns apart.
  The record of the second run is `data/results/reproduce.json`.

**Results with roads (FACT, simulated).** 400 fires on real terrain, 4 crews and 1 helicopter.

| Response | Area before roads, ha | Area with roads, ha | Actions | Distance, km | Minutes to containment |
|---|---|---|---|---|---|
| Left alone | 136.3 | 136.3 | 0 | 0 | not contained |
| Nearest flame | 13.5 | 9.9 | 9.0 | 16.7 | 203 |
| Head attack | 13.6 | 9.8 | 8.8 | 17.1 | 198 |
| Protect values | 13.7 | 9.8 | 10.0 | 17.2 | 203 |
| Greedy line | 9.5 | 5.1 | 21.3 | 22.9 | 176 |
| Minimum cut (ours) | 8.6 | 5.1 | 6.2 | 9.6 | 152 |

- Against nearest flame our planner burns 4.8 ha less a fire (95 % interval 3.7 to 6.0); less in 170
  fires, more in 29, of 400.
- **Against greedy line the area is the same: difference 0.0 ha (−0.2 to 0.2).** Before roads our
  planner led by 0.9 ha over all fires and by 1.7 ha on dry afternoons. That lead is gone. What is
  left is work and time: 15.1 fewer actions a fire (14.5 to 15.8; fewer in all 400), 13.3 km less
  travel (12.2 to 14.4), contained 24 minutes sooner (20 to 29).
- By site, greedy line minus ours: Masinagudi −0.2 ha (−0.4 to 0.1), Ooty −0.5 (−0.7 to −0.3),
  Coonoor −0.6 (−0.8 to −0.4), Mukurthi +1.3 (0.6 to 2.1). Greedy line is slightly better where there
  are many roads and worse where there are none.
- Value lost: greedy line loses 0.4 less than our planner (0.0 to 0.7).
- Worst days (80 fires): nearest flame 12.2 ha, greedy line 5.9, ours 5.8; actions 11.3, 20.5, 7.5;
  minutes 199, 143, 125.
- Surprises: a 90° wind turn costs our planner 0.5 ha (−0.1 to 1.3), a withdrawn crew 0.2 ha (0.0 to
  0.4); every fire is still contained.
- Planner with a part removed: no re-plan 111.3 ha and 6 % contained; no feasibility check 5.5 ha;
  with the wind ensemble 5.2 ha (no gain, as before).
- Fires started where the risk model expects them (240): nearest flame 8.0 ha, greedy line 4.1 (99 %
  contained), ours 3.7.
- Every spread rate doubled (400 fires): nearest flame 172.9 ha and 89 % contained, greedy line 40.6
  and 92 %, ours 46.0 and 98 %. Greedy line minus ours −5.4 ha (−12.4 to 1.0), which includes zero.
  Before roads our planner burned 155.9 ha at this rate: roads matter most when fire is fast.
- Every spread rate halved: every response about 1.6 ha; greedy line 1.9.
- Where the units wait (section 15g, run again, 1,020 runs): see [RISK_LINK.md](RISK_LINK.md). The
  risk-weighted waiting point moved at two sites between the first run and this one and one more
  recorded fire at Masinagudi qualifies as a start. Roads are not the cause: that point is chosen by
  straight-line distance. The first run was made at 21:45 on 19 December and the risk map file in
  `data/model/` was last written at 21:46, so this run is the one made on the frozen map.

**INFERENCE.** With roads a crew reaches almost any line in time, so building line one cell at a time
no longer arrives late, and a joint plan stops paying in hectares. It still pays in work, because a
planless crew treats many cells that a closed line does not need. On Mukurthi, with no roads, the
joint plan still burns less. This is what the half-rate run showed earlier from the other side: when
units are fast relative to the fire, every sensible response holds it.

**What this does to our claim.** The headline against nearest flame holds and is larger in
proportion (about half the area). The claim against the strongest baseline is now only about work and
time, on every kind of day. The README, the Round 1 brief and the user guide say so.

**The freeze.** `data/model/FROZEN.json` was written again and now records the unit settings and the
road speeds as well. No model file changed. Tag `frozen-before-organisers-data-4` on commit `f15ed7d`
is the freeze in force. **A mistake to record:** the first attempt at that commit failed on a quoting
error in its message, the tag command after it still ran, and tag `-3` was pushed on the previous
commit (`13da8ae`), which holds the same freeze as tag `-2`. We do not move or delete a pushed tag, so
`-3` stays and is to be ignored. The organisers' dataset had not been released or opened.

**For the organisers' data.** The loader reads no road layer, so that test runs with crews on foot,
exactly as the rehearsal did. The rehearsal's figures are unchanged.

**Tables that cannot drift.** `scripts/doc_tables.py` writes the result tables in the README and the
Round 1 brief from `data/results/evidence.json`; `tests/test_docs.py` fails if one differs, or if a
link in any document leads nowhere.

**The evidence page (06:42).** It now has a section "Against the strongest baseline we could build": all
six responses over the 400 fires with area, containment, actions, travel and minutes, the difference
from our planner with its interval, and greedy line against ours site by site. Its sentence is chosen
by the numbers: it says "the same area" only while the interval includes zero. Checked at 1440, 768
and 390 px: no sideways overflow of the page, no console errors.

**Not done.** The pull-back time (the other half of H4; done since, section 15u). The deck still shows three responses and its
figures are from before roads. The screenshots of the desk and of an incident in the README were
taken before roads; the orders in them would differ now. The growth check and the briefing-writer
check were not run again: neither involves a ground unit. The 20 new district points of package I.

## 15u. Pull-back time on every order (20 Dec, 08:56)

**What was asked.** Roadmap H4: "Every order carries a pull-back time: the last moment the unit can
leave before the fire reaches its way out."

**What it is.** For each ground crew with a task, the order now carries the way it would take to its
line (the cheapest way from where it stands, along roads where that is quicker) and, for every cell
of that way, the minutes needed to get back to it from the line. Against the fire as it runs *with
the order carried out*, each cell of the way is one of three things:

| The cell | What it means | What the order says |
|---|---|---|
| burned before the order was given | behind the fire | nothing |
| burns before the crew would pass it going in | the fire is across the way in first | "Fire across its way in at ..." |
| burns after the crew has passed | the way out is cut behind the crew | "Leave the line by ..." |

The time to leave by is the earliest, over the cells that burn behind the crew, of (when the cell
burns, less the minutes back to it), less a margin of 10 minutes (one step of the simulation;
ASSUMPTION). If that time comes before the crew can be on task, the order says so in red and tells
the desk not to send it by that way. Every ground crew's page also gives the time to get back to
where it set out. A helicopter gets none of this.

**FACT (from the code).** Flame stops a ground unit; burned ground does not (`fireline/env.py`,
`refresh`). That is why a cell that burns before the crew arrives is a warning and not a time.

**Two definitions tried and dropped.**
1. *Against the fire if nobody acts, at the line and on the way.* Over 48 fires, 47 of 65 ground
   units had fire beside their line as the order was given, because the planner builds line at the
   fire's edge. A time that says "leave now" to almost everyone says nothing.
2. *Against the fire with the order carried out, any cell of the way.* Over 80 fires, 7 of the 8
   units with a time had one before they could start. Looking at each: the fire crossed their way in
   before they got there. That is a different message, so it became the second row above.

**MEASURED, 80 example fires** (4 sites, dry day and worst days, 10 seeds each; every one had an
order; 109 ground units with a task): way expected to stay open 101; fire across the way in before
the crew arrives 6; a time to leave by 2. Of those two, one has 36 minutes on its line (Ooty, worst
days, seed 9: on task at 1 h 10 min, leave by 1 h 46 min) and one has a time before it can start
(Masinagudi, worst days, seed 4: a direct attack on a burning edge, where the cell it comes in by
burns a few minutes after it arrives). So on fires the plan contains, the message is nearly always
"your way out stays open, and getting back takes N minutes". That is the honest result, not a
dramatic one.

**Where it shows.** Desk, both "Who does what" tables: a line under the task, only when the way is
not expected to stay open, with a note under the table. Copied order and text order: the same words
at the end of the unit's line. PDF: a "Leave the line by" column and a note. GeoJSON: `leave_by` on
each unit's line. After-action report: on each order's unit lines. Phone page: a block under the two
times, in English and Tamil with the same numbers (the Tamil page is still refused if its numbers
differ). When an order is re-made and a way out that was open is now cut, or the time is 20 minutes
or more sooner, "What changed" says so. Orders stored before today have no such field and show
nothing.

**Code.** `FirelineEnv.route` (the way, with the travel left from each cell; `route_cells` now uses
it), `server.add_leave` and `LEAVE_MARGIN_MIN`, `exports.leave`, `fieldpage` strings `leave`,
`wayout`, `wayin`, `leave_way`, `leave_crossed`, `leave_clear`, `back`, `leave_late`,
`LeaveLine` in `web/src/components/incident-view.tsx`.

**Checked.** `tests/test_pullback.py`, 10 tests: each of the three cases on made-up ground, a time
before the start, helicopters and idle units, the way itself (starts at the unit, ends within one
cell of the line, 24 cells for 24 cells), "What changed", every order from the desk against its own
run, and the phone page in both languages for each case. All 196 tests pass. The freeze check
matches. `reproduce.py --check --only crews2`: 360 fire runs, the same results as the record, so the
change to the engine's route lookup altered no result. In the browser at 1440, 768 and 390 px, with
the three cases written into the desk's answers: both tables and the phone page, no sideways
overflow, no console errors. First version put the line in the narrow time column, where it broke in
the middle of a time; it now sits under the task.

**Limits.**
- One simulated run, the wind as last given. Smoke, spotting and a wind change are not in it.
- Only the way the crew came in. It does not look for another way out or a safety zone.
- The margin is 10 minutes for everyone; a real margin depends on the crew and the ground.
- A cell counts from the minute it starts to burn, and as open again once it has burned out; how
  long a road stays impassable after the front has passed is not modelled.
- The Tamil sentences were not read by a Tamil speaker.

**A mistake during the check.** A browser check of mine clicked the first button in the roster
panel, which was "Remove", twice, on this machine's own desk record. Two example units were retired.
The record is append-only and refused a direct undo, so both were added again through the desk; the
roster has the same eight units, with the two retirements on record. Browser checks now refuse every
request that is not a read, and run against the separate check record.

## 15v. How close to the best possible (20 Dec, 10:08)

**What was asked.** Roadmap H2: "On small cases where every plan can be tried, compare ours with the
best one. Report the gap."

**What was done.** Three measurements, all by `python scripts/gap.py --jobs 12` (about 12 minutes),
recorded in `data/results/gap.json`; `--check` runs them again and compares.

### 1. A floor under every plan, on the 400 real fires

The small cases answer the question as asked, but a judge will ask about the real fires. On those,
trying every plan is out of reach, so we bound it from below instead (`fireline/bound.py`).

**The argument.** Take the fire with nobody acting. An action on a cell changes nothing until two
things have happened: a unit has got there, and the fire has too (a line built ahead of the fire has
no effect until the fire would have crossed it; a flame can only be put out once it burns). For each
cell take the later of those two times, and over all cells the earliest. Before that minute the fire
is the same under every plan, so every cell that burns before it burns under every plan.

Everything is counted in the units' favour, so the floor cannot be too high: flames never block the
way, no unit is delayed or withdrawn, a helicopter never waits for water and is given the cell it
gains by rounding, every flame is weak enough to attack. The engine also moves a ground unit for free
when the fire is about to reach where it stands; that can only happen at a cell the fire reaches in
that step, where the unit could already have acted, so it cannot bring an effect forward.

**MEASURED, 400 fires (20 a kind at four sites, six responses each, with roads).** The floor averages
2.90 ha. The area already burned when the units may set out averages 2.54 ha, and the first minute
anything can change is on average minute 67.

| Response | Area burned, ha | Above the floor, ha (95 %) | At the floor | Within 1 ha | Worst, ha above |
|---|---|---|---|---|---|
| Left alone | 136.26 | 133.36 (124.58 to 142.03) | 0 | 0 | 508 |
| Nearest flame | 9.91 | 7.01 (5.67 to 8.44) | 103 | 192 | 104 |
| Head attack | 9.79 | 6.88 (5.37 to 8.50) | 105 | 200 | 186 |
| Protect values | 9.81 | 6.91 (5.62 to 8.33) | 100 | 183 | 104 |
| Greedy line | 5.14 | 2.24 (1.78 to 2.77) | 187 | 283 | 43 |
| Minimum cut (ours) | 5.12 | 2.22 (1.76 to 2.77) | 162 | 278 | 44 |

By kind of day (floor; ours; greedy line; nearest flame, ha): dry day 2.23; 3.08; 3.23; 4.29. Two
fires 2.23; 4.26; 4.41; 6.46. Worst days 3.35; 5.85; 5.91; 12.22. Wind turn 3.35; 6.39; 6.10; 14.16.
Crew lost 3.35; 6.01; 6.04; 12.41. (The floor ignores the second fire, the wind turn and the lost
crew, which is in the units' favour.)

**What it says.** No plan can save more than 2.2 ha a fire on average over ours. On 162 fires ours
burned exactly the least possible. Greedy line is on the floor more often (187 fires), level with us
on the mean.

**What it does not say.** The floor is not the best plan. On a given fire the best plan lies between
the floor and what the better response achieved, and we do not know where.

**Check that it is a floor.** Of the 2,400 runs, 0 burned less than the floor of their fire. The test
`test_no_response_ever_burns_less_than_the_floor` repeats that on generated terrain, with the
work-free planner included.

### 2. The best plan itself, on small cases

**A small case** (`fireline/exact.py`, `small_case(k)`): a 17 by 17 cell map with a patch of fuel of 3
to 6 by 4 to 8 cells (a few of them bare), tilted up to about 7 degrees, steady wind of 2 to 8 m/s
from any direction, one fire, one crew (even k) or two (odd k) waiting 2 to 5 cells from the patch,
called out after 20 to 60 minutes. No helicopter, no embers. 24 hours.

**A plan** is what each crew treats and in what order. Whenever a crew has nothing to do it is given
one cell (any cell that will burn if nothing more is done, or any burning edge cell it is able to put
out) or told to stop. It goes there by the engine's own movement and treats the cell at the first
step it can, as every response does. The search tries every such sequence.

**Why it finishes.** A branch is dropped (a) once it has burned as much as the best plan found so far,
(b) when the floor of part 1, measured from where the branch stands, is already that much, (c) when
its state (fire, crews, step) was reached before. None of the three can remove a better plan. The
search starts from the best any response achieved, so it only has to look for something better.

**MEASURED, 200 cases.** 199 solved to proof (100 with one crew, 99 with two); case 97 hit the limit
of 300 choices and is left out. Mean patch 25.5 cells. Choices examined: 6 on average. The best plan
burns 2.03 cells on average; the floor of part 1 on these cases is 1.82, and the best plan equals the
floor in 181 of 199. In 7 cases the search found a plan better than every response.

| Response | Cells burned | Above the best plan | Cases where it is the best plan | Worst, cells above | Actions |
|---|---|---|---|---|---|
| Nobody acts | 20.33 | 18.30 | 1 | 42 | 0 |
| Nearest flame | 4.65 | 2.63 | 82 | 23 | 3.97 |
| Greedy line | 2.09 | 0.07 | 187 | 2 | 6.92 |
| Minimum cut as shipped | 2.69 | 0.66 | 136 | 10 | 3.58 |
| Minimum cut, work free | 2.13 | 0.10 | 183 | 3 | 3.89 |
| The best plan | 2.03 | 0 | 199 | 0 | not counted |

Cells are those burned within the 24 hours. With nobody acting, and in at least one case with our
planner as shipped, the fire was still burning at the end; in every case with the other three
responses it was over.

**What it says.** On cases this small greedy line is the nearest to the best plan. Our planner as
shipped is two thirds of a cell above it, and the reason is its own objective, not a failure to find
the line: it prices one action at 2 cells (`lam = 2.0`), so it lets a few cells go when stopping them
costs more actions than they are worth. With that price set to 0.1 it is within a tenth of a cell of
the best plan, using 3.89 actions against greedy line's 6.92.

### 3. Does the price matter on real fires?

The same 400 fires, our planner with one action priced at 2.0 (as shipped), 1.0, 0.5 and 0.1 ha:

| Price of an action, ha | Area burned, ha | Actions | Above the floor, ha | Less than as shipped, ha (95 %) |
|---|---|---|---|---|
| 2.0 (shipped) | 5.12 | 6.2 | 2.22 | 0 |
| 1.0 | 5.10 | 6.1 | 2.20 | 0.02 (-0.02 to 0.07) |
| 0.5 | 5.12 | 6.2 | 2.22 | 0.00 (-0.06 to 0.06) |
| 0.1 | 5.08 | 6.3 | 2.18 | 0.04 (-0.10 to 0.17) |

No. On a real fire hundreds of hectares are at stake and the price of a handful of actions does not
change the cut. Every fire is contained at every price. **The shipped setting stays** (and with it
the freeze): changing it would buy nothing we can measure.

INFERENCE: the 2.2 ha between our planner and the floor on real fires is therefore not the price of
work. The likely cause is time: after the first unit can act, the fire keeps growing while the line
is built, and the floor gives the units that time for free.

### What was tried and dropped

- A floor for each branch of the search from a quick forecast instead of running the fire: the quick
  forecast ignores progress already made along an edge, so it can put the first effect too late and
  the floor too high. Not safe, not used.
- The case maker was changed twice after results had been read, and that should be known. The first
  set (patches of at most 30 cells, called out after 10 to 30 minutes, 12 hours) was too easy: the
  best plan equalled the floor in 59 of 60 cases and some fires were still burning at the end. The
  second is the published one. A third, harder (called out after 30 to 90 minutes, crews up to 6 cells
  away), had 4 of 60 cases solved after nine minutes and was stopped. The order of the responses was
  the same in the first two sets, on 60 cases each: above the best plan, greedy line 0.08 and 0.07,
  ours as shipped 0.82 and 0.78, ours with work free 0.08 and 0.15.
- 200 cases with a limit of 2,000 choices: one case ran for more than ten minutes. The limit was set
  to 300 and that case is reported as unsolved.

### Code and checks

`fireline/bound.py` (`first_action_step`, `floor`), `fireline/exact.py` (`small_case`, `best_plan`,
`solve_case`, `summary`), `scripts/gap.py`, `tests/test_gap.py` (13 tests: when a unit can first act,
the floor on flat ground, no unit means everything is the floor, no response below the floor, a copy
of a run is independent, a case is the same every time, the best plan lies between the floor and
every response, the plan found gives its own result when carried out again and nothing beats it, a
search cut short says so).

### Limits

- The floor is a bound, not an optimum, and it is loose by an unknown amount on real fires.
- The exact search covers ground crews only, steady wind, no embers, patches of at most 48 cells.
- A plan in the search never tells a crew to walk somewhere and wait, and a crew always stands where
  the engine's shortest way puts it. A plan outside that family could in principle do better.
- "Best" means fewest cells burned. Value at risk, work and time are not in it.
- Not on the evidence page or in the deck yet.

## 15w. Coordination, measured (20 Dec, 11:05)

**What was asked.** Roadmap H3: "Idle unit-minutes, units sent to the same cell, area saved per
action, for every strategy." The problem statement lists multi-agent coordination among its criteria;
until now we had argued it and not measured it.

**How.** `fireline/coordination.py` runs a response exactly as the scorecard does and writes down, for
every step from the call-out to containment (or to the end of the run if the fire is never
contained), what each unit did:

| Class | Meaning |
|---|---|
| acting | it treated at least one cell |
| travelling | it did not act and ended the step somewhere else |
| resting | it did neither and could not have acted (rest after 12 actions, refill, or held back) |
| idle | it did neither and was free to |

A **doubled order** is a unit told to treat a cell that another unit was told to treat in the same
step, counted only for units able to act. **Area saved** is the area with nobody acting less the
area with the response.

**Check.** The area of each of the 2,400 runs was compared with the scorecard's table
(`outputs/scorecard_real_six.csv`): the largest difference is 0. Watching a run does not change it.

**MEASURED, 400 real-terrain fires, six responses** (`python scripts/coordination.py --jobs 12`, 100 s;
record `data/results/coordination.json`; means per fire):

| Response | Doubled orders | Fires with any | Idle, unit-min (share) | Acting | Travelling | Resting | Unit-min in all | Actions | Saved, ha | Per action | Per unit-hour |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Nearest flame | 13.44 | 345 | 372.1 (53.3 %) | 87.3 | 175.1 | 63.2 | 697.8 | 9.0 | 126.3 | 14.02 | 10.86 |
| Head attack | 15.99 | 344 | 351.3 (51.3 %) | 81.5 | 187.8 | 63.7 | 684.3 | 8.8 | 126.5 | 14.45 | 11.09 |
| Protect values | 13.09 | 348 | 361.9 (52.0 %) | 97.6 | 172.7 | 63.6 | 695.7 | 10.0 | 126.5 | 12.61 | 10.91 |
| Greedy line | 0 | 0 | 116.6 (20.3 %) | 212.1 | 194.3 | 51.6 | 574.7 | 21.3 | 131.1 | 6.16 | 13.69 |
| Minimum cut (ours) | 0 | 0 | 301.6 (66.1 %) | 56.8 | 69.5 | 28.1 | 456.0 | 6.2 | 131.1 | 21.23 | 17.26 |

Paired, ours against greedy line: idle time 184.9 unit-minutes **more** (168.0 to 204.2; more in 392
fires, fewer in none); unit-minutes from call-out to containment 118.7 fewer (98.0 to 139.6); actions
15.1 fewer (14.5 to 15.8, fewer in all 400). Ours against nearest flame: doubled orders 13.4 fewer
(12.1 to 14.8); idle time 70.5 fewer on the mean (45.3 to 97.6) but fewer in only 171 fires and more
in 192; unit-minutes 241.8 fewer (200.0 to 285.3).

**What it says.**
- Sending two units to one cell is what the reactive responses do, about 13 to 16 times a fire, in
  345 of 400 fires. Neither line-planning response ever does it. That is the plainest measure of
  coordination here and both planners pass it.
- Per action and per unit-hour our planner saves the most: 21 ha an action against 14 for nearest
  flame and 6 for greedy line.
- Our planner does not keep its units busy. Two thirds of its unit time is idle. It finds a short
  line, gives it to the units that can reach it soonest, and leaves the rest where they stand.

**What it does not say.** That idle units are a fault. Greedy line keeps them busy (20 % idle) and
burns the same area (section 15t), and the price experiment (section 15v) shows that telling our
planner work is free does not reduce the area either. INFERENCE: the idle units are spare capacity
on these fires, not lost opportunity. We did not find a use for them; we have not shown there is
none. An officer could read the idle share as units that can be released to another incident.

**Limits.** Idle is counted the same whether a unit stands at its station or beside the fire. A unit
walking away from the fire for safety counts as travelling. Doubled orders count only the first cell
of an order, not the second cell a helicopter may be given in the same step. One number of units
(four crews, one helicopter); with fewer units the idle share will be lower.

**Code and tests.** `fireline/coordination.py`, `scripts/coordination.py`, `tests/test_coordination.py`
(7 tests: watching a run does not change it, for three responses; every unit step is in exactly one
class; a response that does nothing is idle throughout; two units sent to one cell are counted and
two sent apart are not; orders before the call-out are not counted).