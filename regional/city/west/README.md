# Westbound entrance check

This is an exploratory follow-up to `westT1`. Results here cannot replace the chosen A/B replay or be used to claim a gain. The full baseline protocol remains [unchanged](../protocol.md).

Of 19 westbound passage entries during the original opening, only two had a direct turn into the reversed lane. The other 17 used an outer approach with no such edge. Both upstream arms can reach both approach lanes. Adding a long diagonal from the outer lane would cross the ordinary inner path. The narrower test retains the existing edge from inner lane 43794 to 65336, removes other choices from that one source temporarily and leaves the outer lane 136221 unchanged. No individual trip, speed, destination, spawn or route buffer is assigned. The original geometry includes a divided road. The desired route still crosses the centre at the junction.

Use [the installed TM:PE lane connector manager](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Manager/Impl/LaneConnection/LaneConnectionManager.cs) on the disposable copy. Reject existing connectors. Add the single edge after the loan opens. Inspect it every 32 ticks and release it at the **request** to return so that ordinary approaches remain available during the reservation drain. Preserve the U-turn setting and disclose the loss of alternative turns during the loan. Keep the original gate and return checks. Verify the before, open and restored graphs. Test this arm with no rail, since the four-link rail is surveyed only for the other direction.

- First attempt `inlet01` uses the conditions of `westT1` with `-WestInlet` and a hold of 11,008 ticks. The longer observation may itself change uptake. A separate reference with the same hold and no connector is desirable if use is observed. These are feasibility checks only.
- Account for actual approaches including those without a full passage. Separate earlier reservations and new arrivals where possible. A route probe alone never passes the test.
- The primary result requires at least one fully linked inner-lane passage, absence of wrong-way operation, an unchanged outer approach and a completed restoration. All earlier guard, follow-up and opposing-body checks still apply. Record missing or conflicting evidence even on a failed attempt.

## Rotated divider follow-up

Use the original medium-road lanes and two new controls consistently on the follow-ups. The lane-only refresh and two-sided parked-car census are additional checks after the earlier curb losses. Keep these changes in the longer reference too. Report this revision to the setup separately from the original `westT1`.

In the eight-tick record of `westT1` over 32,768 ticks, 24 vehicle lifetimes had a slot 5 to sidewalk 1 path step on these four links. Zero had the corresponding slot 4 to sidewalk 0 step. A step indicates an intended route only. These counts motivated a separate westbound hardware test, conditional on the inlet results.

- Reverse the slot order to 2739, 35006, 5620, 35778. Recheck the junction ends and all lane IDs. Keep both normal westbound lanes, restrict the new westbound lane 6 to through traffic and retain lane 4 in the donor direction. Keep the same 18 internal connection checks, turning the complete arrangement by 180 degrees. Use the 5 m [inset stroke](../spine/README.md) on the opposite carriageway.
- Retain the same body screen and route waits in rotated coordinates. Test active and parked vehicle boxes for the entire movement envelope, including while stationary. Keep all ordinary donor curb access in this version. Review the orientation and 3D length of every link from world coordinates. The angled player camera may turn to keep new traffic running toward screen right.
- Candidate `westRail1` lasts 49,152 ticks. Test a film version separately if useful. The inlet, divider run and paired traffic trials answer different questions. A selected case cannot replace either arm of a fixed comparison.
