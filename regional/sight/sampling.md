# Can a camera process fewer frames?

This is an exploratory test of computational cost. We designed it after the first live runs and before trying the alternate frame schedules. The live policy, primary plan and outcomes stay fixed. We use the two first-seed sessions with saved RGB, 12 comparisons, 27 local streams and 19,203 frames. Both cameras in a pair and all five in an array use the same rule independently. A site that sees a vehicle does not wake another camera.

Replay the cached per-image detector outputs at the original pose and clock. Compare four schedules.

* **All** sends every frame. Reproduce every non-timing aggregate returned to the game, the event counts and the actual votes before scoring alternatives.
* **Even** and **odd** send alternate frames. Use both phases because the starting frame can matter. Report each separately.
* **Quiet** skips one exposure when the preceding two processed exposures have no candidate in the tracker's road band, there is no live track, and the current exposure comes within eight ticks of the last processed one. This is half the tracker's 16-tick association limit. Check the clock before running the next detector. Never skip two in a row. Resume the full stream as soon as a candidate appears. This is a test of conservative duty cycling. It does not certify an empty road.

The only inputs to a camera are local detector results, mount geometry and the camera clock. Each tracker starts empty. Pass the same original times through the code used in the game, with consecutive packet numbers. Report calls retained and independent, one-to-one event scores at the same 12-tick and 2.25 m tolerances. Each passage is scored once per instrument. Compare estimated actions with the original physical replay, including holds and misses, at open polls between 128 and 5,248. Keep the recorded actuator state and latest delivered exposure as hard limits. A skipped packet leaves the previous observation in place, subject to all normal staleness tests. A missing stamp supplies no observation. Never use the inferred time saved to supply a later packet.

The experiment cannot reconstruct a new game trajectory, actual power use, the delay of a differently loaded processor or a new travel time. The single recorded seed does not support a general accuracy claim. The arrays and local views have different numbers of passages, so show each layout as well as the pooled comparison. This diagnostic cannot select a new shipping rule.
