# Is it worth moving one camera?

[Run the paired viewer](../../output/Tidal-Mounts.html) · [Study plan](protocol.md) · [Every reference crossing](evidence/events.csv) · [All estimates](evidence/predictions.csv) · [Numbers](evidence/summary.json)

We revisited two night views where the detector had missed all 201 passages on the original city test. A fresh recording on **By The Dam** gave 154 passages across these two sites. Each vehicle faced both views at the same moment. Only one camera stream went into each estimate. We used the original frozen model.

| Road | High → low | Actual | Matched | Missed | Extra | F1 | Far line obscured |
|---|---|---:|---:|---:|---:|---:|---:|
| Bridge A, DAM03 | 10 → 5.5 m | 88 | 0 → 54 | 88 → 34 | 0 → 3 | 0 → .745 | 99.8% → 0.9% |
| Bridge B, DAM05 | 9 → 5.5 m | 66 | 0 → 45 | 66 → 21 | 0 → 4 | 0 → .783 | 67.8% → 4.5% |
| Other road, DAM02 | 9 → 5.5 m | 36 | 26 → 19 | 10 → 17 | 5 → 3 | .776 → .655 | 6.5% → 6.9% |

The lower angle recovered 99 bridge passages with 7 extra counts. Recall reached 64.3% and precision reached 93.4%. Across 54 complete directional windows, absolute count error fell from 153 to 48 for 153 reference passages. One final passage was outside those windows and remains in the full passage scores. The comparison road lost seven matches. Obstruction measures static scenery against lead-vehicle pixels at the far line. It is separate from traffic blocking other vehicles.

**Better counting still gave wrong directions.** Across the two bridges there were 27 complete 256-tick decisions. The engine reference requested a change 18 times. The high view always held. The low view matched 6 calls, missed 7, suggested the opposite side 5 times and made 3 extra proposals. Overall agreement, including holds, rose from 9 to 12. No city street changed direction. No travel times were estimated.

## What was held constant

The model saw a single 640 × 360 view. Height and pitch changed together. The mast stayed at the same road point, with the same 45° field of view and the same 20 and 30 m gates. We adjusted the tilt to keep the 25 m point at the same image row. These results compare placements. They cannot isolate height alone.

All 1,536 pairs shared their Unity render frame, camera reference timestamp and scene snapshot. We compared 33,477 actor pose rows between placements. The simulation thread kept running during sequential rendering. Its separately logged counter and some weather fields can differ. See the [exposure check](evidence/exposure.json). All 3,072 exposures were at night. Median spacing was 6.43, 6.77 and 7.28 simulation ticks by row. The first site was dry. Rain rose from about 0.003 to 0.6 at the second and stayed at 0.6 at the third. No image matched the original corpus by SHA-256.

The log recorded 119 unknown prefab and 10 localization messages before shutdown, with no monitored simulation errors at that stage. It recorded 21 TM:PE errors during shutdown, 4 of those after the quit request. See the audit included with the evidence. The episode is separate from the formal game trials.

## Reproduction

From the extracted evidence directory, run `python -BS regional/bridge/recheck.py` for the three paired roads. It verifies both vehicle snapshots, both time series, passage links, occlusion samples, aggregate counts and the votes. Run `python -BS regional/bridge/exposure.py` to separate render clocks from the advancing game counter. The [other city](../confirm/README.md) never entered model selection. The production mod keeps its original detector and installation.

## Which sites need a different angle?

The [single-camera check](selection-plan.md) used only the first 256 high images. Twelve responses at one line within 1,024 ticks with no intervening response at the other suggested a lower angle. Decisions were fixed before scoring the remaining 256 images. Each method started that half with a fresh tracker. No low view, vehicle label or later count influenced the placement.

| City | True second-half passages | Always high | Always low | Selected |
|---|---:|---:|---:|---:|
| By The Dam | 98 | 18 + 3 | 61 + 4 | 65 + 5 |
| Tornado Country | 6 | 6 + 1 | 6 + 0 | 6 + 1 |

Each cell shows matches + extras. The check chose the lower angle at both bridges and the higher one on the other road. On the new city it kept all three high. One site had too little evidence. The bridge sites were known failures and the new city was quiet. This supports checking both lines during installation. It gives no general success rate or travel-time estimate. The first and second halves do not constitute independent cities.

See the [interactive comparisons](../../output/Tidal-Mounts.html#siting) and [scores](evidence/siting/check.json). Run `python -BS regional/bridge/site_check.py` from the extracted evidence. The raw detector outputs can be replayed with the bundled interpreter and `regional/curb/replay.py bridge` or `regional/curb/replay.py check-sixth`.
