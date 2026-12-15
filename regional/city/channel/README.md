# Channel and curb tests

These optional experiments follow **rail01**, a failed geometry screen. They are outside the three predeclared comparisons. They cannot replace a failed trial in the study. Every run reloads the stock scenario. No extra capacity or simulated participants are injected.

The first rail moved 416 steps each way. Two steps were vetoed and retried. Four native drivers traversed the reversed lane. The audit still rejected the run. Two users lacked a verified entry. The interference screen found three vehicles at the divider. See [the event ledger](../evidence/street/rail01/rail_contacts.csv).

| Case | Independent observation | Follow-up test |
|---|---|---|
| SUV 14654 and station wagon 6671 | Both last followed slot 5 toward slot 1 on 35006 and ended at the curb. Body rectangles crossed the divider while parking. | Temporarily decline new roadside offers on this side during the transfer and loan. Track offers, existing records and occupied stock. |
| Ambulance 7910 | The path changed from 10957 to 193821. The recorded slots were 5, then 7 on 5620, then 5 on 35778. Its lifetime continued through the horizon. | Keep the donor lane connected longitudinally at all three intermediate nodes. Check the routing snapshot, all approaching services and physical overlaps. |
| Additional partial user | Lifetime 5738 entered the lane after segment 35778. | Keep the loan separate throughout the strip. |

## Reused mechanisms

- `-Channel` uses the [TM:PE lane connector manager](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Manager/Impl/LaneConnection/LaneConnectionManager.cs). Keep 5 to 5 westbound, 7 to 7 eastbound and both choices between 4 and 6 eastbound. Check the six links per node every 32 ticks and verify the route graph before, during and after the loan. Existing junction rules must be unchanged.
- `-CurbFreeze` intercepts the stock roadside offer at the end of the search. It can only reject a successful new offer in the surveyed curb area, starting at withdrawal and ending at restoration. It leaves alternatives to the game. The [TM:PE parking manager](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Manager/Impl/ParkingRestrictionsManager.cs) can relocate existing vehicles when changing segment permissions. The experiment leaves those permissions unchanged. Check actual stock and turnover. New offers can affect parking outcomes and demand.
- No user save or global configuration edits. The internal gates use the native [TM:PE path finder](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Custom/PathFinding/CustomPathFind.cs) and the existing reverse search gate. Neither a route graph nor an approval by a connector is accepted as proof that drivers obey the geometry.

The two switches can run independently on top of `-Rail -TurnLimit`. The first combined run checks fit. The result stays exploratory. A benefit study needs matched curb policy, signals and initial conditions in both arms. An unobserved emergency event in one run cannot establish priority access.
