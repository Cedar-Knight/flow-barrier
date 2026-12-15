# How many roads can fit a shorter divider?

Use the five earlier [road exports](../../data) for geometry only. [layouts.py](layouts.py) reads their network tables and road version digests. It uses no trip records, camera images or scores from held-out maps. The survey and legacy assignments stay frozen.

[Chain screening](../evidence/siting/layouts/chains.csv) starts with adjacent two-lane-per-direction links, no internal turn or signal, the standard Medium Road cross section, a near-centre lane 4.5 ± 0.1 m on either side, and 2–6 links. Retain a nominal length of at least 100 m, node-chord straightness ≥ 0.985 and maximum node grade ≤ 7%. The original alignment and apron lengths are specific to the trial street. Allow only a 2 cm rounding tolerance in length comparisons. A geometric match alone cannot verify turns, lane assignment, side access or persistent demand.

| Network | Chains | Geometric candidates | Space for 136 links |
|---|---:|---:|---:|
| Fix the Traffic | 35 | 13 | 1 |
| Clean Up Crew | 6 | 5 | 1 |
| By The Dam | 5 | 2 | 0 |
| Ferry Empire | 7 | 3 | 0 |
| City of Gardens | 14 | 9 | 0 |
| Total | 67 | 32 | 2 |

[modules.py](modules.py) compiles the existing [articulation solver](../../show/src/Articulation.cs) in 68 even sizes. Each has 2 m links, 416 steps, a 6 m stroke and 28 m of approach space at each end. Keep the 10° hinge and 0.09 m step limits. A separate array calculation and a [plain Python replay](../checks/layout_ledger.py) reproduce the screening.

- 36 links exceeded the hinge limit at 10.011°. With 38 links the peak was 8.981° and maximum travel was 0.06409 m per step. This gives a minimum length of 132 m with the same approaches.
- A fixed 136-link assembly fits 2 of the 32 candidates by length. A fixed 68-link assembly fits 5. Choosing among all passing sizes gives 22. See [profiles](../evidence/siting/layouts/profiles.csv) and [the candidate list](../evidence/siting/layouts/potential.csv).
- Site 0 has 154.5725 m by surveyed link lengths. It could accommodate up to 48 links by this screen. A dedicated survey must still measure its actual road curve and usable approaches. Only Site 3 has an in-game articulated test here.

All results are planar. They cover neither wheel loads nor departures from the straight profile. The candidate list cannot authorise a reversal. The earlier signal-matched demand check is [separate](followup.md).
