# Can a camera process fewer frames?

This is an exploratory test of computational cost. We designed it after the first live runs and before trying the alternate frame schedules. The live policy, primary plan and outcomes stay fixed. We use the two first-seed sessions with saved RGB, 12 comparisons, 27 local streams and 19,203 frames. Both cameras in a pair and all five in an array use the same rule independently. A site that sees a vehicle does not wake another camera.

Replay the cached per-image detector outputs at the original pose and clock. Compare four schedules.

* **All** sends every frame. Reproduce every non-timing aggregate returned to the game, the event counts and the actual votes before scoring alternatives.
* **Even** and **odd** send alternate frames. Use both phases because the starting frame can matter. Report each separately.
* **Quiet** skips one exposure when the preceding two processed exposures have no candidate in the tracker's road band, there is no live track, and the current exposure comes within eight ticks of the last processed one. This is half the tracker's 16-tick association limit. Check the clock before running the next detector. Never skip two in a row. Resume the full stream as soon as a candidate appears. This is a test of conservative duty cycling. It does not certify an empty road.

The only inputs to a camera are local detector results, mount geometry and the camera clock. Each tracker starts empty. Pass the same original times through the code used in the game, with consecutive packet numbers. Report calls retained and independent, one-to-one event scores at the same 12-tick and 2.25 m tolerances. Each passage is scored once per instrument. Compare estimated actions with the original physical replay, including holds and misses, at open polls between 128 and 5,248. Keep the recorded actuator state and latest delivered exposure as hard limits. A skipped packet leaves the previous observation in place, subject to all normal staleness tests. A missing stamp supplies no observation. Never use the inferred time saved to supply a later packet.

The experiment cannot reconstruct a new game trajectory, actual power use, the delay of a differently loaded processor or a new travel time. The single recorded seed does not support a general accuracy claim. The arrays and local views have different numbers of passages, so show each layout as well as the pooled comparison. This diagnostic cannot select a new shipping rule.


## First replay

| Schedule | Inferences | Matched passages / 4,932 | Usable open polls / 402 | Correct changes / 17 | Extra changes |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 19,203 | 4,224 | 391 | 16 | 0 |
| Even | 9,610 | 1,572 | 188 | 2 | 2 |
| Odd | 9,593 | 1,548 | 187 | 3 | 5 |
| Quiet | 19,203 | 4,224 | 391 | 16 | 0 |

The low-score gate admitted at least one candidate in every image. Quiet never triggered. A candidate is only a possible detection. Blindly dropping half the images cost most of the matched actions. With five cameras, only 7 or 3 of the 100 open polls remained usable under alternating frames. All four changes were missed in both cases. That same replay still agreed on 96 of 100 polls because most polls required no change.

## Additional rule after reviewing the first replay

We added one follow-up after seeing that Quiet made no savings. Keep its eight-tick cap and one-skip limit. Instead of requiring no low-score boxes, require two consecutive processed frames with **no local track**. The live tracker itself starts tracks only at its normal high threshold. Continue to use all its current tracks, including newly started and temporarily unmatched ones. This post hoc variant uses the same histories and will be reported separately. It cannot change the original observations or the released controller.


[The follow-up](field_rate/outcome.json) processed 18,815 images, saving 388 calls (2.02%). It matched 4,217 passages and 15 of the 17 reference changes with no extra change. In the five-camera morning run at tick 3,840, it suggested keeping 3+1 when the actual controller and physical replay both requested a return to 2+2. The other layouts preserved their open votes in this one seed. For 2% fewer model calls, that lost return is a poor trade here. Tidal Sight keeps the full input rate.

[The original schedules](field_rate/feeds.csv) and [additional schedule](field_rate/idle-feeds.csv) retain the exact indices used. Fields in the associated event and poll tables identify the passage, delivery stamp and reason. Run `python -BS regional/sight/rate_check.py` to independently reconstruct maximum one-to-one matches from the tables. For end-to-end tracking checks from cached proposals, use `regional/sight/sampling.py` as described in [the study guide](README.md). The initial four result tables and the full test definition preceded the additional run. Their numerical values were checked unchanged when adding the last schedule.
