# Tidal 2 · Original articulated barrier for Cities: Skylines 1

[中文启动说明](使用说明.md) · [Trial records](evidence/rounds.csv) · [Mechanism and policy comparison](evidence/factorial.csv) · [How the controller was selected](../design.md)

**Current non-visual release** · [2.1.1](cadence/README.md) updates speed measurement and requires a fresh vote after a transfer. The project launcher uses this verified build. The [new report](../../output/pdf/Tidal-Regional-Results.pdf) and [repeat records](cadence/evidence/repeat/rounds.csv) include its results. This page describes the original 2.0 trial, retained with its own film and [report](../../output/pdf/Tidal-Regional-2.0.pdf).

## What the game does

Start [启动分节护栏.cmd](../../启动分节护栏.cmd) in the project or extracted package. Windows, a Steam session, Cities: Skylines 1 and Mass Transit are required. The launcher starts a fresh, disposable Fix the Traffic scenario. It refuses to replace an open city. The optional in-game settings entry works only on the main menu. No game assemblies or vehicle meshes ship in the package. This local install uses a separate folder, marker, assembly and launch token from [TidalShow 1.0](../../demo/README.md).

Two parallel, isolated test roads receive identical lists of requests for pairs of stock passenger vehicles. The upper road keeps two lanes each way. A path is assigned on the lower road only when a running lane is open and the previous car is far enough ahead. The two vehicle IDs, timings, vehicle model, observed middle segment, centre crossing and signed travel are logged. Game cars use the native vehicle AI. The mod supplies deterministic demand and admissions and releases vehicles past the exit. These trips do not use the open city's origins and destinations.

The model produces a 150 m measured run, followed by exit checks from 165 m onward. Queue length counts requests still waiting for admission. Time includes the wait from request until the car actually spawns and the on-road time up to the finish line. A vehicle already admitted but still spawning contributes entry time without being counted in the waiting queue. The viewer uses a separate run from the measurement matrix.

## Control and actuation

* Two stations, centred 52 m either side of the midpoint, count crossings over a 24 m interval each. Every 128 game frames the shared [C# rule](../control/Policy.cs) receives anonymous flow in and out, speed relative to 0.55 units/frame, occupancy and the share below 0.10 units/frame. A control interval maps to five model seconds, a calibration choice. The two zones share one strip and can only lend it together. Local observations are taken from the isolated game cars. The decision code does not see their identities, future demand or the scoring ledger.
* The entry comparison uses the 1.0 request history and current unserved queues, including traffic outside the road. It has information an ordinary roadside station may miss. It polls every 256 frames. This controlled comparison reuses its rule on the new actuator. The original binary remains separate.
* Stop admissions to the old direction, then wait for the reservation list and an independent scan of spawned vehicles. The scan projects vehicle size and rotation onto the movement envelope. Two fresh, consecutive zeroes are required. Loss of clearance during movement halts the session. When aligned, invert the same three segment IDs in place, update both ends, and verify direction and the centreline before opening. Recheck for 128 frames. The process is repeated in reverse. Position guards apply to the trial road, without making a safety claim for public roads.
* Two powered end carriages lead a chain of 68 two-metre sections. For each of 417 poses the transverse displacement varies smoothly with a delayed centre. The longitudinal spacing between two hinges is the square root of four minus their squared transverse separation. The centre is anchored along the road. The two end units steer and roll along the solved tracks. Overlapping end pieces maintain coverage to the canopies. Carriages, hinge collars, reflective panels, tyres and lamps are procedural meshes. This is a kinematic animation, without motor torque, crash physics or a full-size hardware model.
* The two motion durations (416 and 576 frames) are settings. Each closure also includes a variable drain and a 128-frame hold. Two controllers and two durations form four conditions. The game runs one AM, one PM and one balanced paired trial for each condition. A replay is a repeat of a schedule, not a fresh random city. Keep that distinction when interpreting small differences.

## Matched in-game results

The [12 completed trials](evidence/factor04/) contain 4,384 trips across the two arms. All 16 changes used the original segments. All four balanced trials had zero reversals and zero peak queue. The unrounded fixed and adaptive records are in [rounds.csv](evidence/rounds.csv). Each row below pools its two peaks, with 400 trips per arm. Opposite is the percentage change in time for the direction with fewer requests. Lower is better in that column.

| Observation | Barrier | Mean closed, frames | Total time saved | Opposite | Lane uses |
|---|---|---:|---:|---:|---:|
| Two stations | Articulated | 791.5 | 29.72% | -0.21% | 72 |
| Two stations | Truck | 917.8 | 23.36% | +0.03% | 69 |
| Entry counts | Truck | 920.8 | 25.06% | +0.10% | 55 |
| Entry counts | Articulated | 761.8 | 30.12% | -0.56% | 57 |

For the two-station articulated case, the AM and PM peaks saved 29.18% and 30.25% respectively. The mean peak queue fell from 30 to 15. Of 173.70 game frames saved per trip, 172.54 came from waiting to enter. The two-station rule did not beat the entry counter on this simple demand. The balanced two-station run was 0.75% slower despite identical lane allocation. Game scheduling varies. Four treatments with one paired run per profile give descriptive results only. Differences from the original 1.0 runs do not identify a physical speed advantage.

## Verification

Use Python 3.10+ and PowerShell 7.4+ at the repository root, with the installed game's location supplied if necessary. The offline audit needs only the local controller build, the root project's original trip checks and the Python standard library.

```powershell
& ./regional/control/Build.ps1
python -B regional/show/archive.py
python -B regional/show/verify.py --negative regional/show/evidence/factor04
& ./regional/show/Build.ps1 -Mode Release
& ./regional/show/dev/CheckRelease.ps1
```

[verify.py](verify.py) replays all anonymous packets in a separate process, recomputes the two directional trip streams, admission queues, timing, gate samples and rigid-link motion, and checks the film's displayed counters and switching phases. The signed displacement and exit distance must agree exactly after conversion to centimetres. Thirty deliberately damaged fields must be rejected. [Kinematics.cs](dev/Kinematics.cs) tests a damaged joint and a non-finite final pose. The release inspection rejects test hooks, frame readback and save calls.

Early engineering runs are excluded. The initial sensor-only smoke run still displayed the old mechanism. The first interface run had a one-centimetre discrepancy on a replay trip (vehicle 395, request 80). Its two float expressions produced 16,711 and 16,710 cm. The code now rounds the signed displacement once, checks the sign and compares its magnitude with the independently computed progress. The strict audit stayed in place. Later trials were rerun. A reset during motion keeps its partial files without a result marker.

The development harness is separate from the public DLL. `dev/Battery.ps1` runs fresh, serial sessions in the disposable scenario. `dev/Exercise.ps1 -Name trialA -Test compare` launches the four-condition comparison and names its observations under `build/regional/show`. Use a new name each time. Finish a test series with a verified release installation. The separate release check exercises the extracted package, installation and removal on a test directory, and then one actual game run. The archive omits raw engine logs containing local paths and retains per-stage diagnostic counts and file hashes.

## Recorded and packaged runs

[Open the interactive replay](../../output/Tidal-Regional.html) beside [the MP4](../../output/Tidal-Regional.mp4). The film joins the AM and PM game captures at 30 fps with 22 chapters. The frame table selects the simulation frame, queue counts, proposals and allocation at the displayed point. There are 3,158 decoded frames in 105.267 seconds. The movie and factorial trials use different engine sessions. Their values therefore differ.

The verified archive contains 21 complete rounds and 7,880 vehicle trips, with 32 reversals. Only the 12 matched rounds in `factor04` enter the experiment. Other runs exercise controls, the interruption of clearance reports, menu loading, filming and the extracted release. The extracted DLL was installed twice, removed twice, checked against an unknown file, reinstalled and run in the game. Its evening trial returned to 2+2 after two switches. The 1.0 DLL hash stayed unchanged. Across all seven sessions the pre-shutdown diagnostic counts for road, simulation, thread, audio nulls and exceptions were zero. Each also reported 133 unknown prefabs, 10 localisation warnings, and four component warnings after the quit request. These environment messages are retained by category.

The movie SHA-256 is `190d15db937c337c3b6aff7dee18d9055d727089847838847ff1751d92107213`. The [game package](../../output/Tidal-Regional.zip) SHA-256 is `2794f2d11e590995c9568a4f0713f7c542255ddd8d021ed395dfd1dff7f15e2a`. The installation contains no test playback or image capture code. The visual experiment is a separate component.
