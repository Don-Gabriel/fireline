# Live trial protocol

## Question

Does replacing the previous Blackout forecast with the edge blend reduce the area affected after eight simulated hours? Both arms use the same six-unit assignment algorithm. The forecasts from commit `396f656` stay fixed. Fit their common LightGBM component on CAL01 alone. None of the new fires can select the models. The separate practice mode has no learned component and is excluded from this comparison.

## Design fixed before comparing arms

Use Fireline’s existing arrival-time simulator with ember spotting. It computes spread from fuel, moisture, wind, terrain and past travel. It receives no model probabilities. Test the four stored Nilgiris sheets and one procedurally generated hill landscape with seeds 3100 through 3111 inclusive. Each site and seed selects one ignition, shared across weather and sensor conditions. Do not drop losses, ties, fires near boundaries or slow fires.

Use the original reference spread and separate 2× and 4× speed sensitivity runs, changing only the reference rate on an experiment-local copy. The wind starts at 8 m/s from a seeded direction. Moisture shift is −0.04. At two hours use these six conditions.

| Clockwise wind change | Observation change |
|---|---|
| 0° | Ordinary coverage |
| 90° | Ordinary coverage |
| 90° | Lose one drone and add 30 minutes of satellite delay |
| 180° | Lose one drone and add 30 minutes of satellite delay |
| 90° | Lose every thermal source |
| 90° | Lose thermal and weather sources |

This gives 60 site and seed combinations, 180 spread settings and 1,080 paired trials. The **primary comparison** pools the two wind changes with partial failure equally across the three spread rates. Report each condition and the original rate separately. Complete loss of heat after hour two should remove the edge adjustment, providing a negative control.

## Fair comparison

The simulator samples the same sensor locations, errors and latencies for a given site and seed. Reports follow each arm’s own fire once treatments change its course. A model sees only packets that have arrived. The wind shown on a map is simulated ground truth. Both dispatchers begin with the same fleet, loads and staging points. Replan at hours three, five and seven. Only unburned cells can receive a line, and only after the scheduled travel and work finish. Fire wins ties. Failed attempts consume the scheduled effort. Also run the same fire without intervention.

The primary effect is previous minus updated hectares burned by hour eight. Positive values favour the update. Report wins, ties and losses and a paired 95% percentile bootstrap interval by resampling whole site and seed groups together across repeated settings. This describes simulation variation within this design. No claim of improvement if the primary interval includes zero.

Track full stops separately, defined as no possible spread along any neighbouring edge after the weather has stabilised. Count a fire still spreading at eight hours as unresolved. Report time capped at eight hours, attempts and completed lines. This strict stop differs from the original planner's 20-cell tolerance. Measure 30-minute ranking against unopposed spread at the first decision, before interventions change truth. Simulation results cannot establish field safety, suppression effectiveness in a real incident or blind challenge accuracy.

## Separate terrain experiment

Early trials suggested that better ranking can still lead to late or misplaced lines. Before running a new set of seeds we added a third, trial-only forecast. It uses the known ignition and terrain, detects a change in observed wind and compares travel times at 15 possible rates against received heat reports. Use 80% of that estimate and 20% of the Blackout edge blend. If the wind feed is lost for more than one hour, drop the extra estimate. The forecast has no access to the simulator's actual rate, seed, future wind or fire state. The travel calculation shares physical assumptions with the simulator, so this is a test of model behaviour under those assumptions.

Keep the two original methods, sites, three spread rates and end points. Use seeds 3200 through 3211 and the four outage conditions in the table. This yields 720 three-way trials. The primary comparison is previous minus terrain hectares at eight hours for the 360 partial outages. The secondary comparison is Blackout edge minus terrain on the identical fires. Report all losses and the two full thermal outage groups separately. All three responses should agree on complete sensor loss. This experiment cannot change the conclusion of the first comparison.
