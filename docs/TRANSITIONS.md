# Can the frozen spread equations rank next-step ignitions?

Fireline's directional spread score reached **0.456 average precision** on 11,700 complete transitions from 120 scenarios. Ranking by fuel density alone reached **0.323**. Ignitions accounted for 19.7% of the sample. A sensitivity check that removes a numerical effect at the moisture cutoff gave **0.440**.

This supplementary evaluation uses the historical transition table in the participant archive. It tests a single step of the [spread equations](../fireline/physics.py) on synthetic examples. The [Blackout forecast](BLACKOUT.md) has a different target and horizon. These scores cannot establish blind accuracy, probability calibration, field performance or a containment benefit.

## Results

The intervals below resample whole scenarios. Higher scores indicate better ranking.

| Ranking | Average precision (95% interval) | ROC AUC (95% interval) |
|---|---:|---:|
| Fuel density only | 0.323 (0.306–0.342) | 0.682 (0.670–0.694) |
| Frozen directional spread | 0.456 (0.438–0.475) | 0.736 (0.725–0.747) |
| Paired difference, frozen minus fuel | +0.134 (0.112–0.154) | +0.054 (0.037–0.071) |
| Sensitivity with ties at extinction | 0.440 (0.422–0.458) | 0.700 (0.688–0.712) |

The [aggregate record](../data/results/transitions.json) retains eight decimal places. Differences use unrounded estimates. The [tests](../tests/test_transitions.py) compare weighted rankings with scikit-learn, including tied scores and omitted groups.

### What the moisture cutoff hides

Of 5,260 transitions at or above the frozen moisture of extinction (0.30), **641 still ignited**. At that cutoff the model's damping polynomial should give zero. Floating-point arithmetic leaves a residual of about 4.44 × 10⁻¹⁶. Ranking can distinguish tiny positive rates even when the implied distances are negligible. The first comparison preserves the frozen arithmetic. The sensitivity row ties these cases at zero in the evaluation only. This reduces the apparent advantage, especially in ROC AUC. No model values were changed.

## How the check works

1. Read only `core_reference/historical_transitions.csv`. One row describes a possible transition to a target, with a binary `ignited_next_step` outcome. Of 12,120 records, 120 repeated all seven fields. Treat those as duplicates. Exclude 300 further records missing moisture, including 54 positives. The remaining 11,700 records include 2,306 ignitions and all 120 scenarios. Missing records could differ systematically from complete ones.
2. Rotate each edge so the target lies north. Assume positive slope means uphill toward the target and positive wind means a 10 m wind component toward it in m/s. Use absolute speed, reverse its direction for negative values and assume no crosswind. Apply the frozen open-ground adjustment. The table gives one density and moisture pair, so use that same bed along the edge. Density must exceed 0.05 for spread, as in the [original protocol](TEST_PROTOCOL.md). The table cannot resolve canopy, spotting, neighboring cells or both endpoint fuel beds separately.
3. Rank by directional spread rate in metres per minute multiplied by the 10-minute step and divided by the supplied distance in metres. This measures progress along the edge. It can exceed one. Use raw density for the simple baseline. Neither ranking uses labels, scenario identifiers or fitted parameters.
4. Pool complete rows for each point estimate. For each of 2,000 bootstrap draws, sample 120 scenario IDs with replacement, carrying all their rows together. Reuse the same draw for each ranking and compute the difference within that draw. The 2.5th and 97.5th percentiles give the intervals. All draws retained both classes. This treats scenarios as independent and weights larger scenarios by their row count.

## Reproduce offline

Run from the repository root with the original archive. Replace `PATH` with its local filename.

```sh
python scripts/freeze_models.py
python scripts/validate_transitions.py --zip PATH --check
```

The [validator](../scripts/validate_transitions.py) checks frozen models and parameters, checks the original hashes of the physics and configuration modules, then compares the full aggregate result including the input member hash. Omit `--check` to print the JSON. This analysis was added after release as a separate test of the existing equations. It leaves the [reference simulation](ORGANISERS_TEST.md) and all forecast and dispatch inputs unchanged.
