# Adaption experiments

Fireline uses the simulator to make the order. The desk can ask a hosted model to rewrite an exercise briefing or draft a closing summary in English or Tamil. A user has to request it. The original text and the printable report work offline.

## Recorded usage

| Experiment | Evidence and decision | Credits recorded |
|---|---|---|
| Adaptive Data | Uploaded 2,513 simulated pairs. The service now reports success and 2,513 rows. On a **100-row interim sample**, the platform's score fell from 7.0 to 6.5. Prompt quality rose from 7.84 to 9.02 and completion quality fell from 5.86 to 4.06. We kept the originals. | 26 estimated at launch, final charge unverified |
| Hosted inference | [40 simulated states](../scripts/copilot_eval.py) per test. Gemma 4 31B returned acceptable digit strings in 40 English and 39 Tamil answers. A Tamil request failed. DeepSeek V4.1 Flash returned one usable English answer and 39 empty responses under the 700-token limit. Earlier parallel requests hit the rate limit. | 0.046 for this test including 0.038 for DeepSeek, about 0.06 including trials |
| Teacher data | Gemma answered [1,200 exercises](../data/briefings_teacher.csv). All 1,200 passed the numeric check. The median response had 116 words. | 0.126 |
| AutoScientist | Qwen3.5 2B with LoRA, three iterations in 56 minutes. The best reported win rate was 0.199 against a target of 0.7. On 200 held-out comparisons the platform's Gemini 3.1 Pro judge preferred the base roughly four times in five. | 150 listed, 0 at checkout with the event account voucher |
| Local evaluation | We downloaded the team's adapter and public base weights for a separate [paired numeric check](STUDENT_EVAL.md). Both passed 40 of 40. Seven base answers contained no digits. One passed despite reversing a direction. Neither model controls the simulation. | No hosted inference for this check |

The training recipe used rank 16, alpha 32, dropout 0.05, three epochs, a learning rate of 0.0001 and 0.06 warm-up. A second training order would need fresh confirmation of a zero total. No second order was placed. Price estimates, overlapping subtotals and recorded charges should be read separately.

The dated [experiment log](FIRELINE_PLAN.md) records the original observations, including the in-progress status at the time. See the [archived inputs](../data/results/inputs) for the inference record, [training script](../scripts/finetune_briefing_model.py) and [teacher generator](../scripts/make_teacher_dataset.py). Hosted requests can use credits. They are excluded from local reproduction.

## Limits and data boundary

[The check](../fireline/briefing.py) rejects a numeric token missing from the source state. A model can still attach a number to the wrong fact, omit information or translate poorly. The hosted scores above cover briefings. No equivalent accuracy claim is made for closing summaries. The Tamil wording awaits fluent review.

The closing draft sends simulated totals, event categories and elapsed times. Operator notes, names and exact locations are omitted. For a disconnected demo set `FIRELINE_OFFLINE=1`. Never place a key or an organisers' file in this repository.
