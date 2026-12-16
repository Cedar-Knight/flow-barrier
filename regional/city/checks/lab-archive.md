# Day 1 lab notes

Use the [review player](../../output/Tidal-City-Day1.html) or read the [report](../../output/pdf/Tidal-City-Day1.pdf). The first trial changed one road in a stock scenario. This package cannot open the game or change a saved city.

The [protocol](protocol.md) describes the original experiments. Background runs used a separate Windows desktop and process-specific audio checks. [Measured launches](evidence/quiet/runs.csv) include failed experiments. The counts describe software state. They cannot rule out sound before the first check.

[Candidate geometry](plan/layouts.md) covers five pre-existing road surveys. [The network check](checks/network_ledger.py) reconstructs their eligible chains directly from node, road, lane and turn tables. Only Fix the Traffic was used for the lane trials. No test city trajectories or saved game files are included in the road surveys.

The files under checks support offline verification. Other source excerpts document how the observations and geometric tests were produced. Those excerpts depend on the original development checkout. See the [verification steps](../../README.md) for the standalone command.
