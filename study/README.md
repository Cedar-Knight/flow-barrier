# Tidal lane experiment

[English report](../output/pdf/Tidal-Lane-Study.pdf) · [Comparisons as CSV](results/key-results.csv) · [Design and decision history](design.md) · [Machine-readable results](results/summary.json)

The report uses three kinds of evidence. Native Cities: Skylines tests changed lane direction on isolated tracks and on roads leading to shared highways. A separate Eclipse SUMO network followed traffic through a signal and a shared exit. Two transport agencies supplied observed volumes. All travel times were simulated. No camera, video, hardware or private city save was used as input.

The comparison CSV has one row per contrast against fixed 2/2. Positive values in `saved_pct` mean shorter trips. `low_95` and `high_95` give the paired interval in percent. A blank means unavailable. `road_saved_pct` excludes the wait for physical entry. The matching interval and win count use the same pairs. Reverse and side P95 columns average the run percentiles. `policy_changes` counts lane changes in direction across all runs in a row. Time units differ between simulators. Do not add rows, since several comparisons reuse the same trips. Policy names are defined under each experiment below.

The [independent signal check](model/check_signals.py) uses the raw trip rows alone. It recomputes the means, reconstructs the savings and enumerates all 3,125 possible draws of five launches with replacement. The printed ranges can be compared with the 10,000 random draws in the report. Both use the same five launch blocks, so this is a numerical check only.

## Verify without installing a simulator

Use Python 3.10 or later in the project root or the extracted evidence folder. Run `python -BS study/verify.py` for a read-only audit. It verifies every packaged file against the manifest, runs the fault tests, rebuilds the scheduled trips and compares the results with the published JSON. The individual checks below also use only the standard library.

```powershell
python study/model/test_integrity.py
python study/model/game_audit.py
python study/model/check_inputs.py
python study/model/scores.py
```

The third command regenerates the exact request XML in memory and checks its SHA-256 against all 2,608 SUMO result rows, including the original 180-run pilot. It also checks the [97 repeat signatures](results/repeat-checks.csv) against their source rows. Each signature covers every field, including the route digest. The last command regenerates summaries and the JSON used for the report. These commands never start a game or contact a server.

To check page one, use [lights-launches.csv](results/lights-launches.csv) for the main comparison. Select the five rows with `peak=108`. Sum `aware_total` and divide by the sum of `fixed_total`. Subtract the ratio from one and multiply by 100 for the percent saved. Repeat with `aware_road` and `fixed_road` for time after spawn. The `wait` and `road` fields add up to the total. [Load totals](results/load-launches.csv) use the same units. The other rows in the first file check balanced demand.

The original isolated-track test uses [game-summary.csv](results/game-summary.csv). Compare the `aware` and `fixed` rows for `on_time` and `late` only. Add each policy's total frames, then divide by its total trip count.

- The 40 high-pressure pairs each contain the same 208 requests per policy. There are 8,320 trips per policy in the primary comparison. It excludes balanced traffic, entry caps and all development data.
- We chose the baseline on [three development seeds](data/game/develop01/). Across both peak schedules, permanent 2/2 averaged 661.51 frames, 3/1 averaged 1,264.05 and 1/3 averaged 1,467.65. The asymmetric layouts lost time when the peak reversed. The separate one-peak experiments use 2/2 as their reference. They cannot establish the best permanent layout for a one-way peak.
- P95 is the observation at rank ceiling(0.95 × count) after sorting from shortest to longest. The main game P95 pools 960 lighter-side trips per policy during peak windows. The P95 of a single 12-car window is its maximum. The pooled test passed the 10% target, while 21 of the 80 individual maxima exceeded it. The game tunnel replay checks both directions separately, 240 samples. The public SUMO replay counts site-hours with a rise over 10% in either direction, 120 samples in November. Regional P95 values average the 20 run-specific percentiles.
- The paired percentile bootstrap resamples whole launches in the main game test, seeds in the junction test and dates in count replays. It uses 10,000 draws with seed 20261213. Five main launches limit precision. A trip is never treated as an independent repeat. The two spacing checks share a launch within each setting and have no bootstrap interval.
- The project targets were at least 10% less time in strong peaks with a positive lower interval bound, at most 2% loss in balance, at most 10% more counterflow or side-road P95 and complete accounting. They are design targets. A comparison with a timetable is a separate test.

## Reading the evidence

| Location | What it contains |
| --- | --- |
| [Game data](data/game/) | Trips, decisions, switches and short run records. `develop01` has three development seeds. `main1` to `main5` are the primary trials. `profile1` to `profile3` use scaled November counts. `gap12` and `gap27` change the entrance gap. |
| [Spacing checks](results/native-summary.csv) | Five `short` batches at six units with three pressure levels and the same scaled counts. [Calibration](data/calibration/space0/) and [excluded trials](data/rejected/) stay out of the estimates. |
| [Shared exits](data/merge/) | Connected game-road ledgers and a [summary by policy and demand](results/merge-summary.csv). [Development records](data/diagnostics/) show incomplete runs and alternative exit layouts. |
| [Fixed signals](data/lights/) | The engineering run `lamp`, [108/12 and balanced comparisons](results/lights-summary.csv) and [separate 72/12 and 144/12 checks](results/load-summary.csv). There is a record for every trip, decision, change, spacing check total and signal program. |
| [Census](data/city/) | Original city totals and the selected junction's vehicle observations, lane map and source digest. The full-city 1,156,526-row trace was reduced to these fields to keep the archive small. |
| [Longer observation](data/watch/) | A new unmodified run at the same junction. [Linked movements](results/watch-transitions.csv) use adjacent samples and matching game identifiers. |
| [Runtime review](results/engine-checks.csv) | Game version, TM:PE version, prefab warnings and error counts on either side of Unity's shutdown marker. Unity logs with local paths and game files are excluded. |
| [Game inputs](results/profile-map.csv) | Source and scaled totals by tunnel, date and direction. [Profile results](results/profile-summary.csv) use the same seed keys. |
| [Junction results](results/region.csv) | One row per seed, scene and policy with route totals for A, R (reverse) and C. Separate [signal tuning](results/signal-train.csv) and [evaluation](results/signal-eval.csv) use fresh seeds. |
| [Junction trip records](data/junction/) | All 520 junction and signal runs repeated. The 677,280 trip records include the scheduled request, actual entry and arrival, in seconds. The first letter of each vehicle ID identifies the approach. |
| [Public input fingerprints](results/source-checks.csv) | Dataset IDs, byte counts, rows and SHA-256 values of two downloads of each source extract. |
| [October](results/replay.csv) · [November](results/november.csv) · [10-minute](results/ten.csv) · [15-minute](results/quarter.csv) | Run totals, paired request digests, P95, entry wait and transition times. November has three replays of the same crossings. Count actual volume only once. |
| [Light-traffic reference](results/sparse-trips.csv) | A separate set of 2,400 noninteracting trips over 20 runs on the same generic SUMO road. |
| [Speed reference](data/speeds.csv) | Two published estimates for inbound weekday mornings. They are an external check on scale, never a model input. |

### Game measurements

The installed game was Cities: Skylines 1.21.2-f5, Steam build 25432556, with TM:PE 11.9.4.1 and Mass Transit. The plugin reads simulation state directly. It loads the built-in **Fix the Traffic** scenario as a new unsaved game on each launch. The old scenario logged missing prefab warnings, including two highway assets. Those warnings limit the city observation. The test roads use HighwayRamp and Sedan with PassengerCarAI, both checked on load. Some sessions logged TM:PE simulation or path errors after Unity began quitting. No counted session logged either error category before that marker.

The original roads were observed only. In a separate census following an exploratory selection, one of the five arms of node 12489 was segment 103. The sample covers frames 1,032 to 4,096 every eight frames, including zeros. We assign a vehicle to its current path segment and lane. This may differ from the exact position near a junction. Near-stationary means rounded game velocity magnitude × 100 below 10. A snapshot is an occupancy estimate. It cannot identify unconstrained demand, a queue's exact length or its cause.

All five arms had two lanes each way. At least three approaches had a near-stationary vehicle in 347 of 384 snapshots. Exactly two, three, four and five approaches showed this condition in 37, 229, 115 and 3 snapshots. The original city averaged 2,287.25 active cars. A current road and lane could be assigned to 99.14% across the observation period. These adjacent samples are correlated.

#### Why road 103 needs a signal check

A separate read-only launch followed the same five arms with the same lane map. [Watch.cs](game/Watch.cs) sampled the native traffic light states and vehicles at eight-frame intervals. We kept one boundary sample at frame 4,096 and scored the next 2,048. We could assign paths for 99.45% of the car observations across the city. The five arms provided 57,863 vehicle observations, including repeats. A linked movement requires the same ID and unchanged source and destination values, an inbound path in one sample and an outbound path in the next. Position on the path can move ahead of the car. IDs may be reused and endpoint fields may be zero. Counts below omit ambiguous movements.

Of 303 linked movements, 293 kept the same path ID. All 44 movements from road 103 had an unchanged path ID and 30 had both endpoint fields present. Of these 44, 42 went to road 15853 and two to road 10430. The other approaches contributed 156 more movements to 15853. Near-stationary cars appeared on inbound road 103 in 1,837 samples. Both inbound lanes had such cars at once in 251 samples. The outbound part of road 15853 and inbound 103 had them simultaneously in 750. We never assume that a lane with no observed stops can take another flow.

| Relative frames | Samples | Road 103 with a near stop | Both inbound lanes | 103 to any exit | 103 to 15853 | Both roads with near stops |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4,104–8,192 | 512 | 510 | 0 | 1 | 1 | 286 |
| 8,200–12,288 | 512 | 507 | 0 | 0 | 0 | 47 |
| 12,296–16,384 | 512 | 427 | 20 | 23 | 22 | 328 |
| 16,392–20,480 | 512 | 393 | 231 | 20 | 19 | 89 |

On road 103, 1,529 of 1,536 red samples and none of 128 green samples had at least one near stop. The other 384 signal samples were transitions. All green readings fell in the later half. This association does not isolate a signal effect. Inspect signal service, turn permissions and the receiving road before considering another inbound lane here. There was no intervention in the original network.

#### Separate tracks

Four disconnected, parallel one-way tracks per test case provide four physical channels. Cars never change tracks in motion. The two inner tracks can change direction by reversing the same three segment IDs. No vehicle follows a route on the new side until the old side is clear. The controller stops admission, waits for the last vehicle to exit, inverts the segments, waits 64 empty frames and reads back the direction and centerline. The 150-unit finish line sets the trip time. At or beyond 165 units the open boundary retires each completed vehicle. Earlier removal fails the batch. There are no city junctions, merges or uncontrolled users on these tracks.

- `trips.csv` gives relative simulation frames for request, admission, physical spawn, finish and retirement. `end_cm` stores a game distance multiplied by 100. `segment` identifies the middle road segment. Channels 1 and 5 use the same strip in opposite directions, as do 2 and 4. Channels 0 and 3 are permanent. Simulation frames have no field-time calibration.
- `decisions.csv` gives past 512-frame counts, queues before that tick's admissions, configured meter interval, current allocation, proposal and target. `switches.csv` records closure, empty and reopen frames and the same three segment IDs. Decisions are checked every 256 frames. The two directions always retain at least one lane.
- The main test admits a new car when the previous car is 22 units ahead. Each direction gets one background request per 256 frames. Two 3,072-frame peaks start at 1,280 and 5,888. Extra trips give 72 versus 12 requests per peak, then the reverse. Late peaks start 1,024 frames later. Balanced peaks give 42 versus 42. The separate cap enforces a 64-frame minimum between admissions per direction, a known constraint rather than a measured junction.
- `fixed` keeps 2/2. `clock` follows the original peak windows. `live` requires two matching readings of at least nine requests versus at most four. `aware` can lend at eight versus at most three with at least a threefold imbalance and no opposite queue. It holds while the heavy side has a queue or at least six recent calls, unless the other side exceeds four. Both demand rules stay at 2/2 with the cap.
- Each primary launch runs four seeds with every condition and policy on physically separate tracks. Policy placement rotates with the seed. The requests match exactly, but the game's internal update order can vary. The independent checker verifies the request schedules, decision inputs, first valid switching instant, lane reuse, clearance and both detectors. The transfer and gap tests use the same engine with an external request reader.

#### Why the release distance matters

At 22 units the gate creates a large queue. Waiting **before** release accounts for nearly all the observed reduction. The `wait` figure ends at route submission. `before_spawn` also includes path and spawn delay. Both are included in total time. An entry gap is a requirement on the preceding car's progress, not a constant headway on the road.

Zero imposed spacing and a one-car-length release rule each failed the geometry check. In both trials, some centers were only 4.00 units apart for a 4.35-unit model. A separate eight-distance test selected six units based only on minimum spacing. The minimum in those eight fixtures at six units was 7.50. Follow-ups recorded the minimum each case attained and the number of adjacent pairs checked across all simulation frames. The ledger independently rebuilds those pair counts from spawn and retirement. This checks separation on the straight test lanes. It does not validate the game's collision model or physical road safety.

The follow-ups reuse all original releases. For each stronger peak we add 36 more heavy-side requests per step from 72 to 108 to 144. The opposite side stays at 12. These tests and the original 22-unit runs use five launches each. The earlier 12- and 27-unit checks used one launch each. The November game sample with the short gap uses the same five launches as the pressure tests. The 22-unit November game estimate uses three launches and is resampled by date.

All 86,472 follow-up trips finished. The minimum separation was 7.50 across 20,120,664 adjacent-pair observations. The table uses six units of entrance spacing and includes the wait for admission. P95 here is the pooled time on the lighter side of the two peaks.

| Peak counts | Requests per policy | Fixed mean | Queue mean | Time saved, 95% interval | Lighter-side P95, fixed to queue |
| --- | ---: | ---: | ---: | ---: | ---: |
| 72 / 12 | 8,320 | 351.99 | 342.98 | 2.56% (2.30% to 2.82%) | 351 to 351 |
| 108 / 12 | 11,200 | 425.79 | 354.84 | 16.66% (15.65% to 17.65%) | 351 to 351 |
| 144 / 12 | 14,080 | 783.28 | 397.16 | 49.30% (48.59% to 49.89%) | 351 to 352 |

At 144 / 12, mean time after physical spawn changed from 334.15 to 333.61 frames. The queue outside the game road accounts for nearly all of the reduction. In the separate scaled November schedule at six units, mean time went from 348.43 to 348.72 frames. Estimated time saved was −0.08% (−0.29% to 0.11%). Of the 240 direction-hours, P95 increased by over 10% in 40.

### Two shared highways in Cities: Skylines

The [connected experiment](game/connected/Merge.cs) uses a single inward peak. A side road and the first permanent approach join the first highway. The other permanent approach and the reversible lane join the second highway. Both highways always have three lanes. Each pair of approaches targets the two outer lanes. This avoids forcing merging vehicles onto a single lane. The game chooses paths and drives each car. These routes were assigned in a separate test area. There is no claim about natural route choice in the original city.

- The main road has two lanes in each direction before the peak. Only an inward loan is available. The controller reverses three segments in place and leaves the connector to the highway unchanged. When returning the lane, it waits for all users of that lane to pass the far exit. The same six-unit release rule applies to fixed, timed and queue control. The dispatcher favors an available approach with fewer active users of its exit, counting side traffic. Then it prefers the less occupied approach and the one with fewer previous releases.
- Each direction and the side road receive one background trip per 256 frames. The peak covers frames 1,280 to 4,351, within a 6,400-frame request window. Peak counts in the report exclude the background outside that window. Mean time includes every request through the last arrival. Twenty demand seeds are grouped in five launches. Policy positions rotate. Request times match within each comparison.
- A trip must pass the correct approach and, for main and side-road traffic, the correct receiving segment. The path observation records `arm`, `exit`, `exit_lane` and `destination_lane`. The two longitudinal thresholds for finish and retirement are 390 and 405 units for through traffic, 135 and 150 for reverse traffic. The X coordinate measures progress along the main axis. The feeder curves can add distance. The checker recomputes which earlier cars were still present at admission and checks the preceding car's recorded progress (`ahead_cm`, −1 if none). Distances use game units multiplied by 100.
- The plugin checks all simultaneous vehicle pairs within each network using 3D center distances, including on the shared roads. The [auditor](model/merge.py) rebuilds the number of comparisons from spawn and retirement frames, checks road IDs, demands, decisions, closure and clearance. The archive contains distances at release, case minima and violation counts. It does not contain every game position.

**Geometry checks.** A lost car and one incorrect position reference invalidated early probes. One-lane exits produced sub-length distances between cars from different approaches. A large spacing rule prevented conflicts but left the borrowed lane unused in the heavy queue case. A wider exit alone did not solve the issue. Matching each approach to the appropriate side of the receiving road did. The [design record](design.md) lists the order of changes. The diagnostic labels 581–588 all reuse the same demand, distinct from seeds 601–620. The current runner includes the fixed position check. It does not recreate the earlier error.

**Results.** All 48,240 trips finished in 240 cases. All 38,280 through trips used their assigned receiving lane. Across 280 changes and 378,915,139 pair checks the smallest recorded separation was 6.47 units. The table includes waiting to spawn. Counts show peak demand on the main, reverse and side roads. Each mean covers all three flows for the whole run. Intervals resample the five launches.

| Peak counts | Fixed 2/2 | Timed | Queue rule | Time saved vs 2/2 | 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| 144 / 12 / 12 | 987.6 | 641.5 | 661.7 | 33.00% | 31.95% to 33.75% |
| 144 / 12 / 60 | 989.3 | 714.4 | 731.8 | 26.02% | 25.03% to 26.72% |
| 78 / 78 / 12 | 517.8 | 777.5 | 518.7 | −0.16% | −0.25% to −0.06% |
| 72 / 12 / 12 | 596.4 | 593.6 | 593.8 | 0.43% | 0.27% to 0.65% |

In row one, the queue rule beat fixed lanes and lost to the timetable in every pair. Waiting before physical entry fell from 388.2 to 57.6 frames. Travel after entry rose from 599.5 to 604.1. Mean run-specific P95 went from 319.1 to 319.4 on the reverse road and from 692.1 to 688.8 on the side road. Neither P95 rose by more than 10% in any of the 80 queue comparisons. With balanced flow, the queue rule kept 2/2. Timed control increased the reverse P95 by more than 10% in all 20 balanced pairs.

### Fixed traffic lights in the game

The [signal experiment](game/connected/Signals.cs) reuses both highways and the six-unit gap. We changed only generated junctions. Both permanent approaches and the borrowed lane share the same green interval, frames 0–143 in every 256-frame cycle. The side movement has green on frames 152–247. There are eight all-red frames between phases. The second junction also holds main traffic during the side phase. The outbound roads bypass the signals. The same phases apply under all lane policies. These are artificial test settings.

For the 108/12 trial, each of the three movements receives one background request per 256 frames for 11,264 frames. A 3,072-frame morning peak adds 96 main trips. A second peak adds 96 reverse trips. The baseline schedule starts these peaks at 1,280 and 5,888. The shifted condition delays both by 1,024 frames. Each of the two balanced peaks adds 48 trips per direction. With background traffic, every case has 324 trips from all three approaches. The 20 seeds 801–820 were run in five groups of four. The engineering probe on seed 781 demonstrated that vehicles came to a stop under red and was excluded from all estimates.

The queue rule checks requests and queues every 256 frames. It can lend one lane inward after at least eight requests in the preceding 512 frames, at most three in reverse, an imbalance of at least three to one and no reverse queue. It holds the lane if there are at most four recent reverse requests and either six recent main requests or an existing main queue. The timetable lends during the original morning window. Both start in 2/2 and return to it. The permanent 3/1 comparison starts with three lanes inward. These tests do not permit 1/3. No future request list is available to either reactive rule. Admission remains subject to the same spacing constraint and choice of approach.

The [auditor](model/lights.py) reconstructs the two demand schedules, including the background, from the seed. The 72 and 144 tests reuse the same first 60 or 96 directional requests. They respectively remove or add 36 trips in each peak. The extra draws use a distinct random stream, with the same 1,024-frame offset in the delayed case. These follow-ups compare 2/2, the timetable and the unchanged queue rule. Separate launches and the same demand seeds make this a sensitivity analysis. The two schedules are combined by summing trip times before taking ratios. Balanced cases are separate.

Each game launch records both signal state buffers at every update. The controller writes them on all four inbound approaches, then reads them back. A mismatch at that point aborts the run. The game can also change a state between updates. The `prior_changed` field counts approach updates at which either buffer differed from the previous command before the new command was written. It counts one observation per approach, not one per buffer. `lost_flag` tracks loss of the traffic light flag. We allowed at most one prior change per approach per native 256-frame group on average. This procedure checks the requested phases and the response to them. It cannot establish the light seen by each driver at every instant.

The `crossing` field records the first observation at 242 units of longitudinal progress. `held` counts frames with game speed under 0.1 between 20 units of progress and that line. `held_red` counts those frames during the preceding red command. `first_hold` and `last_hold` bound them. The outbound lanes bypass the lights. Time on the road is finish minus physical spawn, including every stop. The P95s in the report use the full request-to-finish time for each direction, calculated separately within each case and then averaged. A paired comparison exceeds the 10% limit when either reverse or side-road P95 exceeds 110% of its 2/2 value.

#### Main signal results

At 108/12, all 77,760 scheduled trips including the balanced tests finished. We checked 200 changes. Of 44,160 journeys through the junctions, none used a different receiving lane from the assigned one. The minimum center distance was 5.12 units across 443,323,660 simultaneous vehicle-pair observations. All 26,256,000 buffer readbacks matched the commands immediately after writing them. The game had changed at least one buffer at 21,450 of 13,127,040 approach checks before the next update (0.16%). No traffic light flag disappeared.

All 40 queue runs at 108/12 recorded three stages of use on the same reversible approach. Across these runs, 160 trips used the lane outbound before the loan, 1,204 inbound during it and 2,384 outbound after its return. Of 80 closures, 74 had to wait for the lane to drain. The auditor matches the middle segment with the observed approach, cross-checks all three segment IDs across switches and counts actual trips in the [run table](results/lights-summary.csv). The fields are `out_before`, `use`, `out_after`, `reused` and `drain_needed`. The first and last periods end at the first closure and start at the last reopening. They exclude intermediate returns if the policy switches more than twice.

Mean total time went from 643.01 to 598.07 frames. Of the 44.95 frames saved per trip, 83.6% came before spawn. The remaining 7.36 frames came after entry. In the five launches the total fell by 5.54% to 9.78% and on-road time fell by 0.76% to 1.60%. Relative to the timetable, the queue rule saved 0.12% overall (95% interval −0.49% to 0.57%). It lost 0.54% on time and saved 0.77% with a late peak. The fixed 3/1 layout gave the reverse direction only one lane during the second peak. Its reverse P95 averaged 3,171.9 frames, compared with 541.9 for 2/2.

The queue rule kept 2/2 in all 20 balanced runs. Although both policies used the same allocation, time under the queue rule was 0.18% longer (95% interval for time saved −0.59% to 0.22%). On-road time rose 0.16%. This gives a sense of the variation from placement and game order. The 108/12 total effect missed the 10% target, with no reverse or side-road P95 increase above 10% in the 40 matched comparisons. These results do not justify preferring a more complex controller to a reliable timetable for predictable peaks.

#### Demand sensitivity under the same lights

These [five additional launches](results/load-launches.csv) reused the main demand seeds. We checked 72/12 and 144/12 separately. The middle row is the original test. Mean times are in frames per trip. The last column counts on-road wins over fixed 2/2. The intervals are paired 95% bootstrap intervals by launch.

| Peak | Fixed 2/2 | Timed | Queue | Total saved vs 2/2 | After entry vs 2/2 | Faster after entry |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 72/12 | 572.56 | 565.60 | 566.11 | 1.13% (0.88% to 1.35%) | 0.39% (0.20% to 0.54%) | 27/40 |
| 108/12 | 643.01 | 598.77 | 598.07 | 6.99% (5.76% to 8.49%) | 1.33% (1.03% to 1.54%) | 36/40 |
| 144/12 | 958.79 | 781.10 | 782.35 | 18.40% (17.54% to 19.13%) | 0.87% (0.21% to 1.47%) | 28/40 |

At 144/12, 97.3% of the saving came before physical entry. The estimated on-road benefit was much smaller than the total. The queue rule beat 2/2 on total time in 40 of 40 heavy pairs and 38 of 40 light pairs. Neither side nor reverse P95 rose more than 10% in any of these 80 comparisons. At 72/12 there were 84 changes under the queue rule, compared with 80 on the timetable. In 2 runs the queue rule switched more than twice. The small gain at low load makes these extra changes hard to justify.

All 77,760 additional trips finished. The checks covered 324 reversals and 44,160 arrivals at the two receiving roads. Every arrival used its assigned lane. Minimum center distance was 5.12 units over 481,026,207 paired vehicle observations. All 23,259,264 immediate signal readbacks matched. Before rewriting, 18,857 of 11,628,672 approach checks differed from the last command (0.16%). No traffic light flag disappeared.

### Junction measurements

[The SUMO network](model/network/) feeds A and C through J into B and its exit. Reverse traffic R approaches J from the east and travels out on A. Only the inward loan on A is tested. C has an inbound movement only. The third outbound path on A is deliberately inactive, which explains the unused connection warning from netconvert. This is a separate synthetic experiment with no conversion to game units.

A single 15-minute peak has 750 main, 125 opposite and 60 side-road trips. The side-road surge raises the last count to 150. The balanced case splits main traffic 438 to 437. The restricted exit lowers its limit from 15 to 4 m/s. All policies retain the same signal. Each 60-second cycle gives A and R 38 seconds of green and C 14 seconds. Yellow and all-red periods use the rest. Departures last 1,560 s with a common drain allowance of 1,620 s.

Every minute the local rule considers the last two minutes of A and R requests. It enters at 80 or more versus 26 or fewer and holds at 60 or more versus 32 or fewer. The regional rule also checks the last minute of actual vehicle speeds on the exit and occupancy on B. It vetoes a loan if readings are missing, mean exit speed is below 8 m/s, occupancy reaches 36 vehicles or occupancy reaches 30 and at least 18 C requests arrived in two minutes. The regional rule does not read the scenario name. No independent study here identifies the marginal contribution of each sensor.

With an open exit, regional control saved 22.77 s per trip. Time before entry fell from 1.92 to 0.07 s. Time after entry fell from 100.16 to 79.24 s, a reduction of 20.89% (95% interval 19.72% to 22.00%). When the exit was slow, local control reduced entry wait by 44.88 s but time after entry grew from 226.94 to 272.03 s. Counting both parts avoids mistaking a queue that moved for a queue that disappeared.

Closing a lane blocks new entries upstream. Cars already in that group keep permission to leave via a temporary vehicle class with the same motion parameters. The approach, junction connector and reversible path must all clear before reopening. Both directions are checked every half-second. `b_busy_s` measures seconds with at least 30 vehicles on B. Stopped-vehicle seconds sum the per-step count times 0.5 s. The live controller cannot see future release times.

The separate [signal comparison](model/signal_check.py) tested eight green splits with the busy side road. It chose the fastest admissible setting per policy on seeds 381–385. The table below uses only seeds 401–420. The cycle was always 60 s. At 16 s of side green, reversing a lane cut mean time by 22.8% (paired 95% interval 21.8% to 23.8%). Comparing each policy at its selected setting gave 28.4% (27.0% to 29.5%). The latter includes a signal change. At a fixed green time, both policies give almost identical side-road P95.

| C green | Mean fixed | Mean regional | C P95 fixed | C P95 regional | Reverse P95 fixed | Reverse P95 regional |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 14 s | 141.01 s | 120.57 s | 647.6 s | 647.6 s | 86.3 s | 87.0 s |
| 16 s | 138.37 s | 106.86 s | 438.8 s | 438.9 s | 88.4 s | 89.0 s |
| 20 s | 169.99 s | 99.11 s | 190.5 s | 190.6 s | 92.6 s | 93.1 s |

### Public sources and limits

The public replay uses separate, minute-based rules. The timetable uses the September mean for that site, hour and day type (weekday or weekend). It lends a lane when hourly volume is at least 2,700 one way and at most 1,350 the other. The live rule uses these thresholds twice on successive five-minute windows and holds at 2,300 or more versus 1,500 or fewer. The guard requires a stronger imbalance, at least 3,150 versus at most 1,080 in both windows, and at least six requests waiting. It gives the lane back when the high flow drops below 2,600, the low flow exceeds 1,200 or three requests are waiting in the other direction. It can lend only once per hour. All rates are hourly equivalents. These thresholds were selected for the study and are not operating recommendations.

[MTA Bridges and Tunnels Hourly Crossings](https://data.ny.gov/Transportation/MTA-Bridges-and-Tunnels-Hourly-Crossings-Beginning/ebfx-2m7v) supplies facilities 27 and 28. The study sums all classes and payment methods. The agency date and hour define the windows. Inbound means toward Manhattan. September averages are separate for weekdays and weekends. Missing rows at facility 28 on September 28, hours 08–12 in both directions, were excluded without imputation. Separate aggregate queries reconcile 524,516 October crossings from 2,539 source records and 481,536 November crossings from 2,315. Each month uses 08–09 and 17–18 local time every day.

[MTA's operating description, p. 4](https://www.mta.info/document/138551#page=8) reports three inbound lanes in the morning at Queens Midtown and three lanes in the peak direction during commutes at Hugh L. Carey. No lane logs for individual hours were assumed. Observed traffic reflects existing operations and possible capacity limits. Imposing it on a fixed 2/2 model cannot identify actual savings at the tunnels.

[MTA Congestion Relief Zone entries](https://data.ny.gov/Transportation/MTA-Congestion-Relief-Zone-Vehicle-Entries-Beginni/t6yz-b64h) provide a second timing series for the same November windows. We sum all classes, including entries remaining on excluded roads. There were 269,982 zone observations versus 275,001 inbound toll crossings. The median absolute difference per hour was 1.60% and the maximum was 5.06%. For each of 120 site-hours use only the proportions across six 10-minute bins. Allocate the original toll count by largest remainder, randomize arrivals inside each bin and keep the earlier outbound schedule. This model puts the live saving at 0.94% (95% interval 0.58% to 1.33%). No individual travel time comes from either agency.

[NYC DOT Automated Traffic Volume Counts](https://data.cityofnewyork.us/Transportation/Automated-Traffic-Volume-Counts/7ym2-wayt/data) supplies sample request 38963 on the Brooklyn–Queens Expressway near Joralemon Street. Northbound segment 142655 and southbound 142657 are adjacent. The two directions each have 864 quarter-hour bins. The excluded day has 26 zero values in one direction, with unknown cause. The eight complete test days contribute 403,411 crossings at 06–10 and 15–19. Arrival times are random within measured bins. Separately, the same hour totals are spread over whole hours. Each four-hour window starts empty. These are selected high-volume examples and have no citywide sampling claim.

The public SUMO replays use [the existing 600 m network](../docs/evidence/sumo-pilot/road.edg.xml) without intersections, scale changes or lane changes. Each crossing generates one passenger-car request. Vehicle mix, routes, signal timing and measured speeds at the original sites are unknown. The clock applies September day-type averages of at least 2,700/h versus at most 1,350/h. The live rule applies these thresholds twice to overlapping five-minute counts, then keeps a loan down to 2,300/h versus up to 1,500/h. The stricter rule is specified in [the design record](design.md). It allows one loan per replay window. The pulse test assigns 62.5% probability to the middle half-hour. It is a sensitivity assumption.

SUMO uses [overlapping reversible lanes](https://sumo.dlr.de/docs/Simulation/Rerouter.html#reversible_lanes), a half-second step, empty clearance of at least five seconds and disabled teleports. Each run checks the event clock against [TripInfo](https://sumo.dlr.de/docs/Simulation/Output/TripInfo.html) for every trip. The exported summaries include a digest of the shared vehicle input. Per-trip SUMO XML is temporary. Individual timing records are included for the synthetic junction runs and the sparse reference. The full-volume public replays retain aggregate results, paired request fingerprints and reproducible scripts.

The native game replay separately rounds each November direction-hour total divided by 50. It uses uniform request times for two short blocks per site-day. It neither reconstructs the tunnel nor converts frames to seconds. The native and SUMO rules use different clocks and thresholds. Their percentages must stay separate.

For scale, on the 600 m road a single car every 60 s averaged 40.855 s. Every car left before the next request. The reference has the same speed, vehicle and time-step settings as the public replays. The November fixed-lane mean with uniform requests was 41.692 s. With 10-minute inbound weights it was 41.655 s. Live control reduced the latter to 41.265 s. The light-traffic figure is a comparison point, not a bound.

For the 10-minute replay, the live rule improved 44 of 120 site-hours, tied in 66 and lost in 10. Grouping by the pre-existing September timetable helps explain that average. The groups below are descriptive and were examined after the run. No rule was tuned on these groups.

| September timetable | November site-hours | Trips per policy | Live saving | Timed saving | Live P95 rises over 10% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Three lanes inbound | 40 | 166,410 | 2.60% | 2.97% | 6 |
| Two lanes each way | 60 | 235,191 | 0.00% | 0.00% | 0 |
| Three lanes outbound | 20 | 79,935 | 0.13% | −1.16% | 3 |

#### How far is the model from measured speeds?

MTA Bridges & Tunnels reports HERE probe speeds for inbound weekday mornings, 6–10 am, January–October 2025. They were 18.6 mph at Queens Midtown and 23.8 mph at Hugh L. Carey. See the [first evaluation report](https://www.mta.info/document/195631), [Table 2-5, printed page 23](https://www.railwayage.com/wp-content/uploads/2026/01/CBDTP_evaluationreport_FIN_v1-1_123125.pdf#page=31). We transcribed the two values from the text of the mirrored report. They are separate from the six downloaded count extracts. Automated requests for the PDF itself were blocked. No local copy of that document is included.

For scale, select the 23 October weekdays at 8–9 am in the timetable simulation. All had a third inbound lane scheduled. The inbound totals were 77,553 and 72,052 trips. Divide 600 m by the trip-weighted mean time, including entry wait, then convert to mph. The nominal speeds are 32.7 mph at both sites. We used the rounded direction means in the results. The real links, time spans and speed definitions differ. The simulation is much closer to free flow. This check gives no estimate of the impact of a lane or a toll in New York.

## Reproduction

The frozen data require no network access. [Get-Counts.ps1](data/Get-Counts.ps1) retrieves a new comparison copy from each publisher. Run all examples from the package root and choose fresh output folders for repeated experiments.

```powershell
./study/data/Get-Counts.ps1 -Out build/fresh-counts
python -BS study/model/check_inputs.py --compare-sources build/fresh-counts
python -m pip install -r docs/evidence/sumo-pilot/requirements.txt
New-Item -ItemType Directory -Path build/repeat
python study/model/field_replay.py build/repeat/oct.csv --workers 3
python study/model/field_replay.py build/repeat/nov.csv --month 11 --workers 3
python study/model/field_replay.py build/repeat/ten.csv --month 11 --inbound-ten --workers 3
python study/model/quarter_hour.py build/repeat/dot.csv --workers 3
python study/model/region.py build/repeat/region.csv --workers 3
python study/model/signal_check.py build/repeat --workers 3
python study/model/repeat.py build/repeat/repeat-checks.csv
python study/model/junction_ledger.py --run build/repeat/junction --workers 3
python study/model/reference.py --run build/repeat/sparse-trips.csv
```

Use the virtual environment's Python and put its SUMO binaries on PATH. The study used Python 3.10 and [Eclipse SUMO 1.29.0](https://github.com/eclipse-sumo/sumo) (EPL-2.0). The controller calls [libsumo](https://sumo.dlr.de/docs/Libsumo.html) in the worker process to avoid socket traffic. It reuses the pilot's network, route model and event accounting. The sample repeat check covers 18 pilot rows and 79 new rows across all eight files. The complete junction rerun overlaps this sample. Its 520 runs reproduced every exported field. The offline check rebuilds the scheduled requests and computes route totals, entry waits and P95 from all 677,280 records.

### Optional native runs on Windows

A licensed Cities: Skylines 1 installation with Mass Transit, Steam running, the indicated game version, the installed [TM:PE](https://github.com/CitiesSkylinesMods/TMPE) (MIT) configuration, PowerShell 7.4+ and the .NET Framework compiler were used. The study plugin handles the reversals. These commands launch and later close their own game process. Run them only in a separate working copy with no game already open. Pass `-Game` for a different installation root. Do not run multiple launches concurrently.

```powershell
./study/game/Start-Study.ps1 -Run census03 -Mode census
# After the first census exits, take a longer passive sample.
./study/game/Start-Study.ps1 -Run watch -Mode watch
# Once that session exits, start the comparison of permanent splits.
./study/game/Start-Study.ps1 -Run develop01 -Mode trial -Seed -1
# After development exits, the batch runner waits for each game to close.
./study/game/Invoke-Batches.ps1
python study/model/plans.py build/study/plans profile1 profile2 profile3 gap12 gap27
./study/game/Invoke-Transfer.ps1
python study/model/plans.py build/study/plans space0 short1 short2 short3 short4 short5
# Wait for the calibration game to exit before running the five follow-ups.
./study/game/Start-Study.ps1 -Run space0 -Mode trial -Seed 120 -InputPlan build/study/plans/space0.csv
./study/game/Invoke-Transfer.ps1 -Names short1,short2,short3,short4,short5
python study/model/merge.py --plans build/study/merge-plans
./study/game/Invoke-Merges.ps1 -Names probe
python study/model/merge.py --probe build/study/probe
./study/game/Invoke-Merges.ps1
python study/model/lights.py --plans build/study/light-plans
./study/game/Invoke-Merges.ps1 -Lights -Names lamp
python study/model/lights.py --probe build/study/lamp
./study/game/Invoke-Merges.ps1 -Lights
python study/model/lights.py --load-plans build/study/light-plans
./study/game/Invoke-Merges.ps1 -Lights -Names load1,load2,load3,load4,load5
python study/model/engine_checks.py --connected --lights --loads --watch --skip-rejected --out build/study/rerun-logs.csv
./study/game/Remove-Study.ps1
```

Each launch writes under `build/study/<name>`. To abort one run, create an empty `stop.txt` there. The local study mod activates only for a launch with a study output path and an armed file. The removal script checks its marker and compiled hash. It leaves unknown folders alone. No game DLL or workshop content is redistributed. Regeneration may vary with updates, pathfinding and execution order. The published scores use the frozen archive. The follow-up plans intentionally use its recorded six-unit setting.

The report renderer uses Python 3.12, ReportLab 4.4.9, Georgia, Segoe UI and Consolas on Windows. Set `TIDAL_FONTS` to a folder with licensed copies if necessary. Rebuild with `python study/report/render.py` after scoring. The PDF embeds font subsets. All plotted values come from local data. Run `python study/report/check.py` with pypdf 6.21.4 to check the pages, key values and citation targets. Run `python study/package.py` to build the evidence ZIP from a project checkout.

## Exclusions

Exploratory road setup, a mispositioned first car and runs with early disappearance or a blocked terminal were discarded before final trials. The open exit was adopted to separate finished trips from dead-end parking. SUMO development runs exposed a blocked internal link, a conflicting connector and stale lane choices. The fixes preserve the drain path, gate the full group and refresh each new vehicle's route choice for every policy. Incomplete outputs are excluded. Calibration runs and post-shutdown messages are separate from efficacy estimates.
