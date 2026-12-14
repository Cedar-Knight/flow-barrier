# A quiet city can still produce false alarms

[Site rule](protocol.md) · [Ranked streets](positions.csv) · [Locked placements](layout.json) · [Results](evidence/summary.json) · [Every poll](evidence/polls.csv) · [Viewer](../../output/Tidal-Mounts.html#curb)

**Tornado Country** was the first additional city after the five used for the main vision study. It supplied only nine full crossings. At both heights the camera matched the same eight, missing the same one. The 9 m view added a false crossing. The 5.5 m view added none. Lowering the camera did not recover a single passage on this map.

The observer also estimated the number of vehicles present. Every 128 ticks an offline copy of the 2+2 rule considered those estimates and recent crossings. All 66 reference calls were holds. The high camera proposed a change **36 times**. The low camera did so **16 times**. Remembering a slow vehicle's earlier direction cut these numbers to 32 and 14. The [next test](../curb/README.md) looks at parking near the road.

| Site | Recorded conditions | Polls | Extra calls at 9 m | Extra calls at 5.5 m |
|---|---|---:|---:|---:|
| 2280 | Day, dry | 23 | 0 | 0 |
| 19279 | Night, rain 0.5 | 22 | 16 | 4 |
| 8974 | Day, rain 0.8 | 21 | 20 | 12 |

The two cameras saw the same traffic. These counts describe alternative installations. All selected streets had just one lane each way. The replay asks what a controller **would suggest** from the readings. The streets stayed open in their original directions. A reference hold on all polls leaves peak detection untested.

## Checks

* The 4,096-tick [survey](evidence/selection.json) recorded 370,029 readings from 854 vehicle lifetimes. There were 800 nodes, 815 segments and 2,336 lane records, including 2,328 passenger lanes. Of 48 eligible sites, the top three were fixed at `12fd771` before rendering.
* Six clips of 512 frames gave 1,536 simultaneous pairs. There were no exact RGB matches with the 40 earlier clips or the paired bridge session. Event scores use the earlier 12 m band. Decisions use the release's ±8.75 m band. The 396 compiled evaluations agreed with Python. No engine identities or reference labels entered the image observer.
* The survey and camera logs had no monitored simulation errors before shutdown. There were 16 TM:PE errors on survey exit and 19 during camera shutdown. The [installation test](../bridge/README.md) resets tracking halfway through these same clips and has a different denominator.

From the extracted evidence, run `python -BS regional/confirm/census.py` and `python -BS regional/confirm/judge.py`. With the mod's bundled interpreter, run `engine/python.exe -I -B regional/curb/replay.py survey` and `engine/python.exe -I -B regional/confirm/optical.py sunny01`. Point the interpreter path at the extracted mod. The first pair checks the survey and scores. The second pair also checks the geometry, lifetimes and all 3,072 cached image packets.
