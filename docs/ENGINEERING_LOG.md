# Fireline engineering log

## Ground movement correction

The 22 December audit of [677dd61](https://github.com/Don-Gabriel/fireline/commit/677dd6140cfcc72c2a76a012e81cfab4a9beaffa) found that a retreat could exceed the unit’s remaining travel time. In Ooty seed 12, step 8, two shortest legs cost 3.582 walking-equivalent cells against a budget of 3. In Mukurthi seed 6, step 20, the last visible flame had faded. Six active cells could still spread and a crew was caught.

The [shared environment](../fireline/env.py) now budgets both legs together. Retreat uses the same road costs from the current position. It excludes predicted spread cells and does not look ahead at random ember landings. If a unit cannot escape, it stays put and the attempt counts as blocked. Ordinary navigation also refreshes on new ignition reports and excludes unsafe starts as transit cells. [Route tests](../tests/test_roads.py) and [both incident replays](../tests/test_spotting_and_safety.py) cover these changes.

All 2,400 rows were paired by site, condition, seed and strategy. Each strategy ran 400 times. The comparison is between the preceding published simulator and the corrected rules at `b4fc505`. The model and parameter freeze, seeds and strategy choices stayed fixed.

| Strategy | Mean area before → after (ha) | Mean travel before → after (km) | Retreats before → after | Exposure events before → after | Blocked after |
|---|---:|---:|---:|---:|---:|
| Minimum cut | 5.1175 → 5.1175 | 10.031 → 10.037 | 3 → 4 | 1 → 0 | 0 |
| Greedy line | 5.1375 → 5.1375 | 23.517 → 23.519 | 7 → 4 | 0 → 6 | 6 |
| Nearest flame | 9.9100 → 9.8750 | 17.137 → 17.182 | 33 → 34 | 7 → 6 | 6 |
| Head attack | 9.7850 → 9.7725 | 17.614 → 17.726 | 33 → 28 | 9 → 11 | 11 |
| Protect values | 9.8100 → 9.7725 | 17.691 → 17.719 | 23 → 23 | 5 → 7 | 7 |
| No response | 136.2600 → 136.2600 | 0 → 0 | 0 → 0 | 0 → 0 | 0 |

A replay of the 64 runs with a retreat or exposure checked the shortest possible cost of each leg on the navigation graph. The earlier build exceeded its budget on 69 of 99 retreats. All 93 corrected retreats fit the budget. The Ooty example now costs 2.365 of 3.000 cells and the Mukurthi example costs 2.918 of 3.054 cells. The earlier code did not record blocked attempts. Removing infeasible escapes increased exposure counts for some strategies. The 30 blocked attempts remain in the evaluation. An exposure counts one simulated ground unit on a flaming cell at the end of one step. It cannot establish the consequences for people. The [supplied reference report](ORGANISERS_TEST.md) matched the earlier report after the correction. Blackout uses its own dispatcher.

### Grouped comparison

As an additional sensitivity check, keep all five conditions for each site and seed together. Using NumPy’s default generator seeded at 167, draw 10,000 samples of 80 groups with replacement. For greedy line minus minimum cut, the middle 95% of mean differences ranged from −0.30 to +0.37 ha, 14.86 to 16.17 actions, 12.14 to 14.89 km and 16.8 to 32.4 minutes. The four-site result supports a reduction in work. It cannot establish an area advantage on new terrain.

### Doubled spread

The faster-spread sensitivity run is a separate experiment. Each policy used the actual doubled rate for planning. An event can recur across units and steps in one incident.

| Strategy | Mean area before → after (ha) | Contained before → after | Exposure events before → after | Cases with exposure after |
|---|---:|---:|---:|---:|
| Minimum cut | 46.0250 → 46.0975 | 394 → 393 | 9 → 65 | 41 / 400 |
| Greedy line | 40.6350 → 39.7375 | 370 → 371 | 21 → 118 | 60 / 400 |

Zero minimum-cut exposures at the reference rate cannot be extrapolated to more severe fires. Containment and crew exposure measure different things. These results support simulation exercises only. The [fixed first-order test](ROBUST.md) has a different information constraint.

To reproduce the comparison, run `python scripts/reproduce.py --only baselines` in separate checkouts of both revisions and join `outputs/scorecard_real_six.csv` on condition, seed and strategy. Repeat with `--only double` and `outputs/scorecard_real_spread2.csv` for the sensitivity test. Use the full scorecards, including every blocked attempt. For the additional experiments see the [reproduction guide](REPRODUCE.md).

[Implementation plan and prospective criteria](superpowers/plans/2026-12-21-fireline.md)

## Baseline recorded 21 December 2026

Commit `a07e8fa`. The published withdrawal case omitted one action and 3 km. The CAL01 fixed replay selected 41 targets, including eight burning at issue and twelve newly affected by minute 30. The previous 720 wind-turn pairs showed a 1.113 ha mean reduction with the edge forecast and no observed full stops in eight hours. Keep the historical comparison intact.

The private participant data, exports and runnable Windows kit remain local. Only aggregate participant metrics, synthetic trial results and reproducible code go into the repository.

## 22 December · resource correction

`af0bcbf` reproduced and fixed the disappearing work. The first regression lost one of two completed actions. The environment now transfers counters at withdrawal. A repeated or unknown ID has no effect. Burnovers use the same rule. Distance stays in cell units until metric conversion. The regression includes a second withdrawal, further work by a survivor and a crew that travelled before withdrawal. Eight coordination tests passed. The model freeze passed.

The original baseline and new output were joined on condition, seed and strategy. Original tables were checked against the hash in the previous reproduction record. The comparison ignores timing columns. Every other field outside actions, distance and burnovers must agree exactly. No non-withdrawal row can change. This also checks runs in which the affected counters were zero.

Across the 2,400 baseline rows the correction affected 342 rows, restoring 557 actions and 1,049.31 km in total. The 400 minimum-cut runs recovered 85 actions and 191.62 km. The 400 greedy-line runs recovered 236 actions and 266.58 km. Final area and containment time were unchanged. Per fire, minimum cut used 6.390 actions and 10.031 km versus 21.885 and 23.517 km. These costs include all crews through their withdrawal time. The cumulative metrics and current fleet therefore answer different questions.

`a826d5e` makes the coordination and robustness tables reproducible using `python scripts/doc_tables.py --write`. The documentation regression failed on missing table markers and passed with the new generators.

## 22 December · independent ignition evidence

`dbcc649` added the [transition check](TRANSITIONS.md). Removing 120 repeated and 300 incomplete records left 11,700 examples. Across 120 scenarios, next-step AP was 0.456 for the frozen equations and 0.323 for fuel density. A sensitivity check tying negligible rates at the moisture cutoff gave 0.440. Keep the original arithmetic to respect the frozen protocol. The sensitivity result makes the effect of tiny numerical differences visible. Neither is a calibrated probability. Fourteen tests and a repeat from the ZIP passed.

## 22 December · dispatch experiment

`589c8fa` fixed the candidate and study before simulation. The tests failed first on missing policy support and study code. All 26 relevant tests passed after implementation. The two original horizon bins are treated as uniform in time within each bin. Count only risk remaining strictly after work, with no extrapolation beyond 60 minutes. This approximation may miss later value or penalise long travel. The incumbent uses the original score. Simulation fire propagation occurs before work at a shared clock tick. The historical trial uses the original dispatch rule so past results remain reproducible.

The independent check on the initial experiment found a verification gap. It compared only the 30-minute map because that is what the older AP calculation returned. A regression deliberately altered the 60-minute map and the old guard missed it. Commit `34c31d7` checks all four layers. The dispatch decisions, score and sample definition are unchanged. Thirteen related tests passed after the correction.

## 22 December · reference terrain

[Four mappings](ORGANISERS_TEST.md), four conditions and six strategies give 96 outcomes. Commit `8c374f2` retains the control. It then reverses the north axis, masks 206 rock cells and replaces neighbour-based fuel filling with the Blackout cover medians, one change at a time. Positive y pointing north is our explicit assumption. Rock stays traversable in core movement. The original control matched its earlier results except for restored actions and distance under withdrawal. Two full replays matched the reference report, four regression tests passed and the model freeze held.

Under delayed dispatch, aligning the north axis changed minimum cut from 2 ha at 170 min to 1 ha at 160 min. The final aligned grid retained that result. The original normal case reached containment at 100 min. The wind and withdrawal events at 120 min came too late to test adaptation there. Use the separate paired trials for changing conditions.

## Scope at release

This phase leaves the user interface and the experimental live walkthrough unchanged. A future interface review should make sensor age, the selected method and the completion deadline visible before interpreting results. The original trial-only terrain forecast shares spread equations with its evaluation simulator. Its example of 93 versus 100 ha cannot be attributed to Blackout edge. Without the ZIP the trial uses a practice fleet.

## 22 December · first policy decision and amendment

The [720-pair comparison](DISPATCH_STUDY.md) rejected the new rule. The fixed CAL01 replay went from eight currently burning targets to four, yet the simulated partial-outage cases worsened by 1.60 ha on average. These are separate measurements. The first rule encourages reachable work but can prioritise low-impact cells. The follow-up amendment records the second design before the next seeds are opened. It keeps the baseline, changes the joint dispatch rule, adds a stricter interval and uses a new independent batch.

## 22 December · accounting replay across spread rates

The rerun was launched from clean code at `af0bcbf`. The historical tables were verified with their pre-change digests in `a07e8fa`. The corrected digests and commands are in the [reproduction record](../data/results/reproduce.json). All final areas, containment states and times agreed exactly. Only withdrawal rows changed among the non-timing fields. The first two batches reuse fires and strategies, so these counts describe rows rather than independent incidents.

| Batch | Runs | Withdrawal rows | Changed rows | Recovered actions | Recovered km | Recovered simulated burnovers |
|---|---:|---:|---:|---:|---:|---:|
| Standard with ablations | 3,600 | 720 | 485 | 749 | 1,510.33 | 0 |
| Standard six responses | 2,400 | 480 | 342 | 557 | 1,049.31 | 0 |
| Twice the spread | 2,400 | 480 | 399 | 1,098 | 1,360.51 | 3 |
| Half the spread | 2,400 | 480 | 286 | 353 | 832.90 | 0 |

The second complete evaluation of the 720 first-candidate pairs matched every row, the statistical summary and the CAL01 audit byte for byte. It used the expanded four-layer equality check. The coordination audit independently reproduced all 2,400 final areas with zero maximum difference.

## 22 December · second dispatch design

Plan amendment `c635887` set aside seeds 4200–4211. Commit `feaa3f4` fixed the new candidate after 23 focused tests passed. It uses the local mean of the 60-minute spread map in a 3 × 3 neighbourhood and scales the remaining exposure by the time available. A unit with load remaining can stop along the original return path where the maximum 60-minute cumulative exposure in a 5 × 5 neighbourhood is below 0.20. This threshold repurposes a conservative exclusion level from the original dispatcher. The buffer is an exercise assumption and has no field validation. All travel is charged. Units with empty loads follow the original rest and return rule.

## 22 December · second decision and dispatch limits

Both candidates failed the [prospective rule](superpowers/plans/2026-12-21-fireline.md). In the second batch the 360 primary cases reached 621.67 ha with the original rule and 623.25 ha with the new one. The 1.58 ha increase has a two-sided 97.5% interval of 0.82 to 2.36 ha. The candidate won 97, tied 98 and lost 165. The [full report](DISPATCH_STUDY.md) includes the other 360 settings. Neither policy fully stopped a primary fire within eight hours in either experiment.

The second batch hit a local memory limit while the video was encoding. We retained 596 finished pairs, checked their scenario keys, repeated the last 12 with two workers and matched those rows exactly. We completed the 124 missing pairs. Independent review checked all 720 unique keys per experiment and recomputed both primary comparisons. The first policy completed more treatments. The second selected too few cells in the observed CAL01 footprint. Neither justifies replacing the existing dispatcher. Commit `fb3160b` records that decision and keeps the two experimental rules out of the exported orders.

The [forecast comparison](TRIALS.md) holds dispatch fixed. Across its 360 primary cases the submitted edge forecast improved average precision from 0.088 to 0.102 and reduced mean area by 0.96 ha (95% interval 0.23 to 1.76 ha), about 0.15%. The dispatch comparisons instead hold the forecasting algorithm fixed. These separate estimates cannot be added together. The full stop criterion in these trials is stricter than the core simulator's containment rule.

## 22 December · reference checks and handoff

- The 20-site extension used 1,800 runs. At standard spread the minimum cut needed 8.20 actions against 23.06 but reached 7.21 ha against 6.60 ha for greedy line. At double spread it contained 97 of 100 fires against 79. The [model card](MODEL_CARD.md) describes the trade-off.
- We regenerated the exact comparison, [robustness table](ROBUST.md), coordination table and evidence file. Under double spread both opening-order variants contained 391 of 400 cases. Counting every crew restored one previously missed burnover in the expected first order, bringing it to 17 versus seven for the checked order.
- A separate export audit checked 40,960 unique forecasts, ten blind checkpoints and 60 orders. The 57 build orders scheduled 86 cells. The remaining three orders were holds. The optional [timing review](BLACKOUT_DISPATCH.md#optional-timing-review) covers those cells plus 41 CAL01 cells. Of the 86 blind treatments, 24 finish at minute 60. There is no forecast time left to assess subsequent spread at those cells. The file stays local and outside the four-member ZIP.
- Independent review identified an old timing report that could survive a later run unchecked. A failing regression reproduced the problem. Generation now warns if the report was left in place. Verification includes it automatically, and the real participant replay matched byte for byte. The CLI flag can also require it explicitly.
- The first Linux container replay matched the contents of every Windows export member. The ZIPs differed at exactly four offsets, one host-system byte per file. A regression reproduced those differences. Setting the four host tags to the original Windows value gave matching archives on the two tested builds. The original submission payload and predictions stayed unchanged.
- The [deck](deck/Fireline.pdf) passed the 17-slide check with 61 figures. The [updated 4K film](demo/VERIFY.md) passed a full decode. The [judge rehearsal](QUESTIONS.md) uses the submitted forecast first and keeps the exploratory forecast separate. The UI remains deferred.

## 22 December · release checks on the earlier build

Commit `d949886` collects the last benchmark updates. Commit `838e32d` fixes verification and ZIP reproducibility. The first Windows test passed the application checks but encountered an open temporary folder at teardown. The folder was released. The first build had started before the metadata fix, so we built again in a fresh directory. The new executable matched all four changed application modules and 25 result files. Its offline test completed and shut down cleanly.

Both Windows and the local Linux container started in practice mode, loaded the participant ZIP, ran the forecast and reproduced the same four-file export as the CLI. Archive SHA-256 was `fe8669e362698d9a7df42ef9fe0ea0a81f2e2770ed6103c05a8efd63cf3ce410`. We checked the live examples against the stored cases, including the average precision values. At Masinagudi with a 90-degree wind shift and partial sensor loss, Blackout edge changed area from 245 to 243 ha on seed 3107 and from 218 to 238 ha on seed 3108. Both runtimes also passed the three-way simulation, incident creation, Tamil order page and PDF, text, GeoJSON, KML and report endpoints.

The freeze matched. All 17 generated tables matched the evidence file. The document checker found zero broken local links and skipped external links. Both dispatch reports regenerated from their paired rows and both returned ineligible. The public changes contain no frontend edits, raw participant files, generated blind orders, private timing reports or executable. Local release archives and their checksums are separate. The final platform upload depends on the organisers’ portal schema and access.

The expanded local suite passed all **371 tests** in 650.95 seconds. The ingestion test emitted one pending deprecation warning from Rasterio. The release procedure checks the source archive against its Git commit, compares the embedded documents and executable, verifies the 16 replay files, and requires identical submission ZIPs from the CLI, Windows and Linux. The private `outputs/SHA256SUMS.txt` covers the eight handoff files. Use the [tests workflow](https://github.com/Don-Gabriel/fireline/actions/workflows/tests.yml) for the independent Linux result associated with the published revision.
