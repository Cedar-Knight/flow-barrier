# Native fixture survey and lamp bypass

The two earlier centreline runs are motion and vehicle tests. Six lamp origins fall inside the divider at rest. The candidate curve at Site 0 has two more conflicts. No new road, prop or asset is installed. All surveys use a paused copy of Fix the Traffic. Two headings per road probe six sections. Passive observers record active render calls and derive geometry inside the process. A draw call alone does not establish visibility.

## Design frozen before railF3

Use the same Site 3 eastbound channel as railF2, with the same 2,048 tick request, 4,096 tick hold input, dry policy, 57,344 tick horizon, end guards and 20 fps recorder. Change only the rail profile and its checks. Keep all failed trials and include every run in the ledger. Never loop until a favourable traffic result appears.

- Each 2 m arc station s starts at 0.30 × (1 − cos(π s / 21)) m on the donor side of the median. Use the original eased wave to move each joint to 6 m from the median. Solve axial positions for rigid 2 m links at every step. Preserve all route, parking, body and end checks.
- Measure the lower band of the shared lamp mesh between −0.5 and +1.5 m by 24 directions per resolution. A 0.4 × 0.5 m control must project correctly. Two additional off-band cubes must be clipped. Retain blank calibration attempts as failures. Round up to a 0.30 m radius only if the padded estimate fits. Use the 0.12 m divider envelope. Require more than 0.05 m between both envelopes at all 417 poses for all eight lamp sites before allowing the trial.
- Reject the bypass on any home contact in the four prior development runs. In the new trial require the full cycle, clean vehicle checks, positive borrowed-lane traversal and all existing video checks to consider a new demonstration clip. No reduction in waiting time is inferred from a motion test.
- The stock median surface and drain covers remain. This is a horizontal test of observed lamp bases. It omits terrain contact, kerbs, wheel suspension, unseen props, subpixel details and driving physics on the median. The survey is specific to this stock scene. No on-road hardware claim follows.

Rebuild using the city Python environment. Run `measure.py fixture01 --save`, `archive.py fixture02 fixture03 fixture04`, `home.py`, `fit.py`, then `fit.py fixture04`. The raw measurements stay under the run folder. The offline ledger repeats the geometry tests from the archived coordinates and counts.
