# Do the camera and the reference choose the same side?

The [ten recordings](../../output/Tidal-Camera-Lab.html#dam04-2432) now include a seekable decision log. Select the 128-tick replay panel to visit any vote, including errors. The cursor lands on the last image available by that vote. The video is for inspection. Evaluation used the original images before compression.

| Comparison | All matches | Correct direction when reference asks | Missed | Opposite | Extra |
|---|---:|---:|---:|---:|---:|
| Original city advisory, complete 256-tick windows | 143 / 193 | 47 / 86 | 36 | 3 | 11 |
| Road policy, 128-tick votes at fixed 2+2 | 347 / 391 | 33 / 72 | 36 | 3 | 5 |
| Of these, DAM03 and DAM05 | 54 / 74 | 0 / 20 | 20 | 0 | 0 |

The rows have different rules, clocks and road bands. They cannot measure the effect of changing only the voting interval. Of 347 matching road votes, 314 kept the road unchanged. Vetoing new recommendations after a one-line alert affected 59 polls but changed no result. Neither silence nor a high overall match rate proves the camera can see a queue.

The [plan](shadow_plan.md) was recorded before the replay and after the city test. The [image branch](shadow_camera.py) uses cached detections, measured mount poses and exposure clocks. It has no access to the reference positions. The [second branch](shadow_check.py) builds counts, occupancy and slow fractions from eligible vehicle leads, including hidden ones. Both use the same C# vote, verified against Python on **782 calls**. Local tracking never needs a city-wide ID. The archived [8,960 packets](shadow/camera.csv), [polls](shadow/polls.csv) and [summary](shadow/check.json) include failures.

The comparison fixes a hypothetical 2+2 road, ignores transfer latency and cannot test the live black-frame screen. No physical order is issued and no existing city lane is changed. Agreement describes a local heuristic. Actual need, road legality and safe clearance are separate questions.

## Why inspect occupancy?

All three opposite votes occurred on DAM04 at ticks [2,432](../../output/Tidal-Camera-Lab.html#dam04-2432), [2,560](../../output/Tidal-Camera-Lab.html#dam04-2560) and [2,688](../../output/Tidal-Camera-Lab.html#dam04-2688). At each vote the two branches agreed on completed passages. At 2,560 both found four vehicles on average. The image pipeline assigned one to the receding direction and three to oncoming traffic. The local reference had all four receding. Those three votes were one continuous episode.

## Follow-up specified after seeing these errors

Test a small change for stationary tracks. Keep a direction after moving at least 5 m (half the gate distance) along the road with a speed above 0.14 m per tick, the tracker's existing directional threshold. Replace the direction **only for slow observations** with that last supported direction. Expire direction with the local track. Use the original fallback until motion is established. Keep detections, matching, line crossings, vote code, timing and all other observations fixed.

Check the five development clips separately from the ten prior test clips. Compare absolute directional stock error per poll and direction, correct and wrong requests, misses, extras and all altered votes. Include both blind views and report regressions. Use the existing game rule as the reference on both sets. This is exploratory and cannot validate a new deployment on the same cities. Keep the installed detector, control rule and all official scores unchanged.
