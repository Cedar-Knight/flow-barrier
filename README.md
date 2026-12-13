# Tidal Lane

A simulation-first study of reversible lanes. The goal is to reduce total time spent travelling and queuing across a corridor, including traffic travelling in the opposite direction and on adjacent roads.

- [Cities: Skylines 1 experiment plan](docs/simulation-validation.md)
- [SUMO pilot, results and reproduction](docs/evidence/sumo-pilot/README.md)
- [Game environment and TM:PE interfaces](docs/game-environment.md)
- [Current status](STATUS.md) · [Project map](docs/Tidal-plan.md) · [System definition](docs/system-definition.md)
- [Historical source review](docs/source-review.md) · [Publication record](docs/github-sync-2026-11-02.md)

The pilot uses a single synthetic corridor. It does not establish an in-game benefit, validate video sensing or control hardware. From the repository root, run `python docs/evidence/sumo-pilot/summarize.py` to check the recorded experiments without installing SUMO.

The original Python and Arduino scripts remain reference material. See the source review for historical evidence and limitations.
