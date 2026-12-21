# Test protocol for the organisers' dataset

Team Volente Dynamics (OTY167). Written Sunday 20 December 2026, 01:40 IST, **before the organisers'
dataset was released**. At the time of writing nobody on the team has seen any part of it.

## The rule

The organisers' dataset is for testing only. We use it to measure the system, never to build it.

**Nothing is fitted, tuned or selected using it.** That covers the fire-risk model, every parameter of
the fire simulator, every setting of the planner, the mapping from land cover to fuel, and the choice
between any two versions of any of them.

## What is frozen, and how you can check

| Frozen | Where |
|---|---|
| The trained fire-risk model and its risk maps | `data/model/risk_lgbm.txt`, `data/model/risk_map.npz` |
| The portable fire-risk models (seven plain inputs), for a dataset that lacks our own inputs | `data/model/risk_portable_*.txt`, `data/model/risk_portable.json`; see [RISK_PORTABLE.md](RISK_PORTABLE.md) |
| The simulator's values: base spread rate, wind and canopy factors, moisture of extinction, ember rules | `fireline/config.py` (`FuelBed`, `Spotting`) |
| The planner's settings | defaults of `MinCutContainment` in `fireline/mincut.py` |
| What a crew and a helicopter can do: speed, capacity, cooldown | `CREW`, `HELI` in `fireline/env.py` |
| Speed of a ground crew along a track, a minor road and a main road | `ROAD_KMH` in `fireline/env.py`. Used on our own map sheets. The loader for the organisers' data reads no road layer, so their test runs with crews on foot |
| Land cover to fuel density, moisture and value | `fireline/realdata.py` |
| The list of the risk model's 29 inputs | `fireline/risk.py` |

[data/model/FROZEN.json](../data/model/FROZEN.json) holds the SHA-256 of each model file and the value
of each setting, with the time it was written. Text files are hashed with Unix line endings, so the
values are the same on Windows and on a fresh clone. It also lists the hashes of the data the models were
trained on and of the code, for the record.

Three ways to check us:

1. **The tags.** The first freeze is committed and tagged `frozen-before-organisers-data` (pushed
   20 December, 01:55 IST). The portable models were added an hour later, still before the dataset was
   released, and that state is tagged `frozen-before-organisers-data-2`. On 20 December at 06:15 ground
   crews were put on the roads, which changes how units move. No model file changed. The freeze was
   written again, now also recording the unit settings and the road speeds, and that state is tagged
   `frozen-before-organisers-data-4`. It is the freeze in force. Tag `-3` exists and should be ignored:
   a failed commit left it on the commit before the road change, with the same freeze as `-2`, and we
   do not move a tag once it is pushed. GitHub shows when each tag was pushed. Compare with the time
   the dataset was released.
2. **The test.** `tests/test_frozen.py` fails if a model file or a frozen value differs from
   `FROZEN.json`. It runs with every other test, on every push.
3. **By hand.** `python scripts/freeze_models.py` prints every difference between the working tree and
   the freeze, or "matches the freeze".

## What we will measure

Decided now, so that we cannot pick the flattering numbers later. Everything in this table is reported,
whatever it shows. Where their data does not contain what a row needs, the report says "not available
in the dataset" and why.

| Evaluation parameter | Measure | How |
|---|---|---|
| Data quality and preprocessing | Count of every fault found, by kind and column; what was done to each; rows in and out | `fireline/dataquality.py`, rules as committed at the tag |
| Predictive model | ROC AUC, average precision, share of fires in the riskiest 1 %, 5 % and 10 %, against chance and against the simple rules already in `docs/RISK_MODEL.md` | frozen model, no refit. If their data lacks the main model's inputs, the portable model is used instead. Which portable model is fixed by which inputs their data has (`fireline.portable.choose`), and every one their data can feed is reported |
| Simulation | Where their data has observed fire progression: overlap of simulated and observed burned area at matching times, and error in arrival time. Otherwise: consistency checks only | frozen simulator |
| Allocation and coordination | Area saved per action; idle unit-minutes; units sent to the same cell | frozen planner against the baselines |
| Burned area and containment time | Hectares burned; minutes to containment; share contained | every scenario they give, paired |
| Resource consumption and travel | Actions; kilometres travelled | same runs |
| Adaptability | Every scenario they give is run four ways: as given; with the wind turned 90 degrees after two hours; with one ground unit withdrawn after two hours; and with the fire reported an hour late (units sent after 120 minutes instead of 60). These four were fixed in code before the data arrived. A second fire is used where their data contains one | same runs |
| Function | Time from raw files to finished report; time per plan | timed on this laptop |

Every comparison between strategies is paired: same fire, same weather, same units, same random
numbers. Differences are reported with 95 % intervals from resampling the scenarios.

The planner is compared with four baselines, all defined in `fireline/policies.py` and all in the code
before the data arrived: every unit to the nearest flame; every unit to the head of the fire; ring the
most valuable place with control line; build line ahead of the fire one cell at a time with no joint
plan. The report shows all four in every table and names the one that burned least. We do not pick
which baseline to show after seeing the numbers.

## What we expect, written before seeing it

- The risk model was trained on the Nilgiris, 2017 to 2024. If their data is from another place or
  season, we expect it to do worse than the 0.869 ROC AUC it has on held-out Nilgiris years, and we do
  not know by how much. If their data lacks inputs the main model needs, we run the portable model,
  which is weaker on our own data (its scores are in [RISK_PORTABLE.md](RISK_PORTABLE.md)), and we expect
  it to be weaker still on theirs. Its probabilities are for our setting; on their data we report the
  ranking measures and do not claim the level.
- The simulator's spread rate is not fitted to real fires. Against satellite records it was between
  0.4 and 1.8 times the real distance, depending on the year. We expect an error of that size on
  their data too.
- The planner is an algorithm with no trained parts. We expect it to burn less than the nearest-flame
  response when fires are large enough to matter and no more when they are small, as on our own data.

## Procedure when the data arrives

1. Copy the files into `data/organisers/` unchanged. Record the SHA-256 of each.
2. Confirm `python scripts/freeze_models.py` prints "matches the freeze". Record the commit.
3. Run `python scripts/evaluate_on_organisers.py --propose`. It lists every file and writes a first
   `data/organisers/mapping.yaml` guessed from file and column names.
4. Read that mapping line by line against the dataset's own description and correct it: which of
   their fields is which of ours, units, and which way up a grid is. Names and units only. A layer
   whose values land mostly outside the possible range is refused, so a wrong unit stops the run
   instead of producing numbers.
5. Run `python scripts/evaluate_on_organisers.py`. It checks the freeze, cleans the data and lists
   every fault it found, runs the scenarios, and writes `docs/ORGANISERS_TEST.md` and the raw results.
6. Run it a second time. The two reports must be identical.
7. Commit the report as it came out.

This path was rehearsed before the data arrived, on a stand-in dataset we made ourselves with faults
planted in it (five file formats, two wind units in one column, two date formats, gaps, repeats,
impossible values). The result is in [REHEARSAL.md](REHEARSAL.md). The stand-in is made by
`scripts/make_mock_organisers_data.py`; it is not the organisers' data and no number from it is a
result.

What a dataset may not say, and what we then assume, was also fixed beforehand: units are sent 60
minutes after a fire starts; a cell with vegetation density above 0.05 can burn; a unit's actions per
step and the fire intensity it can attack are those of our own crew and helicopter; embers are on.

## What is allowed after the data is opened, and what is not

| Allowed | Not allowed |
|---|---|
| Writing the field mapping and unit conversions | Changing any frozen value |
| Cleaning by the rules committed at the tag. Where a repair needs a value from the file itself, such as a column median, the report says so | Training or retraining any model on their data, in whole or in part |
| Fixing a bug that stops the code running on their format. Each fix is listed in the report with its commit | Choosing between two versions of a model, a parameter or a strategy by how they score on their data |
| Building new features that do not depend on their data: the interface, the incident log, packaging | Reporting only some scenarios or only some measures |

## If their data shows we are wrong

Then that is the result, and it goes in the report. If we then correct something, the report keeps
both columns side by side, "as frozen" and "after the change", with the change described and the
reason. The first column is never removed.

## Work that continues after the freeze

We keep building until the deadline: more baselines, planning for a faster fire than expected, a daily
forecast from the risk model. These are developed and judged on our own data only. If any of them
changes a frozen value or a model file, `FROZEN.json` is rewritten with a new time and the old one
stays in the git history. The report on the organisers' data then gives the result for the version at
the first tag and for the final version, and lists what changed between them.

## Questions for the organisers (not yet answered when this was written)

- Does "not for training" also forbid calibrating simulator parameters on it? We assume yes.
- Is the test score computed by us or by them?
- Are the "core simulation datasets" the inputs the simulation must run on? We assume yes: running the
  simulator on their terrain and weather is use, not training.

## Participant release update, 21 December

The synthetic bonus mission has a separate [development and evaluation procedure](BLACKOUT.md). Its brief permits development on CAL01. Only this new estimator learns from CAL01. It uses neither blind scenario for fitting. The original Fireline models remain frozen. The [reference experiment](ORGANISERS_TEST.md) uses the supplied static grid, weather and fleet with that freeze. Main challenge labels and blind outcomes are unavailable.
