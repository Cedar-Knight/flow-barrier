# Tidal regional experiments

Open [the city atlas](../output/Tidal-Atlas.html) offline. Pick a city and a road to see the directed chain and its original lane IDs. The map joins node coordinates with straight lines. Distances and lane geometry come from the game. The highlighted location has the most near-stop readings, not necessarily the longest queue.

## What the game supplied

Five separate Cities: Skylines 1.21.2-f5 sessions supplied roads, directed car lanes, junction signals, TM:PE transitions, native vehicles and their observed paths. Each ran in a new stock scenario without saving. No route, road, traffic-light setting or vehicle was edited. The observer can load the scenario, start the clock, change simulation speed, stop the autosave timer and close its own session. The game continued to simulate normally. See [the protocol](design.md) and [engine diagnostics](engine.csv).

| Counts | Result |
|---|---:|
| Active car observations | 6,862,098 |
| Observed vehicle lifetimes, including partial ones | 10,907 |
| Directed road cells → chains | 6,124 → 3,371 |
| Original lanes / transitions / signal nodes | 12,472 / 37,608 / 111 |
| Directed entrance pairs per routing rule | 5,035,746 |
| Reconstructed complete chain crossings | 62,787 |
| Second-half crossings with an early estimate | 27,173 of 29,199 |

The reduced representation keeps the order of internal cells and lane-to-lane transitions. It preserves a path's nominal time and avoids smoothing away the queue on a particular segment. The travel-time proxy uses the speed limit and lane length. Space assumes 7.5 game units per vehicle. These are reference costs. The game can apply additional path preferences. [TM:PE source](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Custom/PathFinding/CustomPathFind.cs) provides context. The actual transition data came from the installed API.

Reconstruction produced zero differences in reachability, nominal shortest-path time, boundary counts, continuous elapsed time and near-stop location. This tests preservation of the observed information. Real prediction remains imperfect. Mean absolute error ranged from 39.6 to 97.3 simulation frames across cities when using the first half to predict the second half. [City inventory](maps/cities.csv) and [errors](maps/errors.csv) give denominators and units.

**Coverage.** 60,957 active observations had no current path and 17 with a path did not map to an eligible lane. The export retains them. Gaps within 13 observed passages were censored. Signals were sampled every 16 frames and cars every 8. Counted crossings can miss short movements. Near-stop readings use speed below 0.10 native units per frame. A car can be observed many times. Only six path replacements had a visibly different next segment. This cannot establish how ordinary drivers would respond to a closure.

**Diagnostics.** None of the five accepted logs had path errors, simulation errors or exceptions before the shutdown marker. They include 119–134 unknown prefab warnings and 10 localization messages each. TM:PE reported 83 simulation errors after shutdown began, including 17 in Ferry Empire before the later simulation-quit message. A separate run with 1,518 audio exceptions before shutdown was excluded and repeated. Local raw logs contain paths and stay outside the data package.

## Reproduce the checks

Use Python 3.12 with NumPy 2.3.5. Run in the project root.

```powershell
python -B regional/graph/check.py --verify --workers 4
python -B regional/graph/test_graph.py
python -B regional/graph/atlas.py
```

* `data/<city>` holds the compressed input, engine version hashes and manifest. `graph/records.py` specifies the exact 36-byte vehicle layout. Each decompressed sequence must reproduce the original SHA-256. A repeated end snapshot is stored only if different.
* `maps/<city>` holds the directed edges, ordered lane map, boundary ports, transitions, observed flows, elapsed times, path changes and vehicle fates. Both strict and relaxed routing are checked. A chain ID denotes its first directed cell. A cell ID is twice the original segment ID plus one for travel opposite its stored orientation.
* For a fresh local run with the same installation, close the game first and use PowerShell 7.4 or later with Steam running. `regional/probe/Invoke-Probe.ps1 -City 'Fix the Traffic' -Run myNewSession` builds and temporarily loads the observer. Other installation paths can be supplied with `-Game` and `-Workshop`. Session names must be new. `graph/pack.py` accepts a completed session folder and a separate empty destination path that does not yet exist. A new run will not reproduce individual drivers exactly.
* No game assemblies, game meshes, player saves or Steam workshop packages are included. The [original 1.0 demo](../demo/README.md) remains a separate baseline.
