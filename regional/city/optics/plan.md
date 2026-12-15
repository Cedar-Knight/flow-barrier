# Sparse roadside observation check

Written before the corridor camera runs. See [the street protocol](../protocol.md) for the separate exchange study. The camera runs never request a lane. The aim here is to choose a small set of useful views for a subsequent control experiment.

## Fixed layout

One view per distinct position. Slots 0 and 1 cover the two ends of the 328 m road, slot 2 the straight approach through the T-junction, slots 3 and 4 the interior links. These are centre-mounted views looking in the same direction. Forward points towards node 17368. Backward points towards node 24701. The feeder may be informative, but its traffic can differ from the main road. This check does not represent side-road coverage.

| Slot | Segment | Position |
|---:|---:|---|
| 0 | 35778 | Signal end |
| 1 | 2739 | Far end |
| 2 | 16012 | Approach outside the chain |
| 3 | 5620 | Inner west |
| 4 | 35006 | Inner east |

## Measurements

1. Run two timing sweeps with 1, 2, 3 and 5 actual cameras on the road. `chain01` uses normal pacing with blocks 2,3,5,5,3,2,1,1. `chain02` uses capture setting 40 with 1,2,3,5,5,3,2,1. Each block lasts 1,024 simulation ticks. The first 256 ticks do not enter the poll denominator. Workers receive only images, timing and calibration. Rehearsals and timing sweeps do not train the site ranking.
2. Keep all five views active in two new processes for site selection. Use the persistent image tracker, two readers, a 560 m rendering rig and capture setting 40. Train the ranking on `rank01` through tick 12,288. Freeze it before scoring `rank02`. Test only the later interval of that second reload, ticks 12,289 to 24,576. Drop the first 256 ticks of each interval. The first decision follows another 128 ticks, giving 94 non-overlapping windows per interval. This is a time and process holdout on one map. Demand may repeat across reloads.
3. Form the 31 nonempty view subsets without recapturing traffic. Each uses only its selected observations, with the same compute load and time windows for every subset. Do not infer wall speed for fewer cameras from this replay. Use the timing sweeps for that question.
4. Reject missing, early or stale readings. At a decision tick the last exposure must have arrived, be at most 28 ticks old, cover at least 104 of 128 ticks and have no gap over 21 ticks. If any selected site fails, abstain. A missing result counts as a miss, including on neutral windows.
5. Reuse the [directional pressure and vote](../../vision/window.py). Per site and side, score twice the number of paired crossings in 128 ticks plus 0.75 times stock and 1.75 times slow stock. Take the arithmetic mean across the selected views. Compare its vote to a separate eight-tick game reference averaged over the four road sites. The reference always excludes the feeder and never enters the image estimate. This target measures a directional advisory at the study sites. It does not measure network demand, permission to switch or traffic gain.
6. Rank within each budget by the mean of the per-class fractions correct, over reference classes present. Break ties by fewer reversed calls, fewer calls on neutral traffic, then ascending slot numbers. Use the same rule across budgets with smaller budgets before slot numbers. Retain that choice even if the later interval disagrees. Report all missing, neutral and opposite calls and compare with the exact mean over uniformly sampled placements of the same size. Report the two physical ends separately, regardless of rank. The test is descriptive. Time windows share signal cycles and vehicles.

A failed or interrupted run gets its own record. Any changed conditions or repeats must be identified separately. None of these checks establish a safe deployment budget.
