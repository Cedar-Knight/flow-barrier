# Does the camera count parked cars?

[Original question](protocol.md) · [Roads](positions.csv) · [Inspect every decision frame](../../output/Tidal-Mounts.html#curb) · [Tornado Country](evidence/confirm.json) · [Alpine Villages](evidence/curb.json)

A four-lane viewing area includes the curb on narrow streets. We replaced its fixed ±8.75 m width with the outer passenger lane centre plus half its width. That gave **±3 m** on the six two-lane sites. The tracker still used only images, calibration, lane width and time. The evaluator kept the original reference and clocks.

| City and purpose | Height | Polls | Extra calls before → after | Occupancy MAE before → after | Crossing MAE, unchanged |
|---|---:|---:|---:|---:|---:|
| Tornado Country, exploratory | 9 m | 66 | 36 → 0 | .6858 → .0087 | .0152 |
| Same vehicles | 5.5 m | 66 | 16 → 0 | .6558 → .0075 | .0076 |
| Alpine Villages, reserved | 9 m | 61 | 0 → 0 | .0571 → .0147 | .0164 |
| Same vehicles | 5.5 m | 61 | 0 → 0 | .0229 → .0161 | .0492 |

MAE is mean absolute error in vehicles per direction per poll. All polls were usable. The reference **never requested a change** in either city. The first city suggested the adjustment. The new city confirmed a smaller occupancy error, with no false calls available to remove. Neither establishes that peak demand would still be detected. A stationary vehicle within the strip can still be hard to classify.

Each site contributed 512 paired images. The reference recorded parked vehicles in the observation area on all three earlier streets and on one new street. For Alpine Villages the [survey](evidence/selection.json) covered 365,562 readings and 872 vehicle lifetimes in 4,096 ticks. The top three of 70 eligible sites were fixed before capture at `f246be6`. The first site was dry in daylight, the second at night with rain 0.5 and the third in daylight with rain 0.8. No exact RGB matches with earlier batches occurred. The survey and the camera session each had 19 TM:PE errors during shutdown. There were no monitored simulation errors before shutdown. All 762 C# policy evaluations across the two cities agreed with Python.

## Replay on the earlier four-lane roads

[Plan](mixed-plan.md) · [Every decision](evidence/busy-polls.csv) · [City and site totals](evidence/busy.json) · [Slow direction rule](../sight/shadow.md)

The 8,960 earlier exposures let us check what the change might cost in busier traffic. The outer limits were ±8 m or ±9 m. These sites were already known. The reference requested action on 72 of the 391 polls, all in By The Dam. Clean Up Crew accounted for 198 holds.

| Image method | Correct of 72 | Missed | Wrong direction | Extra of 319 holds | Occupancy MAE |
|---|---:|---:|---:|---:|---:|
| Original | 33 | 36 | 3 | 5 | .3971 |
| Road width | 33 | 36 | 3 | 5 | .3981 |
| Slow direction memory | 42 | 30 | 0 | 6 | .3298 |
| Both | 42 | 30 | 0 | 6 | .3300 |

Road width changed **no decisions** with either direction rule. It slightly increased the original occupancy error here. Memory recovered nine correct calls but also added a false request. All 2,346 compiled evaluations agreed with the independent Python calculation, including repeated references. These are offline replays. They changed neither the release nor a game street. They cannot estimate travel time.

## Reproduce

From the numerical archive, run the following with Python 3.10 or later.

```powershell
python -BS regional/curb/evaluate.py confirm
python -BS regional/curb/evaluate.py curb
python -BS regional/curb/busy_score.py
```

For a full replay from cached detections, point `$python` to the interpreter in the extracted game package. Keep the numerical evidence as the working directory.

```powershell
& $python -I -B regional/curb/replay.py confirm
& $python -I -B regional/curb/replay.py curb
& $python -I -B regional/curb/geometry.py
& $python -I -B regional/curb/busy_views.py
```

The observers never load the annotated vehicle lists. The scoring scripts reconstruct reference counts independently. The geometry command uses the raw survey to reconstruct the ranked list and vehicle lifetimes.
