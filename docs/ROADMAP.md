# FIRELINE — plan to the deadline

> **Historical record.** The [22 December engineering log](ENGINEERING_LOG.md) supersedes earlier resource totals. The [submission checklist](SUBMISSION.md) gives the revised deadlines. Preserve the original figures below for provenance.


Team **Volente Dynamics**, team ID **OTY167**. Ooty Hacks 2026, Mission 01: The Fireline.

Originally written Sunday 20 December 2026, 01:40 IST. Updated on 21 December to reflect the organisers’ final announcement.

**Development ends Tuesday 22 December 2026 at 23:59 IST. The portal closes Thursday 24 December at 23:59 IST.** The intervening window is for uploading completed work only. See the [final schedule and checklist](SUBMISSION.md#final-schedule) and the [research record](FIRELINE_PLAN.md).

Words used below: **FACT** = read from the problem statement, your notes or a measurement.
**INFERENCE** = my reading of what follows. **TO FIND OUT** = nobody on the team knows yet.

---

## Release candidate update, 21 December

The [submission checklist](SUBMISSION.md) and section 9 track the current build. Earlier sections include the original work estimates and dated observations. The final schedule takes precedence.

| Work | Result |
|---|---|
| A | [Freeze and test protocol](TEST_PROTOCOL.md) and a [rehearsal](REHEARSAL.md) are in place. The [frozen reference run](ORGANISERS_TEST.md) and [bonus mission](BLACKOUT.md) are complete. Separate main test labels remain unavailable. |
| B–E | District planning, weather and satellite status, incident updates, exports and bilingual orders are available. The satellite source is optional. [Guide](USER_GUIDE.md) |
| F–H | [Risk and calibration](RISK_MODEL.md), [faster spread](ROBUST.md), [bounds, comparison and coordination](TECHNICAL.md) are measured. The original frozen settings remain in use. |
| I | [Reproduction](REPRODUCE.md) covers the four reference sites and 20 more points. [Timing and district tables](../README.md) come from the records. |
| J | [Sponsor record](ADAPTION.md) and [local model check](STUDENT_EVAL.md). A second training order needs a confirmed zero checkout. |
| K–L | Native launchers, container build and source documentation are included. The [project notice](../LICENSE) records the current rights position. |
| Bonus exercise | [Live trial](TRIALS.md) compares forecasts on 1,800 paired scenarios. The [brief](Live-Trial.pdf) separates area reduction from full containment. |
| M–N | [Deck](deck/Fireline.pdf), [demo](demo/Fireline-4K.mp4) and [practice script](QUESTIONS.md) are ready for review. Team rehearsal, portal receipt and a USB copy remain open. |

## 0. Original plan from 20 December

**Where we are.** A working prototype: fire simulator, risk model, containment planner, an offline
interface, a check against 393 real fires, 67 tests, a 16-slide deck. It answers the problem statement.
It is not yet something a forest officer could use on a real fire, for five reasons:

1. It only knows four 6.4 km map sheets. A real fire can start anywhere in the district.
2. It only knows recorded weather. A real user needs today's and tomorrow's.
3. A plan is made once and forgotten. A real incident runs for hours, the situation changes, and
   somebody has to be able to say afterwards what was ordered and when.
4. The crew in the field cannot see the order. It lives on one laptop screen.
5. Nobody but us can start it. It needs a Python environment and a command line.

**Where we will be on Tuesday night.** A system a duty officer can install with one command, open in a
browser, and run through a whole fire: morning risk bulletin, fire reported, plan issued, order on the
crew leader's phone in English or Tamil, situation updated from the field, plan revised, incident
closed with a report. Tested on the organisers' data without ever having been trained on it, with a
written record that proves it.

**How it ends.** Section 9 tracks the remaining work. Tuesday’s 12:00 feature freeze, 16:00 code freeze and 20:00 package target are internal milestones. Complete all work by the development cutoff. Submit the finished version as soon as the portal is available.

**Your part** is in section 10: seven things only you can do, and six decisions I need from you.

---

## 1. The facts we are planning around

| Fact | Source |
|---|---|
| Development closes 22 Dec at 23:59 IST. Submission closes 24 Dec at 23:59 IST. | Organisers’ final announcement |
| The Blackout release arrived on 21 December. Its separate bonus estimator uses CAL01 for development. | [Participant release notes](BLACKOUT.md) |
| The original frozen Fireline evaluation uses the organisers’ data for testing only. | [Freeze protocol](TEST_PROTOCOL.md) |
| Grid 64 × 64, 100 m cells, 10-minute step; limited units with movement, capacity, cooldown | problem statement |
| "Mandatory utilisation of core simulation datasets" | problem statement |
| "Core simulation must function without continuous internet connectivity" | problem statement |
| Software only | problem statement |
| AI-based evaluation and panel review start 25 December. The top 60 teams advance to re-evaluation. Results follow on 26 December. | Organisers’ final announcement |
| Round 1 looks at: the AI/ML model, innovation, technical complexity, research, relevance to the problem, dataset collected, impact | your kickoff notes |
| The 12th-hour task is a side quest "our ideation should be able to solve" | your kickoff notes |
| Adaption credits must be used, and there is a prize for the best use | your kickoff notes |
| Built during the event; public data, pretrained models and AI tools allowed if disclosed | event rules |

**TO FIND OUT** (section 10 asks you to ask the organisers):

- Which fields, file formats and upload limits apply once the organisers share portal access and the walkthrough.
- Whether the evaluation needs any main dataset in addition to the bonus release.
- How the final is judged: live demo, slides, video, questions? In person or online? How long?
- Whether a hosted link or a video may be submitted with the repository.

---

## 2. What the judges will expect

### 2.1 Written down: the problem statement

Seven technical requirements, eight evaluation parameters, five deliverables. Where each stands today,
what is missing, and which work package (section 4) closes it.

| What the statement asks | Today | Gap | Package |
|---|---|---|---|
| **Data preprocessing**: missing values, duplicates, inconsistent measurements, mixed formats, feature engineering, joining in space and time | Pipeline with a report and a fault-injection test, on our own sources | Never run on *their* files. Unknown formats. No rehearsal | A |
| **Predictive intelligence**: ignition probability, propagation patterns, vulnerable regions, under changing conditions | Risk model, AUC 0.869 on held-out years | Works on past days only; probabilities not checked for calibration; "propagation patterns" is answered by the simulator, not by a model | F, G |
| **Physics-based simulation**: elevation, slope, vegetation density, moisture, wind, weather | All six in the model. Checked against 393 real fires: right scale, year-to-year differences unexplained | Spread rate not fitted; planner ignores that uncertainty | G |
| **Multi-agent coordination**: several units, movement limits, capacity, cooldown | Crews and a helicopter with all three; each unit gets its own job | One speed everywhere (no roads); no unit safety margin shown; coordination not measured on its own | H |
| **Resource optimisation**: prioritise high-risk regions, allocate limited resources | Exact minimum cut under a race condition | Compared with one simple baseline only. "High-risk regions" enters only through values at risk | H |
| **Interactive visualisation**: fire progression, risk zones, unit movements, containment operations | Four views, all interactive | Unit movement is shown in the comparison view, not in the duty-desk view; no live incident | D, E |
| **Performance evaluation**: baseline against optimised under identical starting conditions | Paired runs with intervals on four measures | Must be re-run on their data, and against stronger baselines | A, H, I |

| Evaluation parameter | What I expect a judge to check (INFERENCE) | Package |
|---|---|---|
| Data quality and preprocessing effectiveness | A report of what was wrong in *their* data and what we did, with counts | A |
| Predictive model performance and validation | Honest held-out numbers, a comparison with simple rules, calibration, a test on their data | A, F |
| Accuracy and consistency of simulation logic | Tests that prove direction and conservation; a comparison with something real; the same input giving the same output | G, I |
| Resource allocation and coordination efficiency | Area saved per action, idle time, units not sent to the same place | H, I |
| Total burned area and containment time | The headline table, on their scenarios | A, I |
| Resource consumption and unit travel distance | Actions and kilometres, on their scenarios | A, I |
| Adaptability to changing environmental conditions | Wind change, lost crew, second fire, and a spread rate that is wrong | G, I |
| Functional implementation and technical understanding | It runs in front of them, and whoever presents can explain any line | K, M |

| Deliverable | Today | Package |
|---|---|---|
| Functional simulation and decision-support platform | Yes, as a prototype | B, C, D, E |
| Reproducible preprocessing and modelling pipeline | Scripts exist; no single command; no clean-machine test | K |
| Interactive simulation and resource-management interface | Simulation yes; resource *management* (who is where, what is free) no | D |
| Quantitative comparison of baseline and optimised | Yes | I |
| Source code and documentation of methods, assumptions, limitations | Research log yes; no user manual, no model cards | L |

### 2.2 Not written down (INFERENCE, from how such events are judged)

| Expectation | Why it matters | Package |
|---|---|---|
| It works the first time a judge touches it | One crash loses more than any feature gains | K, N |
| A judge can try it without installing anything | Round 1 is judged remotely, one repository after another | K (hosted link), M (video) |
| The test on the organisers' data is believable | Everyone will claim a good score. Few can prove they did not tune on it | A |
| The team understands its own system | "Technical understanding" is a scored parameter | M (question bank), L |
| The numbers are honest | A result with its interval and its limits beats a bigger number without them | all |
| It could really be used | "Impact" is scored in Round 1 | B, C, D, E |
| The sponsor's product is used for something that matters | There is a separate prize | J |
| The AI tools used are disclosed | It is a rule | L |

---

## 3. The system we are building

### 3.1 Who uses it

| Person | Where | What they need | What they have |
|---|---|---|---|
| **Duty officer** in a range or division control room | Desk, laptop, patchy internet | Know where fire is likely today. When one is reported: where will it go, what do I send, what do I tell them | A laptop. No Python |
| **Crew leader** in the field | Forest road, phone, often no signal | My task: where, which direction, how far, when, and when to pull back. In Tamil | A phone |
| **Fire planner** before the season | Office | Which blocks burn, where to keep units, which lines to clear in advance | Time |
| **Judge** | Portal, two minutes | See it work. See that the numbers are real | A browser |

### 3.2 A fire, start to finish (this is the demo, and the acceptance test)

1. **06:00, bulletin.** The officer opens Fireline. Today's and tomorrow's risk map is drawn from the
   weather forecast, with the ten riskiest blocks listed. If there is no internet it says so and uses
   the last forecast it fetched, with its age shown.
2. **13:10, fire reported.** A satellite detection appears on the map (or the officer clicks where a
   caller says the smoke is, or types coordinates). They press "Open incident".
3. **13:11, forecast.** The map shows where the fire will be in 1, 2, 4 and 8 hours if nobody acts,
   and what it reaches: villages, roads, plantations.
4. **13:12, plan.** The officer confirms which units are free and where they are. Fireline returns the
   order: which unit builds which stretch of line, from where, starting when, and how long the line
   holds if the fire moves twice as fast as expected.
5. **13:13, order sent.** The officer prints the order, or shows a QR code. The crew leader's phone
   opens their own task in Tamil, with a map, and keeps it when the signal drops.
6. **14:30, update.** The crew radios that the wind has turned and one crew is delayed. The officer
   enters it. Fireline re-plans from the situation as it now is and shows what changed.
7. **17:00, contained.** The officer closes the incident. Fireline writes the report: timeline, orders
   issued, area burned against what was forecast, what the units did.
8. **Next season.** The planner reviews last year's incidents and the risk map to place units.

### 3.3 How it is put together

```
                         ┌──────────────── works with no internet ────────────────┐
 internet, when there    │                                                        │
 ┌──────────────────┐    │  ┌───────────┐   ┌────────────┐   ┌─────────────────┐  │
 │ weather forecast │───▶│  │  inputs   │──▶│ data-quality│──▶│  district store │  │
 │ satellite fires  │    │  │  cache    │   │  checks     │   │ terrain, fuel,  │  │
 └──────────────────┘    │  └───────────┘   └────────────┘   │ roads, villages │  │
                         │        ▲ manual entry always works └────────┬────────┘  │
                         │        │                                    │           │
                         │  ┌─────┴──────┐  ┌──────────┐  ┌────────────▼────────┐  │
                         │  │ risk model │  │ forecast │  │   fire simulator    │  │
                         │  │ (bulletin) │  │ of spread│◀─│ 64 × 64, 100 m, 10' │  │
                         │  └─────┬──────┘  └────┬─────┘  └────────────┬────────┘  │
                         │        │              │                     │           │
                         │        ▼              ▼                     ▼           │
                         │  ┌──────────────────────────────────────────────────┐   │
                         │  │ containment planner: minimum cut, re-solved on   │   │
                         │  │ every update; unit assignment; safety margin     │   │
                         │  └───────────────────────┬──────────────────────────┘   │
                         │                          ▼                              │
                         │  ┌──────────────────────────────────────────────────┐   │
                         │  │ incident store (SQLite): incidents, updates,     │   │
                         │  │ orders, unit status, log. Nothing is overwritten │   │
                         │  └───────────────────────┬──────────────────────────┘   │
                         │                          ▼                              │
                         │   local API (FastAPI) ──▶ web interface                 │
                         │      │                    ├ duty desk (laptop)          │
                         │      │                    ├ field order (phone, Tamil)  │
                         │      │                    └ reports, risk, evidence     │
                         └──────┼──────────────────────────────────────────────────┘
                                ▼ optional, online
                         hosted language model: rewrites the briefing, number-checked
```

Design rules, with the trade-off each one accepts:

| Rule | Why | What we give up |
|---|---|---|
| **Offline first.** Every screen works with no connection; online sources only refresh a cache | The problem statement requires it, and so does a forest road | Map background is our own terrain drawing, not a web map |
| **One process, one file database.** FastAPI and SQLite on the officer's laptop | One command to install; nothing to administer | One control room at a time. No multi-site synchronisation |
| **Nothing is overwritten.** Every update and every order is a new row with a time | A fire order may have to be justified afterwards | The database grows; fine at this scale |
| **The planner never trusts one number.** It plans at the expected spread rate and reports whether the line holds at double | Our own check showed the rate is uncertain by about a factor of two | Sometimes a longer line than the cheapest one |
| **The language model decides nothing.** It rewrites text; a check drops any answer with a number that is not in the state | It must still work with no connection, and it must not invent | The briefing falls back to a plain template |
| **The 64 × 64 grid stays.** A fire anywhere is handled by cutting a 6.4 km sheet around it | The problem statement fixes the grid | A fire that outgrows the sheet needs a second sheet; we flag it instead of handling it |

What I would revisit if this went past a hackathon: several control rooms sharing one incident (needs
a server and accounts), real unit tracking by GPS, a calibrated fuel map from field surveys, and
official alert feeds wired in directly.

---

## 4. Work packages

Each package says what is built, how we will know it works, and how big it is. Size is in **sessions**:
one session is one go-ahead from you and about an hour of my work. Sizes are estimates.

Priority: **Must** = without it the system is not real or the entry is not safe.
**Should** = raises the score; first to be cut if time runs short. **Stretch** = only if everything
else is done.

### A. The organisers' data: test only, and provably so — Must, 3 sessions

This is the single most valuable package. Everyone will report a score on that data. We will be able to
prove ours was not tuned on it.

- **A1. Freeze before it arrives (now).** Write `docs/TEST_PROTOCOL.md`: what will be measured, with
  which fixed models and parameters, and what counts as a pass. Record the SHA-256 of every model file
  and every tuned parameter in `data/model/FROZEN.json`. Commit and tag `frozen-before-organisers-data`
  and push. The tag's time on GitHub is the proof.
- **A1b. A risk model that can run on their data (done 20 Dec, before the data).** Our main model
  needs 29 inputs, several of which exist only in our own data. If their dataset has only plain fields
  (temperature, humidity, wind, rain, fuel moisture, slope, vegetation), the main model could not be
  run on it, and we may not train on theirs. So `fireline/portable.py` holds six small models trained
  on our data from those seven inputs, chosen by which inputs a dataset has. Frozen and tagged
  `frozen-before-organisers-data-2`. Scores in [RISK_PORTABLE.md](RISK_PORTABLE.md).
- **A2. Rehearse on a fake (done 20 Dec, 02:30).** `scripts/make_mock_organisers_data.py` builds a
  stand-in dataset in five formats (GeoTIFF, CSV, JSON, NumPy, Excel) with planted faults: missing and
  impossible values, repeats, two wind units in one column, two date formats, a missing hour, a unit
  and an ignition off the map. `fireline/ingest.py` reads it; `scripts/evaluate_on_organisers.py`
  takes it from raw files to a finished report with one command, in under a minute, and writes the
  same report when run twice. Result: [REHEARSAL.md](REHEARSAL.md). Not rehearsed: a grid stored the
  wrong way up. The loader can flip one, but only the dataset's description can say that it must.
- **A3. The real run (when it arrives; this interrupts whatever else is going on).**
  1. Copy the files to `data/organisers/` unchanged and record their hashes.
  2. Run the data-quality pipeline. The report lists every fault found and every repair, with counts.
  3. Map their fields to ours in one small file, `data/organisers/mapping.yaml`. This is the only thing
     written after seeing the data, and it holds names and units, never model values.
  4. Run the frozen risk model, the frozen simulator and the frozen planner. Report every measure.
  5. Write `docs/ORGANISERS_TEST.md` with the numbers as they come out, good or bad.
- **A4. The rule for afterwards.** If their data shows something is wrong and we fix it, the report
  keeps both numbers: "as frozen" and "after the fix", with the fix described. We never show only the
  second.
- **Why cleaning is not training:** repairs follow rules written before the data arrived. Where a
  repair needs a value from the file itself (a column median, say), the report says so.
- **Done when:** the tag is on GitHub; the mock run finishes in one command; after the real data, the
  report exists and matches a second run exactly.

### B. The whole district, not four sheets — Must, 2 sessions

- **B1, B2 and B3 are done (20 Dec, 03:30; decision D1 answered yes).** The store is 2.8 MB, 790 × 720
  cells, with road class, water, streams and 464 named places from OpenStreetMap. The fetch received
  about 54 MB. `fireline/district.py` cuts a sheet around any point and builds a fire there; 20 random
  points ran without error. Two things differ from what is written below. The four original sheets are
  not reproduced exactly: they differ by 0.02 to 0.31 m in mean elevation, because the re-projection
  rounds differently in one piece than in four, so they keep their own files and no earlier number
  moves. And weather is still held for four places only; a fire elsewhere uses the nearest. Report:
  [DISTRICT_DATA.md](DISTRICT_DATA.md). Roads are stored but units do not yet move faster on them (H4).
- **B4 is done (20 Dec, 03:45).** The duty desk has a map of the whole region. Click it, or type a
  latitude and longitude, and the sheet is cut around that point, the fire is placed there and the
  order comes back naming the place ("3.0 km south-east of Gudalur"). The sheet now shows roads and
  place names. Checked in a browser at 1440, 768 and 390 px with no console errors; 4 new API tests.
  Package B is complete.
- **B1.** Fetch elevation and land cover at 100 m for the whole 79 × 72 km region once and store them
  in `data/real/district_100m.npz`. (A download: decision D1.)
- **B2.** `fireline/district.py`: given any point, cut the 64 × 64 sheet around it, with weather from
  the nearest grid point.
- **B3.** Roads, villages and water from OpenStreetMap, rasterised onto the same grid: roads for crew
  speed, villages for what is at risk, water for where a helicopter refills. (Part of D1.)
- **B4.** The interface gets a district map: click anywhere, or type latitude and longitude.
- **Done when:** a fire can be planned at 20 random points in the district with no error; the four
  original sheets give the same answers as before (a test compares them); terrain where we already had
  it matches the new store exactly.

### C. Today's weather and today's fires — Must, 2 sessions

- **C1 and C3 are done (20 Dec, 04:00). C2 waits for decision D2.** The desk has a third weather
  choice, "Today's forecast": wind and fuel moisture follow the hourly forecast through the run, from
  now or from a later hour today. One line on every screen says when the forecast was fetched, how
  old it is, and whether detections are connected. With no connection the stored copy is used and
  the line says so; with no copy the wind and dryness are typed, as before. 29 tests: a saved answer
  from the service is replayed, 16 kinds of bad answer are refused, a damaged copy counts as none.
  Checked in a browser at three widths in three states (fresh, nine hours old with no connection,
  nothing stored). The cable was not pulled: "no connection" was produced with the offline switch
  `FIRELINE_OFFLINE=1`. Details and limits: plan section 15p.

- **C1. Forecast.** `fireline/live.py` fetches the hourly forecast for the district (Open-Meteo, no
  key) for the next three days, checks it, and caches it. With no connection it uses the last cache
  and shows its age. Manual entry of wind and dryness always works.
- **C2. Detections.** Fetch recent satellite fire detections for the district, check them and cache
  them. (Needs a free key or a public file: decision D2. Until then, the officer clicks or types.)
- **C3.** A status line on every screen: weather as of when, detections as of when, online or not.
- **Done when:** with the network cable pulled every screen still works and says what is stale; a
  test replays a saved response; a bad or empty response never crashes the app.

### D. The incident from start to finish — Must, 3 sessions

- **Package D is done (20 Dec, 04:35), except what it borrows from other packages.** The screen (D4):
  units are ticked from the roster on the desk and the incident opened; the Incidents view shows the
  list, the roster, the map and timeline, the order in force with what changed, the report form and
  the whole record. The report (D5) is one page to print. The exports (D6) are the order as text and
  as a one-page PDF with its map, and the fire edge and planned line as GeoJSON and KML. Checked in a
  browser from the first report to the after-action report, with two incidents open at once and a
  reload in between; details in plan section 15q. Of the eight steps in 3.2 this covers 2 (click or
  typed position), 3, 4, 6, 7, 8 and the printing half of 5. Still open and belonging elsewhere: step 1
  (package F), the satellite detection in step 2 (C2, decision D2), the phone page in step 5 (package
  E). Not built: a report kind for "a unit has joined" or "this stretch of line is finished"; unit
  marks moving along roads (H4).
- **D1, D2 and D3 on the server (20 Dec, 04:15).** `fireline/incidents.py` keeps the roster, incidents, field reports and orders in one
  SQLite file; the database itself refuses to change or remove a row. Opening an incident fixes where
  the fire is and the weather as then known, commits units from the roster and issues the first
  order by unit name. A report (wind changed, unit delayed, unit withdrawn, fire seen somewhere new)
  re-makes the plan from the whole record and stores the new order with what changed, in words. A
  unit whose home is off the map sheet arrives late: 30 km/h on 1.4 times the straight distance for
  a crew, 150 km/h for a helicopter (ASSUMPTIONS). The roster shipped is an example, marked as one.
  26 tests, among them: a restart gives the same plan from the file alone; two open incidents do not
  share units or reports; an incident opened on a forecast keeps that weather when the forecast is
  gone. 120 earlier scorecard runs were repeated after the engine change and none moved.

- **D1 (build).** `fireline/incidents.py` with a SQLite file: incidents, situation updates, orders,
  unit roster and status, and a log. Rows are added, never changed.
- **D2.** API: open an incident, add an update (fire edge moved, wind changed, unit delayed, unit
  lost, line finished), re-plan, close. Every re-plan stores what changed against the last order.
- **D3.** Unit roster: name, type, where it is, free or busy, how long until free. This is the
  "resource management" the statement asks for.
- **D4.** Duty-desk screen: list of open incidents; one incident with its map, timeline, current
  order, unit positions moving along their routes, and an "update" form.
- **D5.** After-action report: one page with the timeline, orders, forecast against outcome.
- **D6.** Exports: order as PDF and plain text; fire edge and planned line as GeoJSON and KML, so they
  open in any map tool.
- **Done when:** the eight steps of section 3.2 run end to end in a browser test; closing and
  reopening the app loses nothing; two incidents open at once do not mix.

### E. The order in the crew leader's hand — Must, 1 session; Should, 1 more

- **E1 and E2 are done (20 Dec, 04:48), as far as they can be without a phone in hand.** `/order/<incident>/<unit>`
  is one self-contained page per unit: task, distance and direction, coordinates of the start of the
  line with a map-app link, when to be on task, when the fire is expected at its line, a map cut to
  its stretch, wind, the other units. English or Tamil (`?lang=ta`); Tamil is sent only if its numbers
  equal the English ones. It asks the desk once a minute whether a newer order exists and says so, or
  says since when there has been no signal. The incident screen shows a QR code per unit when the desk
  is reachable on the local network (`--host 0.0.0.0`); another device gets its order page and nothing
  else. Checked at 390 px in both languages; contrast 17.3 and 10.4 to 1; buttons 48 px. NOT DONE: no
  real phone has scanned a code; the Tamil has not been read by a speaker; not tried outdoors; the
  page is not installed on the phone (that needs HTTPS). Details in plan section 15r.
- **E1 (Must).** A page per unit, `/order/<incident>/<unit>`, built for a phone: task, map, direction
  and distance, start time, the time by which to pull back, in English or Tamil. A QR code on the desk
  screen opens it. A print layout for paper.
- **E2 (Should).** The page keeps working after the signal drops (it stores itself on the phone), and
  the laptop can serve phones on the same Wi-Fi or hotspot.
- **Done when:** checked at 390 px wide; readable in sunlight (contrast measured); usable with one
  thumb; the Tamil has the same numbers as the English (number check).

### F. The risk model as a daily forecast — Should, 2 sessions

- **F1.** Run the trained model on the weather forecast to draw today's and tomorrow's map, and list
  the riskiest blocks with the reason for each in plain words (dry for 9 days, burned twice before).
- **F2.** Calibration: when the model says 1 in 100, is it 1 in 100? Reliability table on held-out
  years; recalibrate on training years only if it is off.
- **F3.** One honest attempt to beat the "fire stays where it was" rule on average precision, where
  we lose today, by combining the two. Kept only if it wins on held-out years.
- **Done when:** the bulletin page loads offline from cache; calibration table is in
  `docs/RISK_MODEL.md`; whatever F3 finds is written down, either way.

### G. Planning for a fire that moves faster than we think — Should, 2 sessions; Stretch, 1 more

- **G1 (Should). Robust plan.** The planner solves at the expected rate, then tests the line at double
  the rate. If it fails, it lengthens the line until it holds or says plainly that it cannot. The
  order shows "holds at up to 1.6 times the expected rate".
- **G2 (Should).** Re-run the double-rate scorecard with the robust planner. This is the result we
  lacked: at double rate today, one condition shows no advantage and not every fire is contained.
- **G3 (Stretch). Why some years burn faster.** Try to predict a fire's real spread from what came
  before it: days since rain, rain in the last month, the month. Trained on 2017–2021 fires, tested
  on 2022–2024. Kept only if it beats "no correction" on the test years. Never touches the organisers'
  data.
- **Done when:** a test shows the robust line holds where the plain one fails; the scorecard table is
  rebuilt; G3 ends with a written result, kept or not.

### H. A planner we can defend — Must, 2 sessions

- **H1 is done (20 Dec, 02:40).** Head attack, protect values and greedy line are in
  `fireline/policies.py`, in the scorecard and in the organisers' test run. Greedy line is the strongest:
  on the worst days it holds the same area as our planner (11.2 against 10.7 ha) with 25.4 actions
  against 11.3. The README and the Round 1 brief now say so. The evidence page shows all six responses
  since 20 Dec, 06:42 (figures with roads: see the note on H4 below). Still to do under H1: the deck.
- **The road half of H4 is done (20 Dec, 06:34).** Ground crews drive along mapped roads (10, 20, 30 km/h by
  class; assumptions) and walk elsewhere; every response gets the same roads. Every published number
  was run again. With roads greedy line burns the same area as our planner on every kind of day (5.1 ha
  each over 400 fires), so the claim against the strongest baseline is now work and time only: 6.2
  against 21.3 actions, 24 minutes sooner. Plan section 15t.
- **The pull-back half of H4 is done (20 Dec, 08:56).** Every order gives each ground crew the time to
  get back, and says one of three things about the way it came in: leave the line by a stated time
  (the fire is expected to cut the way behind it), the fire is across the way in before the crew gets
  there, or the way stays open. On the desk, the phone page in both languages, the text order, the
  PDF, the map file and the report. Plan section 15u. H4 is complete.
- **H1. Stronger baselines.** Today we beat one simple response. Add two that a firefighter would
  recognise: *head attack* (all units to the fastest-moving front) and *protect values* (build the
  line between the fire and the nearest village). Plus *greedy line* (add the best cell one at a
  time), which is the obvious cheaper version of our own idea.
- **H3 is done (20 Dec, 11:05).** Every response watched step by step on the 400 fires: doubled orders a fire
  (nearest flame 13.4, greedy line 0, ours 0), idle unit-minutes (372, 117, 302), hectares saved per action
  (14.0, 6.2, 21.2). Ours idles more than greedy line; the README says so. `scripts/coordination.py`,
  `data/results/coordination.json`, plan section 15w. Package H is complete except for the deck and the
  evidence page.
- **H2 is done (20 Dec, 10:08).** A floor under every plan on the 400 real fires (2.9 ha; ours is 2.2 ha
  above it and exactly on it for 162 fires), and the best plan found by search on 199 small cases (ours as
  shipped 0.66 of a cell above it, greedy line 0.07, ours with work free 0.10). The price the planner puts
  on an action explains the small cases and makes no difference on the real fires. `scripts/gap.py`,
  `data/results/gap.json`, plan section 15v. Not on the evidence page yet.
- **H2. How close to the best possible.** On small cases where every plan can be tried, compare ours
  with the best one. Report the gap.
- **H3. Coordination measured.** Idle unit-minutes, units sent to the same cell, area saved per
  action, for every strategy.
- **H4. Roads and safety.** Crews move faster on roads (from B3). Every order carries a pull-back
  time: the last moment the unit can leave before the fire reaches its way out.
- **Done when:** the scorecard has six strategies; the README's headline is restated against the
  *strongest* baseline, whatever that does to the number; the gap table exists.

### I. The whole evaluation, run again — Must, 1 session

- **The command exists and has been run twice (20 Dec, 06:34).** `python scripts/reproduce.py` runs twelve
  steps, 16,620 fire runs, in 1,013 s on 12 processes, and writes `data/results/reproduce.json`. Two full
  runs gave identical tables. It does not re-train the models (they are frozen) and leaves out the
  growth check by default (12 minutes, no units in it). `scripts/doc_tables.py` writes the result
  tables in the README and the Round 1 brief from the evidence file, and a test fails if they differ.
  Still to do under I: 20 new district points; the speed table; a run on a clean copy.
- One command, `python scripts/reproduce.py`, runs every scorecard, the risk model, the growth check
  and the evidence file from nothing, and says how long it took.
- Run with all six strategies, on the old four sheets and on 20 new district points, at three spread
  rates, with the three surprises.
- Speed table: time per re-plan, per fire, per bulletin, on this laptop.
- **Done when:** the command finishes on a clean copy of the repository and `evidence.json` matches.

### J. Adaption — Should, 2 sessions

- **J1. Our own verdict on the small model.** Download the base model and the adapter (decision D4),
  run both on the 40 held-out incident states, and count how many pass the number check. That is the
  measure that matters for us, and neither model has been through it.
- **J2. One more fine-tune, changed for a reason.** Only if the order total reads 0 credits (decision
  D5). What changes depends on J1: if the tuned model invents fewer numbers than its base, the
  platform's judge is simply measuring something else, and we say so. If not, train longer on more
  rows.
- **J3. Inside the product.** The hosted model writes the incident report (D5 of package D) and the
  crew order in Tamil, both behind the number check.
- **J4.** `docs/ADAPTION.md`: every use, what it cost, what it returned, including what failed.
- **Done when:** J1 has two numbers; the document exists; credits spent are stated.

### K. Anybody can run it — Must, 2 sessions; Should, 1 more

- **K1, K3, K4 and K7 are done; K2 is written but not built (20 Dec, 05:09).** `run.bat` / `run.sh` make
  an environment from `requirements-run.txt` (20 libraries, no GPU stack) and start the desk;
  `python -m fireline` is the same by hand. Tests, the freeze check and a start of the desk run on GitHub
  for every push, with a badge on the front page. A clean clone was followed word for word and timed
  (plan section 15s). `CHANGELOG.md` and `VERSION` exist. Open: the container has not been built (Docker
  was not running on the laptop); `run.sh` has not been run on Linux or macOS by hand; there is no
  licence file, because which licence to use is the team's decision; K5 waits for decision D3.
- **K1 (Must).** `run.bat` and `run.sh`: make the environment, install the small set of core
  packages, start the server, open the browser. A separate, short requirements file for running; the
  big one stays for training.
- **K2 (Must).** `Dockerfile` and one `docker run` line.
- **K3 (Must).** Tests run automatically on GitHub for every push, with a badge on the front page.
- **K4 (Must).** Clean-machine test: clone into an empty folder, follow the README word for word,
  time it. Fix whatever breaks.
- **K5 (Should).** A hosted copy with a public link, so a judge can click instead of install
  (decision D3).
- **K6 (Stretch).** A single Windows program file.
- **K7.** A licence file, a version number, a changelog of the event.
- **Done when:** the clean-clone test passes in under 10 minutes; the badge is green; the container
  starts and serves the interface offline.

### L. Documents — Must, 2 sessions

| File | For whom | Holds |
|---|---|---|
| `README.md` | judge, first two minutes | idea, result, pictures, how to run |
| `docs/USER_GUIDE.md` | the duty officer | install, the eight steps, what each screen means, what to do when it is wrong |
| `docs/TECHNICAL.md` | the technical judge | methods, equations, assumptions, limits: the "technical documentation" the statement asks for, in one place |
| `docs/MODEL_CARD.md` | anyone asking "can I trust it" | what the risk model and simulator are for, what they were tested on, where they fail |
| `docs/DATA.md` | data judge | every source, licence, how it was cleaned, what our own data set contains |
| `docs/TEST_PROTOCOL.md`, `docs/ORGANISERS_TEST.md` | every judge | package A |
| `docs/ADAPTION.md` | sponsor judge | package J |
| `docs/DISCLOSURE.md` | rules | libraries, models, platforms, AI tools |
| `docs/ROUND1.md` | portal | answers per criterion, kept current |

- **Started (20 Dec, 05:22).** `docs/USER_GUIDE.md` is written against the screens as they are now: one
  fire from the first report to the report afterwards, the roster, the other screens, and a table of
  what to do when something goes wrong. `scripts/check_docs.py` checks every link to a file in every
  document (16 documents, 76 links, none broken) and runs on every push. Still to write: `TECHNICAL.md`,
  `MODEL_CARD.md`, `DATA.md`, `ADAPTION.md`, and the script that compares figures with `evidence.json`.
- **Done when:** every link works (checked by script); every figure is read from `evidence.json` by a
  script that fails if a document disagrees with it.

### M. Presentation — Must, 2 sessions

- **M1. Deck** rebuilt around the real-world story of section 3.2 and the test on their data.
- **M2. Video**, two to three minutes, recorded from the running system by script so it can be
  re-made after any change. You add the voice, or we use captions.
- **M3. Question bank**, `docs/QUESTIONS.md`: the forty questions a judge is likely to ask, each with
  a three-sentence answer and the file to open. Section 8 starts it.
- **M4. Rehearsal.** You present to me in writing or aloud; I ask the questions.
- **Done when:** the talk fits the time limit (TO FIND OUT) with a minute spare, twice in a row.

### N. Submission — Must, 1 session

- Read the portal's fields and limits; fill from `docs/ROUND1.md`.
- Final clean-clone test from GitHub. Tag `v1.0-submission`.
- Offline copy of everything on the laptop and on a USB stick: repository, deck as PDF, video.
- **Done when:** the portal shows the submission as received, and you have a screenshot of that.

---

## 5. The schedule

I work when you ask me to, so the plan is an **order**, with clock times as targets. Sessions marked
▶ can run while you sleep if you start them before you go: they are long computations, and I will
have the result waiting.

### Sunday 20 December

| When | Session | Package | Result |
|---|---|---|---|
| 01:45 | 1 | this plan; A1 | Protocol written, models frozen, tag pushed |
| 02:30 | 2 | A2 | Mock data set and one-command test run |
| 03:30 | 3 ▶ | B1, B3 | Whole-district terrain, roads, villages fetched (needs D1) |
| *sleep* | | | |
| 03:45 | 4 ✓ | B2, B4 | Plan a fire anywhere in the district (done early) |
| 04:00 | 5 ✓ | C1, C3 | Live forecast with offline fallback, status line (done early; C2 detections wait for D2) |
| 04:15 | 6 (done early) | D1-D3 | Incident store, updates, re-plan, unit roster |
| 04:35 | 7 (done early) | D4-D6 | Duty-desk incident screen, after-action report, exports |
| 04:48 | 8 (done early) | E1, E2 | Phone order page, Tamil, QR, print; keeps its order without a signal |
| 19:30 | 9 | H1, H4 | Three more baselines; roads; pull-back time |
| 21:30 | 10 ▶ | I (first pass) | Full scorecard with six strategies, overnight |

**Sunday gate (22:00):** the eight steps of section 3.2 run end to end. If they do not, Monday
morning finishes them before anything else starts.

### Monday 21 December

| When | Session | Package | Result |
|---|---|---|---|
| 09:00 | 11 | H2, H3 | Gap to the best possible; coordination measures |
| 10:30 | 12 | G1, G2 | Robust plan; double-rate scorecard |
| 12:30 | 13 | F1, F2 | Daily bulletin; calibration |
| 14:30 | 14 | J3 (D5 and D6 were done early, Sunday 04:35) | Hosted model writes the report and the Tamil order |
| Sun 05:09 | 15 (done early, but for the container build) | K1–K4 | One-command run, container, automatic tests, clean-clone test |
| 18:00 | 16 | J1 | Small model measured by our own check (needs D4) |
| 19:30 | 17 | E2, K5 | Phone works offline; hosted link (needs D3) |
| 21:00 | 18 ▶ | I (final), F3, G3 | Everything re-run overnight; the two experiments |

**Monday gate (22:00):** every Must package is done or has a named remainder of under two sessions.
If not, Should packages still open are cut, in the order of section 7.

### Tuesday 22 December

| When | Session | Package | Result |
|---|---|---|---|
| 08:00 | 19 | L | User guide, technical document, model card, data sheet |
| 10:00 | 20 | M1, M2 | Deck and video |
| **12:00** | | | **Feature freeze. Nothing new after this** |
| 12:00 | 21 | M3, M4 | Question bank; rehearsal |
| 14:00 | 22 | K4 again | Final clean-clone test; fix only what breaks |
| **16:00** | | | **Code freeze. Only documents after this** |
| 16:00 | 23 | N | Prepare the package and offline copies. Check the portal instructions if available. |
| **20:00** | | | **Internal target for a tested package** |
| **23:59** | | | **Development ends. Record the final revision and file checksums.** |

### Submission and evaluation

The portal closes Thursday 24 December at 23:59 IST. Use the extra time only to submit the completed project and retain the receipt. [Evaluation and results](SUBMISSION.md#final-schedule) follow on 25 and 26 December.

### Whenever the organisers' data arrives

Everything stops and A3 runs. It is two sessions: one to map and clean, one to test and write up. The
schedule above slides by that much, and the cut order in section 7 absorbs it.

---

## 6. How we keep it honest

These hold for every package.

1. **Nothing is claimed that was not measured.** Every figure in a document comes from a file a
   script wrote.
2. **Negative results are kept.** The README already has a "what did not work" section. It will grow.
3. **Held-out means held out.** Models are chosen on training years, judged on later years, and
   tested on the organisers' data exactly once as frozen.
4. **Every comparison is paired.** Same fire, same weather, same units, same random numbers.
5. **Tests before features.** A package is not done until it has tests and the whole suite passes.
6. **Small commits, on your word.** I commit and push only when you say so. I will ask at the end of
   each session.
7. **No secrets in the repository.** Keys stay in the environment. I scan before every commit.
8. **Everything used is disclosed.** New libraries, data, models and tools go into
   `docs/DISCLOSURE.md` in the same commit that introduces them.

---

## 7. What gets cut, in this order, if time runs short

1. K6, the single Windows program.
2. G3, the attempt to explain fast years.
3. F3, the attempt to beat the last-seen rule.
4. E2, the phone page working offline.
5. J2, a second fine-tune.
6. K5, the hosted link (the video stands in for it).
7. F1 and F2, the daily bulletin (the risk map as it is stays).
8. G1 and G2, the robust plan (we keep reporting the double-rate result as it is).
9. D5 and D6, the report and exports.

Never cut: A (the test on their data), H1 (stronger baselines), K1–K4 (anyone can run it), L, M, N.

---

## 8. Questions a judge will ask (the start of the question bank)

| Question | Short answer today | Made stronger by |
|---|---|---|
| Did you train on our data? | No. Models were frozen and tagged before it was released; here is the tag and its time | A |
| Is your simulator realistic? | Right scale against 393 real fires, 0.4 to 1.8 times the real distance by year. Not fitted | G |
| Your baseline is weak. | Agreed; so we added three more and report against the strongest | H1 |
| How good is your plan compared with the best possible? | Measured on small cases: within X % | H2 |
| What if the wind changes? | It re-plans. A 90° turn costs 1.1 ha on average and every fire is still contained | I |
| What if your spread rate is wrong? | We plan at the expected rate and check the line at double | G1 |
| Where is the multi-agent part? | Each unit has its own position, speed, capacity and cooldown, gets its own task, and is re-tasked when another is lost | H3 |
| Why not reinforcement learning? | The problem has an exact solution that runs in milliseconds and can be explained to an officer. A learned policy would need a simulator we trust more than we do | TECHNICAL.md |
| Why a minimum cut? | Containment is separation: no path may remain from fire to unburned ground. The cheapest set of cells that removes every path is a minimum cut by definition | TECHNICAL.md |
| How does the model handle a place it has never seen? | 0.843 AUC when whole blocks of the map are held out, against 0.869 when only years are | F |
| Does it work without internet? | Yes. Here, with the Wi-Fi off | C, K |
| Who would use this? | A range duty officer. Here is the whole fire, from the bulletin to the report | D, E |
| What did the language model add? | It writes the order in plain English and Tamil. It decides nothing, and a check drops any answer with an invented number | J |
| Your fine-tune failed. | By the platform's judge, yes: 20 against 80. By our own check: here is the count | J1 |
| What would you do with another month? | Field survey of fuels, GPS unit tracking, several control rooms on one incident | TECHNICAL.md |

---

## 9. Finished means all of these

- [x] Plan for fuel-bearing ground across the district. Water and bare ground can be refused.
- [x] Use the current forecast when available, label its age and support a dated offline replay.
- [x] Open, update, re-plan, close and report an incident. Reopen stored records after restart.
- [x] Display English and Tamil orders in a 390 px browser viewport.
- [x] Complete an exercise offline, including the printed and map exports.
- [x] Verify frozen models and settings against the pre-release tag.
- [x] Clean and document the supplied Blackout reference files.
- [x] Record the frozen reference evaluation and verify the repeat. Blind scores remain unknown.
- [x] Run the [paired response trials](TRIALS.md) and test the live demo with partial and complete outages.
- [x] Compare four baselines and measure the gap to optimal plans on small cases.
- [x] Test the first order at faster spread and repeat the double-rate comparison.
- [x] Check risk calibration, daily ranking and the persistence baseline.
- [ ] Verify this release on GitHub Actions after the push.
- [x] Supply the one-command launcher and retry an interrupted installation.
- [x] Run the container and verify the plan, incident, exports and phone page.
- [x] Time a clean GitHub clone and launcher with cached dependencies. The first candidate took 106 seconds including the exercise checks.
- [x] Provide one offline experiment command and document which inputs are archived.
- [x] Supply the user and technical guides, model card, data sheet and disclosure.
- [x] Check generated tables and slide figures against the measurement files.
- [ ] Automatically verify every figure in all historical prose.
- [x] Produce the slide deck, 4K walkthrough and forty practice questions.
- [ ] Complete two timed team rehearsals and a physical phone and Tamil review.
- [ ] Submit through the portal, retain a receipt and tag the actual submission.
- [ ] Verify offline copies on both the laptop and a USB stick.

## 10. Your part

### Only you can do these

| # | What | By when |
|---|---|---|
| 1 | Ask the organisers the six questions in section 1 | Sunday morning |
| 2 | Tell me the moment the dataset is released, and where the files are | when it happens |
| 3 | Open the deck and the README on GitHub once and tell me if anything looks wrong | Sunday |
| 4 | Get a free NASA FIRMS key if we use live detections (decision D2) | Sunday noon |
| 5 | Find one Tamil speaker to read one order aloud and tell us if a crew leader would understand it | Monday |
| 6 | If you can reach anyone who has worked a forest fire, show them the order sheet for five minutes. One real remark is worth a slide | Monday |
| 7 | Rehearse the talk | Tuesday 12:00 |

### Decisions I need, with what I would choose

| # | Decision | My choice | Why |
|---|---|---|---|
| D1 (answered yes, 20 Dec; done: 54 MB fetched, 2.8 MB kept) | May I download public terrain, land cover and OpenStreetMap roads, villages and water for the whole district? Estimated under 300 MB to fetch, under 20 MB kept | **Yes** | Without it the system knows four sheets |
| D2 | Live satellite detections: get a FIRMS key, or leave it to clicking the map? | **Get the key** | It is the real-world trigger for an incident |
| D3 | A hosted public copy for judges? It means you create a free account on a hosting service | **Yes, on Monday** | Round 1 is judged remotely. Falls back to the video |
| D4 | Download the small model (about 4 GB) to measure it ourselves? | **Yes, on a good connection** | It turns "our fine-tune failed" into a measured answer |
| D5 | Launch one more fine-tune if, and only if, the order page shows 0 credits? | **Yes, after D4's result** | Only worth doing if we know what to change |
| D6 | Windows program file, or `run.bat` plus a container? | **`run.bat` plus a container** | Same result for a user, a third of the work |

The [submission checklist](SUBMISSION.md) supersedes these initial decisions.
