# Compatibility check on the previously tested four-lane streets

This is a post-study diagnostic. We saw fewer false alarms on narrow roads, but the two extra cities had no active reference calls. Use all ten earlier test clips to check compatibility with busier traffic. These sites cannot establish performance on unseen streets.

* Compute an observation band from the static outer passenger lane centre and half its surveyed width. The five Clean Up Crew views have a half-width of 9 m. In By The Dam it is 8 or 9 m depending on site. Keep both counting lines, detector settings, timestamps and original local reference (±8.75 m) fixed. Compare original optical votes, width only, slow-track direction memory only, and both modifications together.
* Replay each on the same 391 fixed 2+2 polls. Verify the original and direction-only results against the existing logs. Recompute the reference from the independent game samples. Cross-check C# and Python. Keep all matched calls, missed calls, suggestions in the opposite direction, extra suggestions during holds, and directional mean absolute occupancy errors by city, clip and total.
* No tuning, new control, new endpoints, pooled city time estimate or exclusion. Use this replay only to inspect adverse effects and identify possible next tests. The study on two-lane streets remains separate.
