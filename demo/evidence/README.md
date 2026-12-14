# Tidal Show | In-game measurements

[Player guide](../README.md) · [One-page results](../../output/pdf/Tidal-Show-Results.pdf) · [Checks](checks.json) · [Frame index](frames.csv)

Cities: Skylines 1.21.2-f5 on Windows, Mass Transit, TM:PE 11.9.4.1 loaded. The mod made two isolated test roads in a fresh **Fix the Traffic** scenario. Real game vehicles followed assigned paths. Demand was synthetic. The control loop read game data only.

## Results from 14 December 2026

The first two rows match the film. The third is the no-switch control. These are the three comparisons in the report. The other rows check repeatability on the same demand schedules. The seven pairs contain **2,696 completed trips** and **12 changes of direction**, including returns. Repeated requests are not independent traffic samples.

| Source | Profile | Trips per road | Mean frames, fixed / tidal | Peak waiting, fixed / tidal | Reduction |
| --- | --- | ---: | ---: | ---: | ---: |
| [Film, round 1](recorded/result.csv) | Morning | 200 | 570.8 / 429.5 | 29 / 17 | 24.76% |
| [Film, round 2](evening/result.csv) | Evening | 200 | 595.2 / 431.4 | 31 / 17 | 27.52% |
| [Menu test, round 3](balanced/result.csv) | Balanced | 148 | 301.1 / 299.0 | 0 / 0 | No switch |
| [Menu test, round 1](morning/result.csv) | Morning | 200 | 570.5 / 437.0 | 29 / 17 | 23.40% |
| [Menu test, round 2](evening-repeat/result.csv) | Evening | 200 | 581.3 / 422.2 | 30 / 16 | 27.37% |
| [After restart, round 5](replay/result.csv) | Morning | 200 | 579.8 / 438.8 | 30 / 17 | 24.31% |
| [Installed release, round 1](release/result.csv) | Morning | 200 | 574.8 / 430.6 | 29 / 17 | 25.09% |

Fixed and reversible roads run side by side with matched request IDs, times, directions and models. Both start with two lanes each way. The fixed road keeps that split. Each direction gets 8 initial requests, then 120/10 inbound/outbound in the morning, 10/120 in the evening or 39/39 for balanced flow. Each direction gets 27 more requests after the peak. The controller checks the last 512 simulation frames and current queues every 256 frames. Both roads use a six-unit minimum release gap. Scheduling can differ even at the same split.

The morning mean entry wait fell from 279.40 to 137.84 frames. After entry, the mean rose from 291.44 to 291.68. Drivers in the less busy direction took 300.1 versus 301.6 frames in total. The main benefit was **less waiting for admission**. The comparison does not measure open-network rerouting, citywide delay, field safety or mechanical forces.

## How to audit a change

1. Open [decisions](recorded/decisions.csv) and [changes](recorded/changes.csv). At frame 1024 the controller closed one outbound lane. The last car left at 1277. The barrier moved for 576 frames. The game flipped all three segments at 1853 and reopened at 1981 after a further 128 frames. The lane closed for return at 3584 and reopened at 4540.
2. In [trips](recorded/trips.csv), filter for `policy=tidal` and `segment=19361`, then sort by `admit`. The same middle segment carried 5 outbound, 27 inbound and 8 outbound trips in that order. In the [evening](evening/trips.csv), segment 33832 carried 5 inbound, 28 outbound and 9 inbound. The game reported the middle segment on each vehicle's active path. The measured displacement changed sign.
3. Check [samples](recorded/samples.csv) at each transition and every eight simulation frames. The moving lane is empty while the barrier travels. The game also scans for unexpected vehicles on that lane. During the transfer and direction check no new request can enter it.

| Record | Meaning |
| --- | --- |
| `trips.csv` | One row per completed trip. Direction 0 goes inbound (+x), 1 outbound (−x). Channels 0–2 go inbound and 3–5 outbound. Physical lane index is `min(channel, 6-channel)` on each road. The game may reuse a vehicle ID after retirement. |
| `request, admit, spawn` | Demand arrives, a path and vehicle are requested, then the vehicle appears. Pending requests exclude admitted vehicles. Entry wait includes the time to spawn. |
| `path_mid, center, finish, retire` | Observed path in the middle segment, crossing of the road center, finish at 150 units and removal at 165 units. `dx_cm` is signed x displacement at removal in hundredths of a game unit. |
| `result.csv` | Total time is finish minus request. Divide the sum by the trip count for the mean. The percentage reduction is 100 × (1 − tidal total / fixed total). Use unrounded totals. |
| `changes.csv, decisions.csv, samples.csv` | Old, new, current, target and split count inbound lanes. A header-only changes file is expected in the balanced case. The queue chart in the game shows 32-frame peaks. The report reconstructs the queue at every tick. |

Run `python -BS demo/verify.py` from the root with Python 3.10 or later. For a new run, append its directory. The script checks request pairing, direction, occupancy, phase timing, counters, totals and 12 deliberately corrupted inputs. The packaged checks also verify the trip file hashes and compare each captured frame's state and counts with the ledgers.

## Playback and limits

The silent H.264 video is supplied separately as `output/Tidal-Show.mp4`. At 30 fps, 2,864 samples plus 179 extra frames on the last scorecard give 101.43 seconds. The 21 chapters use game states. The first barrier transfer starts at 10.0 s and the second peak's transfer at 56.6 s. Video time and simulation time use different clocks. The evening round was requested on the morning results screen. A test build recorded game output. The installed release has no frame reader.

The menu test invoked the native settings button in the main menu. It tested pause, camera, hide, speed, exit cancellation and recovery from forced pauses. Round 4 was deliberately interrupted during motion. It restored 2+2 before restarting and published no score. Only complete runs in the three listed sessions enter this archive. Earlier prototypes and diagnostic runs are excluded.

All three sessions reached engine shutdown. Each logged 133 missing prefab messages in the stock scenario, ten localization errors and four component cleanup messages after the quit marker. The required demo road and car loaded. No pathfinding or simulation errors were found in these three sessions. The raw engine logs contain local paths and stay outside the package.

- Film SHA-256 `D3FCFAC991F5034E2340D14B7B17B82F3BF835765FC605EB9F1E63289A82A694`
- Installed DLL SHA-256 `517EAAF9C60BC96AB256D148ED038FE231B602269BE18C7972904BC01CF294CA`
