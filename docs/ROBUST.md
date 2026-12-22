# What if the fire spreads twice as fast?

**The check found an alternative for 183 of 400 opening orders in the doubled-rate experiment.**
Both responses contained 392 fires. The estimated area saved was 1.98 ha per case, with a 95%
interval from −0.34 to +5.81 ha. The experiment does not establish an improvement in burned area.
The desktop shows alternatives for review and leaves the regular order and map unchanged.

## Reading the order

The [spread check](../fireline/robust.py) starts from the fire at the time of the order. It preserves
partial progress between cells, roads, unit positions, loads and delays. It replays the assigned jobs
in the same simulator, without changing the assignments. Weather stays at its current value. The
replay excludes future reports and surprises and uses one separate, repeatable ember draw (seed 81273).

The first test doubles the base spread rate. A line cell burning before treatment, an attack failing
because the flame is too intense, or a new ground-unit burnover fails the check. The order must also
be feasible and contain the fire within the remaining simulation time. The simulator counts containment
when at most 20 more cells are reachable under the driest conditions seen so far.

The desk also tests the original order from 1× in 0.2× steps up to the first failure. A displayed
1.4× means that 1×, 1.2× and 1.4× passed. It says nothing about in-between rates, other winds or
different ember paths. A fixed order may fail even when the map shows that repeated re-planning
eventually contains the fire.

On failure at 2× the solver tries a cut using faster arrival times. It then tries line alone with
minimum stand-offs of 0, 40 and 120 minutes, using the existing schedule and feasibility checks.
The desk offers the first candidate with a line that passes replay at both 1× and 2×. If none passes,
it says so. This bounded search can miss a viable line. These are simulation results for review,
without field validation.

## Paired double-rate scorecard

The [experiment](../scripts/robust_scorecard.py) uses 20 seeds at each of four public terrain sites
under five conditions. All 400 fires spread at twice the default rate from ignition. At dispatch after
one hour both new responses see the same fire extent and assume the expected spread rate. The checked
response substitutes the verified alternative when available. Otherwise both follow the same order.
They then resume normal re-planning using the observed rate, including changes of wind, new ignitions
and unit loss. The simulator runs for up to 16 hours. Both have four crews and one helicopter.

For comparison the original six responses have access to the actual rate from the start. Their
2,400 results come from the existing scorecard after verifying its timing-independent digest against
the [reproduction record](../data/results/reproduce.json). The new experiment changes no published run.

<!-- table: robust_work -->
| Response | Mean final area (ha) | Contained out of 400 | Mean actions | Total simulated burnovers |
|---|---:|---:|---:|---:|
| Expected first order | 53.52 | 392 | 30.28 | 105 |
| Checked first order | 51.55 | 392 | 30.91 | 75 |
| Minimum cut with the actual rate | 46.10 | 393 | 27.01 | 65 |
| Greedy line | 39.74 | 371 | 41.39 | 118 |
| Protect values | 165.53 | 357 | 89.00 | 140 |
| Head attack | 209.13 | 312 | 92.13 | 234 |
| Nearest flame | 173.80 | 356 | 85.92 | 120 |
| Left alone | 454.83 | 0 | 0.00 | 0 |
<!-- /table -->

<!-- table: robust_conditions -->
| Condition | Cases | Replaced | Expected (ha) | Checked (ha) | Saved (ha), 95% interval | Checked contained |
|---|---:|---:|---:|---:|---:|---:|
| Dry afternoon | 80 | 48 | 17.93 | 17.81 | 0.11 (−0.35 to 0.52) | 80 |
| Worst days | 80 | 29 | 62.29 | 59.54 | 2.75 (−1.01 to 9.56) | 79 |
| Two ignitions | 80 | 48 | 24.60 | 24.61 | −0.01 (−0.49 to 0.40) | 79 |
| Wind turn | 80 | 29 | 71.90 | 68.96 | 2.94 (−0.99 to 8.93) | 78 |
| Crew lost | 80 | 29 | 90.89 | 86.80 | 4.09 (−0.90 to 11.85) | 76 |
<!-- /table -->

The checked response burned less in 79 cases, more in 64 and the same area in 257.
Every interval crosses zero. The intervals use 5,000 paired bootstrap
draws, resampling site and seed together to keep related conditions together. Positive values mean
less area burned with the check. Differences use unrounded pairs. A burnover counts one ground unit
on a flaming cell at the end of a simulated step. Several exposures can occur in one incident.
Counts include crews subsequently withdrawn.

## Can earlier rain and the season correct the estimated spread?

**Rejected.** On 159 held-out pairs of VIIRS passes, the [weather correction](../scripts/spread_correction.py)
increased average absolute distance error by 80.3 m. It also lost on the primary score, the mean
absolute logarithm of predicted distance divided by observed distance. Lower is better on both.

| Test year | Pairs | Unadjusted log error | Corrected log error | Unadjusted absolute error (m) | Corrected absolute error (m) |
|---|---:|---:|---:|---:|---:|
| 2022 | 5 | 1.0956 | 0.5370 | 1,052.1 | 721.2 |
| 2023 | 29 | 0.5961 | 0.7206 | 539.8 | 693.7 |
| 2024 | 125 | 0.7993 | 0.9105 | 621.2 | 700.8 |
| All | 159 | 0.7716 | 0.8641 | 619.9 | 700.2 |

Of [408 matched pairs](../fireline/growth.py), 15 lacked a usable simulation and six lacked 30 complete
preceding days of rain. The remaining 228 training pairs span 2017–2021. For each pair we measured
median movement using the same distance rings for observed and simulated active pixels. Each pair has
equal weight. Chance matches cannot be identified individually, so this check keeps them. The usual
pooled growth check estimates and subtracts their aggregate contribution.

A ridge regression (penalty 10) estimates the log ratio of observed to simulated distance using the
previous 30 complete local days of rain, consecutive dry days capped at 30 (a wet day has at least
1 mm), and sine and cosine of the month. Scaling and fitting use training pairs only. A constant
training-period ratio also lost, with log error 0.7839 and absolute error 652.7 m.

The baseline simulation uses recorded weather between passes, so this is a retrospective test of a
correction. The only winning year for the rain model has five examples. The test set is dominated by
2024 and cannot establish what caused the differences between years. No fitted correction enters the
application or the frozen models.

## Reproduce

The [summary](../data/results/robust.json) includes every condition and strategy. Run these commands
from the repository root with the project environment active. If the original double-rate CSV is
already present, skip the first command.

```sh
python scripts/scorecard.py --sites masinagudi ooty coonoor mukurthi --seeds 20 --jobs 5 --spread 2.0 --out outputs/scorecard_real_spread2.csv
python scripts/robust_scorecard.py --jobs 5 --check
python scripts/spread_correction.py --jobs 5
python -m pytest -q tests/test_robust.py tests/test_spread_correction.py
```

Omit `--check` to rebuild the summary and write the 800 paired rows to `outputs/robust.csv`.
The independent weather experiment writes `outputs/spread_correction.json`.
