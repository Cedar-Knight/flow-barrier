# How many roads can fit a shorter divider?

The later [alignment check](alignment.md) applies to the four original Fix the Traffic finalists. Its [three-dimensional solver](alignment.py) uses the measured inner curves in both directions. The [results](../evidence/siting/alignment/summary.csv) are a preflight, without live permission or simulated tyres.

| Site | Common axial length | Links | Min. end allowance | Largest bend | Largest step |
|---|---:|---:|---:|---:|---:|
| 0 | 152.17 m | 48 | 28.09 m | 5.66° | 0.0633 m |
| 0, follow-up | 152.17 m | 46 | 30.09 m | 6.15° | 0.0634 m |
| 1 | 170.42 m | 56 | 29.22 m | 4.19° | 0.0630 m |
| 2 | 125.09 m | None | — | — | — |
| 3 | 327.99 m | 136 | 28.00 m | 0.70° | 0.0622 m |

The 46-link variant was added after seeing the 48-link end margin, using the next smaller even size. Each end gains about 2 m. On site 0 the centre differs from a straight chord by up to 0.85 m. Site 1 reaches 2.20 m. A rigid translation of site 3's alignment would miss those bends. The matched calculation on site 3 differed by at most 1.596 mm across 57,129 stored game joint positions in line05. This compares two geometry calculations. It does not measure physical installation accuracy. The [independent replay](../checks/axis_audit.py) checks travel order, endpoint overlap and extreme poses from the archive.

## Network length screen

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
- Site 0 has 154.5725 m by surveyed link lengths. It could accommodate up to 48 links by this screen. The [later survey](../evidence/siting/alignment/summary.csv) gives only 152.174 m of common axial span. With 46 links the approaches are 30.09 m each. Two lamp bases still conflict. Only Site 3 has an in-game articulated test here.

All results are planar. They cover neither wheel loads nor departures from the straight profile. The candidate list cannot authorise a reversal. The earlier signal-matched demand check is [separate](followup.md).
