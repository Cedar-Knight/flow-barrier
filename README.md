# Tidal Lane

## Watch a lane change direction

[中文交付索引与复核方法](docs/delivery-20261215.md)

[Short game video](output/Tidal-Highlights.mp4) · [Full demo with chapters](output/Tidal-Vision.html) · [English report](output/pdf/Tidal-Vision-Results.pdf) · [Compare all 75 trials](output/Tidal-Comparison.html)

**To play** on Windows, sign into Steam, close Cities: Skylines 1 and run [启动视觉潮汐.cmd](启动视觉潮汐.cmd). Requires the Mass Transit expansion. In the [standalone game package](output/Tidal-Vision.zip), extract everything and run `Start.cmd`. Wait for the mod to load a fresh scenario. Press **Space** to begin. The two roads receive identical requests. The upper one stays at 2+2. On the lower one, watch the last car leave, the wheeled divider shift and the arrows reverse. **M** shows the camera on the divider. **Z** enlarges it. **C** changes only the player's view. **1 / 2 / 3** select morning, evening or balanced demand. [中文操作说明](regional/sight/使用说明.md)

| Version | What drives the decision | Measured change on the test strip |
|---|---|---|
| [3.0](regional/sight/README.md) | One central camera or local observations from several cameras | The central camera cut mean peak time by **31.11%** over ten matched rounds. |
| [2.1.1](regional/show/cadence/README.md) | Two nonvisual counting stations, with fresh votes after reopening | The two-station setup cut mean peak time by **29.83%**. [Launch](启动分节护栏.cmd) · [Report](output/pdf/Tidal-Regional-Results.pdf) |
| [1.0](demo/README.md) | Game state and a transfer vehicle | Morning and evening recordings saved **24.8%** and **27.5%**. |

Each number compares a setup with its own simultaneous fixed road. The experiments used different schedules. The main gain on the short strip came from waiting less to enter. Under balanced demand all 25 rounds in version 3.0 kept 2+2. The mod generates the requests and controls admissions. Vehicles move in the game. A separate check for traffic and assigned paths must confirm clearance before the barrier moves. The 68 sections use kinematic animation.

**Limits.** The game trials changed lanes on dedicated test roads. [Seven city environments](regional/curb/README.md) supplied traffic observations at different stages. No player save was converted. See [a stopped queue](output/Tidal-Camera-Lab.html#dam04-2432), [two camera heights](output/Tidal-Mounts.html) and [which drivers lost time](regional/sight/findings.md). The [regional model](regional/README.md) tests limited observation and random disruptions across city networks separately.

**Offline files.** Extract [the viewing pack](output/Tidal-Watch.zip) for playback without the game. The [evidence pack](output/Tidal-Vision-Evidence.zip) contains the numerical records and reproduction scripts. Large videos, model files and ZIPs are local deliverables. The original game assets stay with the game. For the later second-half test, see the [one-page camera check](output/pdf/Tidal-Camera-Check.pdf) and [decision ledger](regional/commission/README.md).

**Verify locally.** Double-click [复核潮汐实验.cmd](复核潮汐实验.cmd). It checks the two required ZIPs and recomputes the traffic, city and placement results using the included Python runtime. No game launch is needed. For a portable check, copy [Check-Tidal.ps1](output/Check-Tidal.ps1), Tidal-Vision.zip and Tidal-Vision-Evidence.zip into a short writable Windows directory. Run `powershell.exe -NoProfile -File .\Check-Tidal.ps1` there. Allow about 1 GB of temporary space. Use `-FilesOnly` for hashes alone or `-Full` for the extended checks. The verifier expects this exact release.

## Original 1.0 demo

[启动潮汐车道.cmd](启动潮汐车道.cmd) · [中文操作说明](demo/README.md) · [One-page results](output/pdf/Tidal-Show-Results.pdf) · [Trip records](demo/evidence/README.md)

On Windows with Cities: Skylines 1 and Mass Transit, close the game and run the launcher. Press **Space** to start, **C** for camera views, **R** to replay and **Esc** to leave. The mod loads a fresh built-in scenario. No player save is used.

Watch the lane close, empty and reverse as the transfer vehicle moves the barrier. Compare a fixed road above with a reversible road below. Each receives the same synthetic demand. The recorded morning and evening trials cut mean request-to-finish time by 24.8% and 27.5%. Most of the gain came from shorter entry waits. The balanced trial kept two lanes each way.

The local delivery includes `output/Tidal-Show.mp4` and `output/Tidal-Show.zip`. Run `python -BS demo/verify.py` for the offline checks. The demo uses game state only. It leaves existing city routes alone.

## Earlier nonvisual experiments

[English research report](output/pdf/Tidal-Lane-Study.pdf) · [Comparison table](study/results/key-results.csv) · [Methods and reproduction](study/README.md) · [Design record](study/design.md) · [Audited results](study/results/summary.json)

Tidal tests when moving one of four lanes to the busy direction can reduce total trip time. Every comparison includes time spent waiting to enter. The experiments use simulation state and public counts. No camera or hardware is required.

- At **two signalized junctions in Cities: Skylines 1**, reversing one lane for a 108/12 peak and returning it for the opposite peak cut mean trip time from 643.0 to 598.1 game frames. The queue rule saved 7.0% in total and 1.3% after entry compared with fixed 2/2. Its 0.12% lead over the timetable was uncertain. It kept 2/2 when demand was balanced.
- At the **same signals**, [lower and higher loads](study/results/load-launches.csv) saved 1.1% at 72/12 and 18.4% at 144/12. At the heaviest load, 97.3% of the gain came before entry. All 155,520 trips in the signal comparisons finished.
- On **isolated tracks**, vehicles used the same strip in opposite directions at different times. For 72 versus 12 trips per peak, switching saved 2.6% at a six-unit entry gap and 37.8% at 22 units. At six units with 144 versus 12 trips, it saved 49.3%. Nearly all of the saving came from waiting less to enter. The original city streets were observed only.
- With **shared highway exits** in the game, queue control saved 33.0% at 144 main, 12 opposite and 12 side-road trips during the peak. With half the main traffic, it saved 0.4%. Time after entering the road increased slightly in both tests. A timetable was faster for all 20 predictable heavy peaks.
- In **Eclipse SUMO**, regional control saved 22.3% on a synthetic network with a clear exit. It kept two lanes each way when the exit was slow. Signal timing was tested separately.
- In the **New York count replay**, November live control saved 1.08% on a generic road with uniform arrivals and 0.94% with 10-minute inbound weights. The agencies measured crossings. All reported times are simulated.

Run `python -BS study/verify.py` from this folder for the offline checks. The script needs Python 3.10 or newer. It reads frozen records without opening the game.

## Project records

[Status](STATUS.md) · [Project map](docs/Tidal-plan.md) · [System definition](docs/system-definition.md) · [Game environment](docs/game-environment.md) · [Original plan](docs/simulation-validation.md) · [Earlier SUMO pilot](docs/evidence/sumo-pilot/README.md)

The original camera and Arduino scripts remain historical reference material. See [source review](docs/source-review.md) and [publication record](docs/github-sync-2026-11-02.md).
