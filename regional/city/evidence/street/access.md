# Street access costs

Each row covers a fresh game load. The paths changed between runs. A declined search step can occur repeatedly for the same trip. Counts cannot tell us how many residents lost access, found parking or saved time.

## Path search and observed starts

| Run | Ticks | Arrival steps declined | Departure steps declined | New observed | Slot 5 | Beyond road edge |
|---|---:|---:|---:|---:|---:|---:|
| long04 | 24,640 | off | off | 4,149 | 28 | 0 |
| railF2 | 40,096 | 2416 | off | 6,625 | 42 | 0 |
| railF3 | 47,424 | 2936 | off | 8,229 | 59 | 2 |
| railF4 | 47,392 | 3208 | 12814 | 8,161 | 0 | 0 |

The interval starts after the first lane withdrawal and includes restoration or cancellation. Unfinished runs stop at the last frame. New observed counts lifetimes first sampled within eight ticks of activation, with both ticks inside this interval. Slot 5 counts those first assigned to the four links on the side losing a lane. The last column also requires a position beyond the 32 m road width within the length of the rail. A sampled position can be off the carriageway during a manoeuvre.

## Before opening

| Run | Polls | Route only | Curb only | Both | Neither | Curb without other lane veto |
|---|---:|---:|---:|---:|---:|---:|
| railF2 | 1,020 | 681 | 0 | 307 | 32 | 0 |
| railF3 | 1,150 | 723 | 0 | 382 | 45 | 0 |
| railF4 | 1,481 | 133 | 895 | 453 | 0 | 876 |

There is one poll per 32 ticks from first withdrawal through opening or cancellation. The four centre columns partition the polls. Route means an existing reservation on the changing lane. Curb means a terminal in adjacent slot 5. The last column is the subset of Curb only with live data, no outstanding search, no unresolved positions and no current or parked body on the changing lane. Separate sweep or timing requirements may still delay the move. The pilot had no curb screen.

In railF4, 949 terminal observations in that last column had a single observed vehicle match. Of those, 923 were over 250 m away. The farthest was a Hearse on HighwayRampElevated at tick 23,104, 650.7 m from the nearest point of the lane in plan view. Repeated observations can refer to the same vehicle.

## Prior use of the opposite direction

| Run | Linked passages | Earlier in slot 5 | Then west of the site |
|---|---:|---:|---:|
| long04 | 4 | 0 | 0 |
| railF2 | 3 | 1 | 1 |
| railF3 | 5 | 2 | 2 |
| railF4 | 0 | 0 | 0 |

A linked passage follows the actual lane connections across all four segments. We checked each vehicle lifetime before the first recorded loan position. The last column requires a point beyond the west end by at least 16 m, outside the four links, after a slot 5 sample. A loop can be a normal part of a trip. Only a matched trip study could quantify excess distance.

## Traceability

For each row see cohort.json, first_positions.csv, linked_paths.csv and opening_checks.csv.gz inside the run directory. The terminal_matches files link a curb unit at the same tick to a sampled current or next path unit. Deeper or missing matches are left unresolved. Vehicle IDs are for independent evaluation. They are unavailable to the demand estimator.

Recompute with Python 3.10 or newer using `python -I -B regional/city/checks/access_summary.py`.
