# A count can improve without a better lane decision

[One-page results](../../output/pdf/Tidal-Camera-Check.pdf) · [Analysis plan](plan.md) · [Decision log](evidence/polls.csv) · [All scores](evidence/comparison.json) · [Bridge recordings](../../output/Tidal-Mounts.html#siting)

We chose a height using only the first 256 high images at each of nine sites. We then restarted tracking and voting with image 256, counting images from zero. The [original screen](../bridge/selection-plan.md) chose a lower angle on both bridges and kept all seven other cameras high. One of those seven had too little evidence. The controls received one feed per decision.

| Site | Polls | Reference requests | High, correct + extra | Low, correct + extra | Selected, correct + extra |
|---|---:|---:|---:|---:|---:|
| Two bridges | 25 | 5 | 0 + 0 | 1 + 1 | 1 + 1 |
| Other road | 15 | 6 | 6 + 0 | 1 + 0 | 6 + 0 |
| Tornado Country | 32 | 0 | 0 + 13 | 0 + 4 | 0 + 13 |
| Alpine Villages | 29 | 0 | 0 + 0 | 0 + 0 | 0 + 0 |

All 101 poll times per placement rule were usable. All active calls on the bridges came from Bridge A. At the lower angle the one correct call and one extra left total agreement unchanged at **20 / 25**. In the same half, the earlier passage test matched **47 of 76** bridge crossings at the low angle and none at the high angle. More matched cars did not yield reliable decisions.

* The reference and the camera use the 128-tick game rule with a fixed 2+2 starting state. The [earlier count study](../bridge/README.md) uses different windows and the full recordings. In this second-half replay there were no opposite-side calls. Four of five active calls on the two bridges were missed at the selected angles.
* On the other road, keeping the earlier direction of slow tracks cut correct calls from six to four and added two false calls. On the two bridges, using both that memory and the mapped width lost the only correct call. On the quiet streets, applying both changes removed all 13 false calls without testing a peak. These are material counterexamples to enabling the experimental changes everywhere.
* This was specified at `bb19ba2` after the original recordings and the other follow-ups. The nine sites were known. No second live camera was used in a decision. The two heights test alternative installations on the same vehicles. No new street intervention or time saving is inferred.

## Verification

In the extracted numerical archive, run `python -BS regional/commission/assess.py`. It checks the choices, matching actor snapshots, clocks, votes, stored results and every disagreement. The original run also compared 808 C# policy evaluations with the Python result, including the reference at both heights.

The extracted mod's interpreter can independently replay the camera feeds with `engine/python.exe -I -B regional/commission/observe.py`. Run it from the evidence directory with the interpreter's full path. It uses cached detections, mount clocks and static lane widths. The scoring process reads the vehicle labels only after calculating the image votes.

The [local storage record](evidence/storage.json) lists the 54 synthetic mask layers used in these three follow-ups. Transparent NTFS compression reduced allocated space from 19,110,297,600 to 962,191,360 bytes. The script in `build/regional/preserve_pairs.py` checked file identity and per-layer SHA-256, and reproduced the interleaved mask hashes, RGB, pose and removal-check hashes from acquisition. The raw layers stay local.
