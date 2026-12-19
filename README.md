# FIRELINE

[![tests](https://github.com/Don-Gabriel/fireline/actions/workflows/tests.yml/badge.svg)](https://github.com/Don-Gabriel/fireline/actions/workflows/tests.yml)

Wildfire simulation and containment planning for the Nilgiris, on real terrain and recorded weather.
Built during Ooty Hacks 2026 ("The Summit Expedition"), Mission 01: The Fireline, 19 to 22 December 2026,
by team Volente Dynamics (OTY167). What was built when: [CHANGELOG.md](CHANGELOG.md).

![The same fire under three responses: left alone, nearest flame, and our minimum-cut planner](docs/img/compare.png)

**The idea.** Crews usually chase the nearest flame. We instead ask: what is the cheapest line that
separates the fire from everything else, using only ground a unit can reach *before the fire does*?
That is a minimum-cut problem with a race condition. We solve it exactly, and solve it again every
30 minutes and whenever the wind changes.

**The result.** On 80 fires started on the worst days in eight dry seasons of recorded Nilgiris
weather, with the same fire, the same weather and the same units for both responses:

| | Nearest flame | Minimum cut (ours) | Change |
|---|---|---|---|
| Area burned | 17.3 ha | **10.7 ha** | 38 % less |
| Firefighting actions | 15.7 | **11.3** | 28 % fewer |
| Distance travelled by units | 14.8 km | **10.4 km** | 30 % less |
| Time to containment | 242 min | **179 min** | 63 min sooner |

Left alone, the same fires burn 157 ha. The saving is 6.6 ha per fire, 95 % interval 4.2 to 9.3.

**Against the strongest baseline we could build.** Nearest flame is a simple response, so we added
three more and kept whichever did best. On the worst days that is *greedy line*: each unit builds line
ahead of the fire one cell at a time, with no joint plan. It burns 11.2 ha, which is not separable from
our 10.7 (difference 0.5 ha, interval −0.4 to 1.4). It gets there with 25.4 actions against our 11.3
and 19.5 km against our 10.4, and contains the fire in 219 minutes against 179. So the fair claim on
the worst days is: the same area held with less than half the work, 40 minutes sooner. On a dry
afternoon and with two fires our planner burns less than every baseline (table below).

Every figure in this file is read from [data/results/evidence.json](data/results/evidence.json),
which a script builds from the raw runs.

## What is in the box

| Part | What it does | Where |
|---|---|---|
| Fire simulator | 64 × 64 grid, 100 m cells, 10-minute step. Rothermel wind and slope factors, Anderson's fire ellipse, canopy wind sheltering, ember spotting. Each cell stores the minute it ignites. | [sim.py](fireline/sim.py), [physics.py](fireline/physics.py) |
| Forecast | Minutes until fire reaches every cell, solved as a shortest-path problem. | [forecast.py](fireline/forecast.py) |
| Units | Ground crews and a helicopter with speed, capacity and cooldown. | [env.py](fireline/env.py) |
| Containment planner | Exact minimum cut over cells a unit can reach before the fire. Re-plans in 7.5 ms on average. | [mincut.py](fireline/mincut.py) |
| Baselines | Four responses the planner is compared with: nearest flame, head attack, protect values, greedy line. | [policies.py](fireline/policies.py) |
| Fire-risk model | Chance of a detected fire per 1 km square per day, from weather, terrain, land cover and satellite records. Each year is predicted from earlier years only. | [risk.py](fireline/risk.py), [RISK_MODEL.md](docs/RISK_MODEL.md) |
| Data-quality pipeline | Checks every table and map layer before use and writes down what it found and did. | [dataquality.py](fireline/dataquality.py), [DATA_QUALITY.md](docs/DATA_QUALITY.md) |
| The whole region | Elevation, land cover, roads, water and 464 named places for 79 × 72 km at 100 m. A fire can be planned at any point in it. | [district.py](fireline/district.py), [DISTRICT_DATA.md](docs/DISTRICT_DATA.md) |
| Check against real fires | Runs 393 fires the satellite saw twice and compares how far they moved. | [growth.py](fireline/growth.py), plan section 15i |
| Today's forecast | The hourly forecast for the region, checked and stored. A fire can be planned on it hour by hour. With no connection the stored copy is used and every screen says how old it is. | [live.py](fireline/live.py) |
| Incident record | Open an incident with named units from a roster. Each report from the field (wind changed, unit delayed, unit withdrawn, fire seen elsewhere) re-makes the plan and shows what changed. Nothing on record can be altered. Ends in a one-page after-action report. | [incidents.py](fireline/incidents.py), plan section 15q |
| What leaves the desk | The order as text or a one-page PDF with its map; the fire edge and the line to build as GeoJSON and KML for any map tool. | [exports.py](fireline/exports.py) |
| Order on a phone | One page per unit, opened by a code scanned from the desk: task, map, when to be on task, when the fire is expected at its line. English or Tamil with the same numbers. Stays readable when the signal drops and says when a newer order is issued. | [fieldpage.py](fireline/fieldpage.py), plan section 15r |
| Duty-desk interface | Click anywhere on a map of the region, or type a latitude and longitude, and get an order sheet: who builds what, where, starting when. Runs offline. | [server.py](fireline/server.py), [web/](web/README.md) |
| Briefing writer | A hosted language model rewrites the order in English or Tamil. Every number is checked against the simulator state. | [copilot.py](fireline/copilot.py), [briefing.py](fireline/briefing.py) |

![The duty desk: a fire marked on the map, the forecast if nobody acts, and the order for each unit](docs/img/desk.png)

![An open incident after two reports from the field: the order in force, what changed, and each unit's state](docs/img/incident.png)

<p>
<img src="docs/img/phone_en.png" width="270" alt="One crew's order on a phone, in English: task, place, times and map">
<img src="docs/img/phone_ta.png" width="270" alt="The same order in Tamil, with the same numbers">
</p>

![A fire typed in by latitude and longitude near Coonoor: the region map on the left, roads and village names on the sheet](docs/img/desk_anywhere.png)

## Results on real terrain

Four Nilgiris sites (Masinagudi, Ooty, Coonoor, Mukurthi), 20 fires per site and condition, 4 ground
crews and 1 helicopter. Hectares burned.

| Condition | Left alone | Nearest flame | Minimum cut | Saved, 95 % interval |
|---|---|---|---|---|
| A dry afternoon | 84.0 | 5.4 | **3.8** | 1.6 (0.6 to 2.9) |
| One of the worst days on record | 157.0 | 17.3 | **10.7** | 6.6 (4.2 to 9.3) |
| A dry afternoon, second fire after four hours | 117.3 | 8.1 | **5.2** | 2.9 (0.8 to 6.5) |
| A worst day, wind turns 90° after two hours | 165.9 | 19.2 | **11.8** | 7.4 (3.9 to 11.6) |
| A worst day, a crew is withdrawn after two hours | 157.0 | 17.3 | **11.4** | 5.9 (3.7 to 8.4) |

On these runs both responses contain every fire. The wind turn, the lost crew and the second fire
are not told to the planner in advance; it re-plans when they happen.

The same 80 fires per condition against all four baselines. Hectares burned, then actions in brackets.

| Condition | Nearest flame | Head attack | Protect values | Greedy line | Minimum cut |
|---|---|---|---|---|---|
| A dry afternoon | 5.4 (5.2) | 5.2 (5.0) | 5.6 (5.6) | 5.5 (20.0) | **3.8 (4.2)** |
| One of the worst days on record | 17.3 (15.7) | 16.7 (15.1) | 17.4 (16.6) | 11.2 (25.4) | **10.7 (11.3)** |
| A dry afternoon, second fire after four hours | 8.1 (7.7) | 8.7 (7.4) | 8.7 (7.9) | 7.5 (35.7) | **5.2 (5.8)** |
| A worst day, wind turns 90° after two hours | 19.2 (16.5) | 20.5 (16.6) | 19.3 (17.6) | **11.7** (26.5) | 11.8 (**12.0**) |
| A worst day, a crew is withdrawn after two hours | 17.3 (15.6) | 16.8 (15.0) | 17.4 (16.6) | 11.7 (24.9) | **11.4 (11.5)** |

Against greedy line the area saved is 1.7 ha on a dry afternoon (1.3 to 2.1) and 2.3 ha with two
fires (1.6 to 3.0). On the three worst-day conditions it is 0.5, −0.2 and 0.3 ha, all with intervals
that include zero. Head attack sends every unit to the fastest-moving edge it can put out. Protect
values rings a valuable place when the fire is within two hours of it and otherwise attacks the
nearest flame; in these fires it rarely gets the chance, and it is no better than nearest flame. The same comparison holds on
generated terrain (240 paired fires) and when fires start where the risk model says they are likely
(240 paired fires).

**Fire-risk model.** Tested on 2,570,976 square-days from 2020 to 2024, of which 879 had a fire.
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
- **At half and double the spread rate.** At half the rate both responses stop every fire at the same
  size and minimum cut travels half as far. At double the rate minimum cut burns less in four of five
  conditions (167 against 225 ha on the worst days). With a crew withdrawn there is no difference, and
  at that rate neither response contains every fire.
- **Data quality.** A test plants known errors in a clean table and measures what the cleaner
  recovers: 1,889 planted faults found and repaired.
- **The briefing writer.** On 40 incident states the hosted model's English passed the number check
  40 times out of 40, and its Tamil 39 out of 40. A failed answer, or no connection, leaves the
  template text.
- **Tests.** 177 automated tests: fire runs faster downwind and upslope, a closed line holds, the same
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
- On the worst days a planless baseline (greedy line) holds the same area as our planner. Our
  advantage there is in work and time, not in hectares.
- A 2-billion-parameter model fine-tuned on 1,200 number-checked briefings (Adaption AutoScientist)
  was preferred by the platform's judge in only 20 % of 200 held-out comparisons against its untuned
  base. It is not used in the product.

## Limits

- Simulated fires. The spread rate is the right scale against satellite records and is not fitted to
  them. Ember rules and what a crew can do in ten minutes are assumptions.
- The baseline is a simple one. A stronger baseline would narrow the gap.
- The planner assumes the current wind persists. It re-plans after a change; it does not foresee one.
- The intervals treat fires as independent although they share four sites.
- Roads are drawn but not yet used: ground crews move at one speed everywhere.
- No Tamil text here, on the phone page or in the briefing, has been read by a Tamil speaker.
- The phone page has not been tried on a real phone or outdoors; its contrast was measured instead.
- The organisers' datasets were not released when this was written.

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
docker run --rm -p 8000:8000 -v fireline-record:/record fireline
```

To put each crew's order on its leader's phone, start with `.\run.bat --lan` (or `./run.sh --lan`) and
join the phones to the same Wi-Fi or hotspot. The incident screen then shows a code to scan for each
unit. Another device is shown its order page and nothing else; the desk and the record answer only on
this machine.

`requirements.txt` with `constraints.txt` is the larger environment the models were trained in and the
experiments below were run in; the desk does not need it.

To reproduce the results:

```
.venv\Scripts\python scripts\scorecard.py --seeds 20 --conditions steady windshift second_ignition severe
.venv\Scripts\python scripts\scorecard.py --sites masinagudi ooty coonoor mukurthi --seeds 20
.venv\Scripts\python scripts\scorecard.py --sites masinagudi mukurthi --seeds 20 --ignition risk --jobs 8
.venv\Scripts\python scripts\scorecard.py --sites masinagudi ooty coonoor mukurthi --seeds 20 --spread 2.0 --jobs 8 --out outputs\scorecard_real_spread2.csv
.venv\Scripts\python scripts\build_risk_model.py
.venv\Scripts\python scripts\risk_link_experiment.py --jobs 8
.venv\Scripts\python scripts\validate_growth.py
.venv\Scripts\python scripts\build_evidence.py
.venv\Scripts\python scripts\render_compare.py --seed 19 --condition severe
.venv\Scripts\python scripts\render_sites.py
```

Everything above runs offline. The interface fetches today's forecast when it can (one small request to
Open-Meteo) and works from the stored copy, or from a typed wind, when it cannot; set `FIRELINE_OFFLINE=1`
to stop it trying. `scripts\fetch_real_data.py`, `scripts\fetch_fire_records.py` and
`scripts\fetch_district_data.py` go online once and their output is already cached in `data/real/`. `scripts\copilot_eval.py`,
`scripts\adaption_tools.py`, `scripts\make_teacher_dataset.py`, `scripts\finetune_briefing_model.py`
and the two hosted-model buttons in the interface need a connection and an Adaption key; nothing
else does. The core needs only NumPy, SciPy, pandas and matplotlib.

## Data

All public, all cached in the repository, all disclosed in [DISCLOSURE.md](docs/DISCLOSURE.md).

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
            server (local API), copilot (optional hosted model)
web/        the interface (Next.js); web/out is the built site the Python server serves
scripts/    scorecard, render_compare, render_sites, build_risk_model, risk_link_experiment, fetch_real_data,
            fetch_fire_records, make_briefing_dataset, adaption_tools, build_evidence, copilot_eval,
            make_teacher_dataset, finetune_briefing_model, validate_growth, freeze_models,
            build_portable_risk_model, make_mock_organisers_data, evaluate_on_organisers,
            fetch_district_data
tests/      physics and simulator consistency, spotting and safety, planner, real data,
            data quality and risk features, risk link, growth check, briefing number check, the local API
docs/       FIRELINE_PLAN.md (research, design, results, audit), ROADMAP.md (plan to the deadline),
            TEST_PROTOCOL.md, ROUND1.md, DATA_QUALITY.md, RISK_MODEL.md, RISK_LINK.md, DISCLOSURE.md
            deck/: source of the 16-slide presentation (one HTML file per slide)
            img/: screenshots of the running interface
data/       briefings.csv: situation-to-briefing pairs generated by our own simulator
            briefings_teacher.csv: the same situations written up by a hosted model, number-checked
            real/: cached elevation, land cover, weather and fire records for the Nilgiris
            model/: the trained fire-risk model and its risk maps
            results/: evidence.json, the measured results the interface shows
```

## Read next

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
