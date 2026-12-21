# Dispatch under partial observations

[Dispatcher](../fireline/blackout_dispatch.py) takes the supplied fleet and a snapshot of four
64 × 64 probability maps. It reads no files, truth, weather, sensor packets, or later forecasts.
Create one instance per scenario. The caller must filter packets by arrival step before building
each snapshot and call `plan` with strictly increasing checkpoint steps. Each scenario starts
with all six units at their recorded cells and full loads at the first checkpoint.

## Comparing decisions

The [dispatch study](DISPATCH_STUDY.md) separates the fixed CAL01 diagnostic from simulated intervention outcomes. Its first candidate gives no credit to work completed at the 60-minute horizon. It selected fewer burning targets but increased reached area. The second candidate also increased area reached. Both keep the published forecast unchanged. The original rule below remains in the submitted build. Its priority is a heuristic, never an estimate of avoidable spread.

## Decisions

1. Exclude cells with active probability at least 0.20, affected probability at least 0.50,
   or no burnable ground. No route crosses those cells or cuts diagonally around blocked
   corners. A unit already in an excluded cell gets a position review and no new assignment.
2. Calculate shortest paths over eight neighbours on the 100 m grid. Use each unit's own
   speed in metres per minute. Round travel **up** to 10-minute intervals and reserve another
   interval per treatment. Give no credit for work finishing after 60 minutes.
3. Let `p` and `q` denote probabilities of new spread in 30 and 60 minutes respectively.
   For work finishing by 30 minutes use `q + 0.5 p`. For later work use `max(0, q − p)`.
   Weight this by `(1 − affected) (1 − burning) (1 + 0.25 U) / (1 + 0.05 t)`, where
   `t` is arrival in ten-minute steps and `U = 4 q (1 − q)`. This gives extra priority to
   uncertain spread within the eligible area. U measures binary variability, not sensor reliability.
4. Solve the maximum-weight one-to-one assignment jointly across available units. Extend
   assigned lines by another matching over adjacent cells until a unit runs out of load, time
   or positive priorities. Each round is optimal for its current scores. The full sequence is
   a heuristic. No cell receives two orders in a plan.
5. Return to the checkpoint's staging cell after the last treatment. Use a shortest path over
   the same eligible ground, at the unit's recorded speed. An empty load first triggers the
   full cooldown rounded up to whole intervals, then a refill in place. Returning uses time
   after the work window if needed. No spread beyond 60 minutes is forecast for this leg.
6. At the next checkpoint replay only travel and treatments already due. Keep the last reached
   cell, the remaining load and completed line. Discard unfinished work and fractional travel.
   A unit still resting at a checkpoint waits for the next planning call.

These are explicit dispatch assumptions for a synthetic exercise. The brief does not provide
unit telemetry, treatment outcomes, road speeds, refill locations or a validated safety rule.
Work is assumed to succeed as scheduled. The dispatcher does not change the probability maps.
Review holds and route conflicts before interpreting a plan. No evacuation or safety guarantee
is implied.

## Optional timing review

Run the following from the repository root using the original ZIP. Keep the generated folder private.

```sh
python scripts/blackout.py PATH_TO_ZIP --timing-review
python scripts/blackout.py PATH_TO_ZIP --timing-review --verify
```

The additional `outputs/blackout/dispatch_timing.csv` stays outside the submission archive. Regenerating without `--timing-review` leaves any previous report in place and prints a warning. Verification checks the file whenever present. Use `--timing-review --verify` to require the file even in a new directory. Each row corresponds to one scheduled treatment cell in CAL01 or a blind scenario. Holds and travel steps are excluded. For each cell the report uses the actual scheduled completion time and the four forecast layers at issue. It reads no future labels.

- `affected_by_finish` includes estimated existing damage plus new spread through completion.
- `spread_after_finish` covers the remaining probability of new spread by minute 60.
- `at_horizon` flags work at minute 60. Its remaining probability is zero by construction because the forecast ends then. Later value is unknown.

The timing split uses [piecewise interpolation](DISPATCH_STUDY.md#what-the-candidate-changes). These estimates flag decisions to inspect. They cannot guarantee safety or suppression success. Re-running with the flag regenerates the review for the current inputs.

## Reading the output

Rows are ordered by unit ID. `start_cell`, `load_cells` and `cooldown_left_min` describe
the checkpoint state. `action` is `build_line` or `hold`. `reason` explains the decision.
`target_cell` is the first treatment cell. `route` lists all treatment cells in order, separated
by spaces, excluding transit. `line_cells` counts them. `eta_min` is time from checkpoint to
first arrival and `finish_min` is time to finish the whole line before the return trip.
`spread_30`, `spread_60` and
`uncertainty` describe the first target. `priority` sums the assignment scores across the line.
A hold has null target, timing and target statistics, an empty route and zero priority.

## Synthetic check

Run `python -m pytest tests/test_blackout_dispatch.py -q`. In the two-unit fixture, one unit
can cover either target but the second can reach only the higher-probability target in time.
Serial assignment in ID order takes the highest probability first and covers 0.95 expected
newly affected cells. Joint assignment covers 1.65. This measures forecast mass covered in
one constructed example. It cannot establish hectares saved or performance on either blind case.
