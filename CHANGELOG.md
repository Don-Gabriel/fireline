# What was built, and when

Everything here was built during Ooty Hacks 2026 (19 to 22 December 2026) by team Volente Dynamics
(OTY167). Times are Indian Standard Time, taken from the commits. The reasoning behind each step is in
[docs/FIRELINE_PLAN.md](docs/FIRELINE_PLAN.md); what is still to come is in
[docs/ROADMAP.md](docs/ROADMAP.md).

## Evaluation update, Tuesday 22 December

- Restored withdrawn units’ effort and burnovers, repeated 10,800 benchmark runs and corrected the presentation. The [engineering log](docs/ENGINEERING_LOG.md) records the comparisons.
- Evaluated [11,700 complete transitions](docs/TRANSITIONS.md) without fitting and [four reference grid conventions](docs/ORGANISERS_TEST.md).
- Tested two dispatch changes on [1,440 new simulated cases](docs/DISPATCH_STUDY.md). Both were rejected. Added an [optional private deadline audit](docs/BLACKOUT_DISPATCH.md#optional-timing-review) without changing the submitted outputs.

## Live trial update, Monday 21 December

- Added the 30-minute fire-edge forecast, outage fallback and separate experimental terrain method.
- Published [1,800 matched wildfire simulations](docs/TRIALS.md), including wins, losses and complete outages. The [live comparison](docs/Live-Trial.pdf) shows forecast scores and crew outcomes side by side.
- Recorded separate [development and portal cutoffs](docs/SUBMISSION.md#final-schedule).

## 1.0.0-rc.1, Monday 21 December

- Implemented the Blackout bonus with four probability layers, timing checks and six-unit dispatch. Replayed the reference scenario under the frozen settings.
- Added a two-day risk bulletin with a dated historical fallback, plus optional NOAA-20 VIIRS reports from NASA FIRMS or a local CSV.
- Added late-arriving units, completed lines, an optional closing summary and a test of how the first order handles faster spread.
- Evaluated six strategies at 20 more locations. Published calibration, first-order sensitivity and weather-correction experiments. Preserved the frozen models and settings.
- Added isolated benchmark checks, a recoverable launcher, container support for cached packages and Windows packaging scripts.
- Updated the deck and added the captioned UHD demonstration, rehearsal questions, technical guide, model card, source inventory and sponsor record.

## 0.9.0

### Sunday 20 December

| Time | What |
|---|---|
| 11:05 | Coordination measured for every response: doubled orders, idle unit time, area saved per action. |
| 10:08 | How close to the best possible: a floor no plan can beat on the 400 real fires, and the best plan itself by search on 199 small cases. |
| 08:56 | Pull-back time: every order tells each ground crew how long the way back takes and, when the fire is expected to cut that way, the time to leave its line by. |
| 06:34 | Ground crews drive along mapped roads. Every published number run again, twice, by one command; the result tables in the documents are now written from the evidence file. |
| 05:22 | A user guide for the duty officer; a check that every link in the documents works. |
| 05:09 | One command to run it: `run.bat` / `run.sh`, a short requirements file, a container file, tests on every push. |
| 04:49 | Each crew's order on its leader's phone, in English or Tamil, opened by a QR code. |
| 04:34 | An incident on screen from the first report to the after-action report; the order as PDF and text; lines as GeoJSON and KML. |
| 04:13 | Incidents kept on a record that can only be added to; the plan re-made from every field report. |
| 03:58 | A fire can be planned on today's weather forecast; every screen says how old the weather is. |
| 03:44 | A fire can be marked anywhere in the region, by click or by latitude and longitude. |
| 03:32 | The whole region stored at 100 m: elevation, land cover, roads, water, 464 named places. |
| 02:28 | Three stronger baselines; the headline restated against the best of them. |
| 02:13 | The test on the organisers' data rehearsed on a stand-in dataset. |
| 02:04 | A risk model that works from seven plain inputs, frozen before the organisers' data. |
| 01:53 | Models and settings frozen and tagged before the organisers' data; the plan to the deadline. |
| 01:13 | Repository made ready for Round 1 judging. |
| 00:32 | The fire model checked against 393 real fires; the fine-tune result recorded (it did not help). |

### Saturday 19 December

| Time | What |
|---|---|
| 23:35 | Briefing-model fine-tune started; presentation deck. |
| 22:26 | The duty-desk interface; wind sheltering under canopy; new validation. |
| 21:05 | The fire-risk model linked to the simulator, with a test of whether that helps. |
| 20:49 | Data-quality pipeline; fire-risk model validated year by year. |
| 19:32 | Real Nilgiris terrain and weather; fixes from an audit of our own work. |
| 18:45 | Strong-wind fixes to the planner. |
| 18:23 | First version: fire simulator, units, baselines, minimum-cut containment planner. |
