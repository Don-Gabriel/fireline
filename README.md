# FIRELINE

Wildfire simulation and containment intelligence. Built during Ooty Hacks 2026
("The Summit Expedition"), Mission 01: The Fireline, 19–20 December 2026.

**Status: work in progress.** The simulator, the firefighting units, two baseline strategies
and our containment planner run and are tested, on generated terrain and on four real
Nilgiris sites (real elevation, land cover and recorded weather). The organisers' datasets
have not been released yet, and the unit rules are placeholders. The fire-risk model and the
interface are built. The spread rate has been checked against 393 real fires seen twice by
satellite: the scale is right, the year-to-year differences are not explained, and it is not
fitted to them.

## What it does

- **Fire simulator.** A 64 × 64 grid of 100 m cells stepped every 10 minutes. Each cell
  records the minute it ignites, so fire can cross several cells in one step or take many
  steps to cross one. Spread rate uses the published Rothermel wind and slope factors and
  Anderson's fire-shape ellipse; the base spread rate is a parameter to be fitted to data.
  Wind is weaker under tree canopy than in the open, so grass carries a wind-driven fire
  faster than forest. Optional ember spotting lets an intense fire jump a thin control line.
- **Forecast.** Minutes until fire reaches every cell, solved as a shortest-path problem. A wind
  ensemble is available but off by default: our own ablation showed it did not help.
- **Units.** Ground crews and a helicopter with speed, capacity and cooldown. They can build
  fireline on unburned cells or extinguish burning edge cells that are not too intense.
- **Containment planner.** Finds the cheapest set of cells to treat that separates the fire
  from everything else, restricted to cells a unit can reach before the fire does. This is a
  minimum-cut problem. It re-plans every 30 minutes and whenever the wind changes.
- **Scorecard.** Runs every strategy on identical scenarios and reports paired differences
  with confidence intervals.
- **Check against real fires.** `scripts\validate_growth.py` takes every fire the VIIRS satellite
  saw on two passes in a row, runs it in the simulator under the recorded weather, and compares how
  far it moved. The simulated distance is 0.4 to 1.8 times the observed one depending on the year.
  A rate fitted on 2017 to 2020 fails on 2021 to 2024, so the rate is kept and the scorecard is
  repeated at half and at double the rate (`scripts\scorecard.py --spread`). Section 15i of the plan.
- **Data-quality pipeline.** Every table and map layer is checked before use (types, ranges,
  duplicates, gaps, spikes, missing values) and a report of everything found and done is
  written to [docs/DATA_QUALITY.md](docs/DATA_QUALITY.md). A fault-injection test plants known
  errors in a clean table and measures what the cleaner recovers.
- **Fire-risk model.** The chance that a 1 km cell of the Nilgiris region has a detected fire
  on a given day, from weather, terrain, land cover and satellite fire records. Each test year
  is predicted from earlier years only. Results: [docs/RISK_MODEL.md](docs/RISK_MODEL.md).
- **Risk model linked to the simulator.** Scenario fires can start in proportion to predicted
  risk or where satellites recorded a real fire, and the units' station can be placed from the
  risk map. A like-for-like test on recorded fires the map never saw is in
  [docs/RISK_LINK.md](docs/RISK_LINK.md); it reports that a plain central station does as well.
- **Interface.** A local web application. *Plan an incident*: mark a fire on the map, enter the
  wind and dryness (or pick a recorded day) and the units available, and get an order sheet (who
  builds what, where, starting when), a forecast of where the fire goes if nobody acts, and a
  written briefing to copy or print. *Compare three responses*: the same fire under no response,
  nearest flame and the planner, with what-if controls (wind turn, lost crew, second fire). Also
  the regional risk map and the evidence with intervals. Start it with `.venv\Scripts\python -m uvicorn fireline.server:app --port 8000`
  and open http://localhost:8000. It needs no Node and no connection. Front end in [web/](web/README.md).
- **Hosted-model briefing (optional, online).** The order's briefing can be rewritten, or put
  into Tamil, by a hosted language model on Adaption. Every number in the answer is checked
  against the simulator state; an answer that fails, or no connection, leaves the template text.
  `scripts\copilot_eval.py` measures how often the model passes.
- **Small briefing model (trained, below target).** `scripts\make_teacher_dataset.py` has the hosted model write
  briefings for simulator states and keeps only those that pass the number check;
  `scripts\finetune_briefing_model.py` uploads them and manages a fine-tune of a 2-billion-parameter
  model on Adaption, small enough to try offline. The run finished with a best win rate of 0.20 against
  a target of 0.70, so it is not used in the product. See section 15g of the plan.
- **Briefing generator.** Turns a simulation state into a plain-language incident briefing,
  with a check that every number in the briefing exists in the state.

## Run it

```
python -m venv .venv
.venv\Scripts\python -m pip install -c constraints.txt -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cu126
.venv\Scripts\python -m pytest tests
.venv\Scripts\python scripts\scorecard.py --seeds 20 --conditions steady windshift second_ignition severe
.venv\Scripts\python scripts\render_compare.py --seed 19 --condition severe
.venv\Scripts\python scripts\scorecard.py --sites masinagudi ooty coonoor mukurthi --seeds 20
.venv\Scripts\python scripts\render_sites.py
.venv\Scripts\python scripts\build_risk_model.py
.venv\Scripts\python scripts\risk_link_experiment.py --jobs 8
.venv\Scripts\python scripts\scorecard.py --sites masinagudi mukurthi --seeds 20 --ignition risk --jobs 8
.venv\Scripts\python scripts\validate_growth.py
.venv\Scripts\python scripts\scorecard.py --sites masinagudi ooty coonoor mukurthi --seeds 20 --spread 2.0 --jobs 8 --out outputs\scorecard_real_spread2.csv
.venv\Scripts\python scripts\build_evidence.py
.venv\Scripts\python -m uvicorn fireline.server:app --port 8000
```

Everything above runs offline. `scripts\fetch_real_data.py` and `scripts\fetch_fire_records.py`
go online once and their output is already cached in `data/real/`. `scripts\copilot_eval.py`,
`scripts\adaption_tools.py`, `scripts\make_teacher_dataset.py`, `scripts\finetune_briefing_model.py`
and the two hosted-model buttons in the interface need a connection
and an Adaption key; nothing else does.

The core needs only NumPy, SciPy, pandas and matplotlib. `requirements.txt` lists the wider
toolkit prepared for the event.

## Layout

```
fireline/   physics, landscape, realdata, sim, forecast, env (units), policies, mincut, scenarios,
            dataquality, region, risk, risklink, growth (check against satellite records), briefing,
            server (local API), copilot (optional hosted model)
web/        the interface (Next.js); web/out is the built site the Python server serves
scripts/    scorecard, render_compare, render_sites, build_risk_model, risk_link_experiment, fetch_real_data,
            fetch_fire_records, make_briefing_dataset, adaption_tools, build_evidence, copilot_eval,
            make_teacher_dataset, finetune_briefing_model, validate_growth
tests/      physics and simulator consistency, spotting and safety, planner, real data,
            data quality and risk features, risk link, growth check, briefing number check, the local API
docs/       FIRELINE_PLAN.md (research, design, results, audit), DATA_QUALITY.md, RISK_MODEL.md,
            RISK_LINK.md, DISCLOSURE.md
            deck/: source of the 16-slide presentation (one HTML file per slide)
data/       briefings.csv: situation-to-briefing pairs generated by our own simulator
            briefings_teacher.csv: the same situations written up by a hosted model, number-checked
            real/: cached elevation, land cover, weather and fire records for the Nilgiris
            model/: the trained fire-risk model and its risk maps
            results/: evidence.json, the measured results the interface shows
```

## Read next

- [docs/FIRELINE_PLAN.md](docs/FIRELINE_PLAN.md): the full plan, what is fact and what is
  assumption, measured results and what is still wrong.
- [docs/DISCLOSURE.md](docs/DISCLOSURE.md): libraries, models, platforms and AI tools used.
