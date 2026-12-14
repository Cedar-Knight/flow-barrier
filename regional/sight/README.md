# Tidal Sight 3.0

[Measured results](findings.md) · [Play instructions in Chinese](使用说明.md) · [Controller study](test_plan.md) · [Detector study](../vision/README.md) · [Nonvisual baseline](../show/cadence/README.md) · [Licenses](CREDITS.md)

The main comparison completed 27,400 game trips. One central camera reduced mean peak time by 31.11% on the dedicated strip. Almost all of that gain came from entry delay. The viewer can compare [the opening stages of all 50 peak rounds](../../output/Tidal-Comparison.html#opening). [The city replay](../../output/Tidal-Camera-Lab.html#dam04-2432) includes the missed and wrong-way suggestions that limit wider use.

## What the player sees

Start a dedicated Cities: Skylines 1 session with the launcher. Space starts or pauses the two roads. The upper road keeps two lanes each way. On the lower road a camera looks down the road from the moving barrier. M shows the camera, Z enlarges it, and C changes the player's view. The player camera has no connection to the detector. The red crosses mean that admissions to the lane have stopped. Watch the last car leave, both ends of the divider move and the arrows change. A car can take the lane in the new direction only after the game has checked the route and reopened it.

The moving strip is one continuous path. The mod changes the same three road segments in the simulation. Each side has its own fixed lanes. Both directions can borrow a lane at different times. Movement is a kinematic animation of two driven ends and 68 linked sections. The checks cover geometry, traffic and the order of operations. There is no mechanical force model. This is a dedicated test road in a fresh built-in scenario. Open-city footage tests vision only. The mod does not change existing routes in player saves.

## What is measured

The user proposed one oblique, two-way camera on the central divider, few measurements and local cooperation. The study choices are the camera heights, gates, model, voting rules, demand schedules, tests and measures. The 90% retention question was a hypothesis. It was never a requirement for admitting results.

* **Traffic.** Two isolated four-lane roads each receive the same generated requests. The mod fixes times, origin, destination, model and route assignment. Native passenger cars move in the game. An admission is allowed when the previous car on that lane has advanced at least 6 m. The car can still be waiting to spawn. The finish line is 150 m from the start. Retire each completed car beyond 165 m. Every request must finish. AM and PM refer to demand direction. The clock counts simulation frames.
* **Exposure.** [MedianView.cs](src/MedianView.cs) renders a separate 640 × 360 RGB frame looking along the strip. The mast is 9 m high with 24° downward pitch. The near and far lines are 20 and 30 m ahead. The reported location is their midpoint, 25 m ahead of the mast. The current pose follows the joint profile at the mast. Each feed has its own frame counter.
* **Image input.** [OpticalPipe.cs](src/OpticalPipe.cs) streams camera frames, instrument numbers, exposure times and mount geometry to [worker.py](../vision/worker.py). The detector runs on single images. A [local tracker](../vision/tracking.py) associates boxes in the road plane and counts ordered line crossings. Short-lived tracks stay inside their own camera. Boxes for the display travel on a separate output path. No control vote uses a vehicle ID, a projected label, a list of requests or a future packet.
* **Decision.** [OpticalRun.cs](src/OpticalRun.cs) polls every 128 ticks. [OpticalPolicy.cs](src/OpticalPolicy.cs) checks exposure, largest gap and age, then combines complete crossings, single lines and stopped stock. A new loan needs a persistent pressure difference. A single camera has local pressure only. A pair requires both votes and room at the receiving instrument. The five-site array needs four supporting votes, no contrary vote and room at the receiving end. The sites exchange summaries within one process. These tests do not exercise a distributed network transport.
* **Clearance.** Sensing proposes a split. An independent simulation interlock checks physical occupancy and reserved paths. Two clear confirmations are required. Missing confirmation prevents movement. The interlock cannot create a request for extra capacity. A transfer in progress holds its authorised direction. The road drains, moves, inverts, checks and reopens. The end rule requests restoration at tick 5,376. Actual time spent on all phases counts.
* **Reuse.** [compose.py](compose.py) assembles the road, graphics and interlock from [the nonvisual code](../show/src), removes the old decision path and adds the optical inputs. [CheckRelease.ps1](dev/CheckRelease.ps1) inspects the compiled references. The complete-counter reference uses a different build. It sees five physical stations with no access to future demand or the waiting list. It is an empirical reference, without an optimality guarantee.

## Comparison design

The detector was frozen at `030f1ad` before recording the two evaluation cities. The [native matrix](matrix.json) was frozen at `e72b1a5` before the formal runs. Five request seeds each have morning, evening and balanced demand. Each of five configurations has its own simultaneous fixed 2+2 comparison. Every AM or PM arm has 200 requests, of which 120 go one way and 10 the other during the peak. Balanced arms have 148 requests, including 39 in each direction in the peak. Each arm also receives 8 per direction before and 27 after the peak. An independent implementation regenerates the request sequence from each seed.

The five positions span 72 m. The centre minimizes the longest distance to either end of that span. The sampled location uses one permutation of all five positions, including the centre once. A single draw does not estimate all possible placements. The two-camera configuration uses the ends. The full array uses all five, sharing the same worker. The fifth comparison has five physical counters. Voting and processing delay both change with the layout.

Total time runs from request through the finish line. Queue depth counts requests awaiting admission. Entry time also includes the wait for the vehicle to spawn. Primary saving is one minus the ratio of pooled adaptive time to pooled fixed time over the two peak profiles. Divide centre saving by five-counter saving to measure retention when the reference saves time. The opposing P95 is the 43rd sorted time of 45 quieter-direction trips within a peak run. Resampling keeps the five configurations and all profiles of a seed together. The 3,125 ordered resamples describe sensitivity to those seeds. Travel-time results are specific to the tested geometry and demand.

## How to check the numbers

Use a short local path. The numerical ZIP keeps the same paths as the project. Run the following from its extracted root with Python 3.10 or newer. The first command checks the archive inventory. In the original workspace, start at the second command.

```powershell
python -BS regional/sight/dev/bundle.py --check-tree
python -BS regional/sight/replicate.py
python -BS regional/sight/paired.py
python -BS regional/sight/ballots.py
python -BS regional/sight/fixed_check.py
python -BS regional/sight/subsets.py
python -BS regional/sight/road.py
python -BS regional/sight/mast.py
python -BS regional/sight/replay_check.py
python -BS regional/sight/rate_check.py
python -BS regional/sight/shadow_check.py
python -BS regional/sight/direction_check.py
python -BS regional/sight/stock_trial.py
python -BS regional/sight/stock_check.py
python -BS regional/sight/acceptance.py
python -BS regional/sight/dev/reel.py
python -BS regional/vision/crosscheck.py
python -BS regional/vision/partitions.py
python -BS regional/vision/line_support.py
python -BS regional/bridge/recheck.py
python -BS regional/bridge/exposure.py
python -BS regional/bridge/site_check.py
python -BS regional/confirm/census.py
python -BS regional/confirm/judge.py
python -BS regional/curb/evaluate.py confirm
python -BS regional/curb/evaluate.py curb
python -BS regional/curb/busy_score.py
python -BS regional/commission/assess.py
```

The release installer, media and numerical evidence are separate. To reconstruct complete local tracking from cached model outputs, use the game's extracted mod package **without starting it**. From the evidence directory, replace the example path with the mod directory.

```powershell
& 'D:\Tidal\engine\python.exe' -I -B regional/sight/sampling.py
& 'D:\Tidal\engine\python.exe' -I -B regional/sight/shadow_camera.py
& 'D:\Tidal\engine\python.exe' -I -B regional/sight/direction.py
```

* On a development checkout with `Trace.exe` built, `python -BS regional/sight/shadow_check.py --compiled` also compares all 782 evaluations to the C# policy. The numerical archive contains no game executables.
* The [primary result](evidence/results.json), [rounds](evidence/pairs.csv), [transfers](evidence/switches.csv) and [estimates](evidence/estimates.csv) come from [analyze.py](analyze.py). [replicate.py](replicate.py) independently computes the travel outcomes. [paired.py](paired.py) checks the integral of the waiting line and reconciles each trip. For an individual round look under `build/regional/sight/field*/run-*/`. A matching request ID on both roads identifies one paired comparison, with two separately driven vehicles.
* [ballots.py](ballots.py) reconstructs each local recommendation and command from the packet actually delivered and the current state of the road. The counter branch has a separate trajectory reconstruction. [road.py](road.py) checks the actual movement of the cars on the tidal arm and the articulated divider. [mast.py](mast.py) reconciles mount position with the actuator. The viewer can interpolate positions between game updates or hold the last recorded position.
* [shutter.py](shutter.py) scores measurements against native positions at the delivered exposure times. [replay_check.py](replay_check.py) verifies the first seed's optical replay records. The full re-inference in [Proof.py](dev/Proof.py) needs the local raw images. The archive contains the detector outputs, reference events, validation digests and the original weights of our selected model. No game binary or player save is included.
* The [shared fixed-time sensitivity](fixed_check.py), [site subset test](subsets.md), [frame budget](sampling.md), [city decision replay](shadow.md), [vehicle conservation](stock.md) and [mount follow-up](../bridge/README.md) are supplemental. Keeping the observed traffic and suppressing a sensor can test information loss. Only an actual run with that control policy can measure its travel time.
* The movie captures, game control exercises, missing-image and missing-clearance tests, software timings and retail launches have separate records. They cannot increase the sample size of the paired study. [acceptance.py](acceptance.py) checks their provenance and reconciles every displayed count with its trip ledger. The short edit is checked against source frame intervals in [reel.py](dev/reel.py).

See [Tornado Country](../confirm/README.md) for the first extra map and [Alpine Villages](../curb/README.md) for the road-width check and the replay on busier streets. The [paired player](../../output/Tidal-Mounts.html#siting) keeps original views and failures visible. The [placement replay](../commission/README.md) tests whether changing an angle improved lane requests.

## New measurements

Follow the [vision pipeline](../vision/README.md) for fresh game data, training and calibration. Work in a fresh study directory. Keep the original locks and outcomes. The game integration uses Steam, Cities: Skylines 1 with Mass Transit on Windows x64, the local game's assemblies, PowerShell 7 and the separate perception environment. [runtime.py](dev/runtime.py) specifies the bundled Python environment. [Build.ps1](Build.ps1) selects Release, Test or Reference. The registered run requires the exact weight file, runtime inventory, processor and source versions in [design.py](design.py) and [matrix.json](matrix.json). It will reject a changed pipeline. A new site or new equipment needs an independently labelled run.

For a fresh full acquisition, run `python -B regional/sight/registered.py regional/sight/evidence` in the perception environment after all 15 sessions have verified. The locked `analyze.py` omitted its `pathlib.Path` import. [The wrapper](registered.py) checks its frozen SHA-256 and supplies that one standard-library name. It changes no inputs, exclusions, formula or threshold. On the existing data use `replicate.py` instead. It reads the original trip clocks and does not need the wrapper.

[run_matrix.py](run_matrix.py) starts one dedicated game session at a time with `--run --resume`. Without `--run` it only audits the existing sessions. It checks the tapes, completed counts, transfers, input source, original mod hashes and local save metadata. A fresh launch can produce different timing and vehicle motion with the same demand. No CPU run can substitute for a lost registered NPU session. The supplied standard-library checks do not need a game or an accelerator.
