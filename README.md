# Tidal Lane

## Play the reversible lane demo

[启动潮汐车道.cmd](启动潮汐车道.cmd) · [中文操作说明](demo/README.md) · [One-page results](output/pdf/Tidal-Show-Results.pdf) · [Trip records](demo/evidence/README.md)

On Windows with Cities: Skylines 1 and Mass Transit, close the game and run the launcher. Press **Space** to start, **C** for camera views, **R** to replay and **Esc** to leave. The mod loads a fresh built-in scenario. No player save is used.

Watch the lane close, empty and reverse as the transfer vehicle moves the barrier. Compare a fixed road above with a reversible road below. Each receives the same synthetic demand. The recorded morning and evening trials cut mean request-to-finish time by 24.8% and 27.5%. Most of the gain came from shorter entry waits. The balanced trial kept two lanes each way.

The local delivery includes `output/Tidal-Show.mp4` and `output/Tidal-Show.zip`. Run `python -BS demo/verify.py` for the offline checks. The demo uses game state only. It leaves existing city routes alone.

## Research experiments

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
