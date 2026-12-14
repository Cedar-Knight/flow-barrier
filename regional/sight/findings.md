# Tidal Sight 3.0 | Measured results

## The test road

One camera on the moving divider was enough to change capacity on this short, clear road. It saved **31.11%** across ten peak trials and never moved the divider under balanced demand. Almost the whole gain came before entering the road. It is a result for this test, with generated requests and game vehicles. There was no intervention on an existing city route.

| Configuration | Fixed time | Adaptive time | Saving | Seed range | Other mean | Worst other P95 |
|---|---:|---:|---:|---:|---:|---:|
| Central camera | 578.42 | 398.46 | 31.11% | 29.74–32.47% | +0.31% | +3.57% |
| One camera by draw | 567.69 | 416.93 | 26.56% | 23.96–28.20% | +0.76% | +3.22% |
| Two ends | 577.94 | 400.31 | 30.74% | 29.77–31.68% | +0.22% | +1.92% |
| Five cameras | 579.30 | 415.08 | 28.35% | 24.37–30.96% | +0.27% | +4.10% |
| Five complete counters | 578.84 | 401.66 | 30.61% | 29.77–31.08% | +0.11% | +1.90% |

Times are mean simulation frames from request to finish. Each row uses its own simultaneous fixed 2+2 comparison and 2,000 requests per arm in the peak runs. The final two columns refer to the quieter direction. P95 is the 43rd of 45 sorted times in each round. The table shows its largest increase. The seed range is the middle 95% of all 3,125 paired five-seed bootstrap resamples. These are descriptive ranges for the tested demand.

* With one central camera the mean entry delay fell from 286.52 to 106.81 frames. Driving time went from 291.90 to 291.65. Of 2,000 matched requests, 1,476 finished sooner, 45 tied and 479 finished later. The longest individual time loss was 72 frames. The mean peak entry queue fell from 29.9 to 14.2. At frame 3,072 a total of 1,249 vehicles had finished versus 1,052 on the fixed arm.
* Saving was 31.60% in the morning and 30.62% in the evening. With balanced demand the mean changed from 299.76 to 300.31 frames. No lane changed on any of the 25 balanced roads. In the 50 peak rounds all openings occurred on the requested side before frame 3,072. With returns, 100 transfers completed. There were 1,597 trips on the borrowed lane, including 325 for the central camera.
* One central camera retained 101.64% of the complete-counter saving (95.80–108.68%). The proposed 90% benchmark was met **here**. The range includes parity. This comparison uses different observation types, timing and rules. It cannot establish that one camera is superior, or that one fifth of the sensors will suffice across a city. The control process sees no future requests.
* The draw assigned each site once, including the centre once. The observed advantage of the centre was 4.56 percentage points. Using the same average fixed time for each schedule reduced it to 3.20 points. A single draw cannot establish an optimal placement. [Inspect the fixed arms](../../output/Tidal-Comparison.html#baseline).
* The weakest peak trial was the five-camera evening in seed 5. It saved 9.78%. The instruction came at frame 2,048. After 206 frames to clear, 416 to move and 128 to check, the road opened at 2,798. The central camera opened at 1,669 on the same requests. View [all matched openings](../../output/Tidal-Comparison.html#opening). This comparison cannot attribute delay separately to detection, contention or voting.

## What the sensor knew

During 60 image-controlled rounds the observer processed 94,973 images. The central camera's peak count WAPE was 15.90%. On the recorded trajectories it matched 18 of 19 reference changes and 300 of 303 decisions including holds. The five-camera rule matched all 17 reference changes on its own traffic, yet its measured time saving was smaller. Such a replay holds the observed road state and sensor timing fixed. It cannot predict another policy's travel time.

[Replay selected stations](../../output/Tidal-Comparison.html#subset) on the same five-camera recordings. Across 506 eligible polls, keeping the centre alone matched 16 of 17 reference changes with four extras. Keeping both end views matched 12 with five extras. Using all five matched 17 with three extras. The centre cannot confirm downstream room. For a road with restricted receiving space, the two-end setup adds that measurement. [Conservation checks](stock.md) test how counts drift between stations.

The [independent city recordings](../vision/README.md) expose a serious limitation. Two cameras under bridges missed all 201 passages. [The city vote replay](shadow.md) also found wrong-side suggestions in a stopped queue. [The mount comparison](../bridge/README.md) tests one possible response with paired views. Neither a quiet image nor a forecast releases the barrier. Separate physical and reservation checks must report clear twice.

On new recordings, lowering and tilting the camera recovered **99 of 154** crossings at the two bridges but cost **7 of 36** matches on another road. The lower view still suggested the wrong direction five times on the bridges. In [two quieter cities](../curb/README.md), matching the observation width to the road reduced occupancy error. Neither had an active reference call. On the original 391 city polls, width alone never changed a vote. Remembering earlier motion on slow tracks raised correct active calls from 33 to 42 of 72, with six extra calls. The [second-half placement test](../commission/README.md) then found that memory lost two correct calls on another recording. The release stays unchanged.

## Reproduction

[Study files](README.md) · [Timing table](evidence/estimates.csv) · [Individual rounds](evidence/pairs.csv) · [Changes](evidence/switches.csv) · [Native geometry](evidence/road.json) · [Detector replay](evidence/replay.json) · [Mount pose audit](evidence/mast.json)

All 15 registered sessions passed. The game log checks found zero monitored path errors, simulation errors or exceptions before shutdown. Before shutdown there were 1,995 unknown prefab messages and 150 localization messages. A further 60 component messages appeared after quit. These were retained separately in [the log summaries](evidence/results.json). The independent numerical checks reconstructed every request and 3,375 decision ticks. They checked 3,789,360 native position samples on the adaptive road and 41,700 recorded divider states during transfers. A separate image replay reproduced 326,451 non-timing values bit for bit on the first seed only.
