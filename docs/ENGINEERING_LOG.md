# Fireline engineering log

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
