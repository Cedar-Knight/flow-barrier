# Four-link divider test

This is a separate engineering study on the 328 m street in *Fix the Traffic*. The traffic comparison and the early films used the lane controls alone. No barrier was present in those runs.

## Motion and guard

[build.py](build.py) prepares a private configuration of the existing [rigid link solver](../../show/src/Articulation.cs). The site has 136 links, 137 pins and 28 m clear of each junction. The configured travel takes 416 accepted steps. Both ends start before the middle. The model follows the measured road height. It has no tyre-force model. The fixed raised median remains part of the stock road.

Keep the route, vehicle, parked vehicle and unknown-state checks. Require another path scan before **each** movement step. Any candidate box within the whole lateral sweep vetoes that step. A hold preserves the mechanical position and clears the waiting clock. Only a fresh protected wait permits further travel. The latch at the destination precedes the change in direction. Keep the lane closed for the final position check. Decline the run on **any** logged overlap, including while stationary. A projection of the full vehicle envelope can overstate contact. A quiet screen is limited to sampled poses in the game.

## Curb changes

The broad segment update in the first experiments can trigger a city parking refresh. In `line01` all 35 monitored donor-side slots disappeared within 32 ticks of withdrawal. `-LaneRefresh` updates the lane definitions, render state, lane connections and TM:PE graph after fencing path searches. The road width, kerbs and buildings stay in place. A second census checks both sides before, one tick after and 32 ticks after each of the six transitions. Match slot, model and owner. Reject loss or a displacement above 0.10 m at the first tick. Report the later samples even if an ordinary parking event has intervened. Keep the existing parking-offer policy as a separate experimental switch. See [channel access](../channel/README.md).

## Follow-up geometry

The first profile starts 2 m from the road centre, with a 4 m stroke. After inspecting the stationary clearance samples from `rail01`, `line01` and the first withdrawal in `line02`, test a second start 1 m from centre with a 5 m stroke (`-Inset`). Both end at exactly 6 m from centre, midway between the two lanes in the donor carriageway. The screening radius stays 0.12 m. The wider sweep is fully guarded. This adjustment may improve the starting clearance. It cannot resolve crossings of the final divider by traffic heading for the kerb.

For new trials, record the game's parking, arrival and pending-path bits and the first and fourth native targets at all active contacts and every eight ticks below a 0.50 m margin. These diagnostic reads have no route or motion authority. The parked census, exposure check and [independent position reconstruction](../road/articulated.py) still apply. A recorded target alone cannot establish a visit to a building. Keep each failure alongside any later successful run.

## Pending curb arrivals

After the first five-metre run with the passenger access filter (line04), a vehicle with an arrival target still crossed a stationary intermediate pose. Test an extra veto on that same eastbound specification with `-EndGuard`. Use the extra test on both legs before any travel and at every moving step. A ready path whose final unit ends in slot 5 of any of these four segments contributes to pending clearance. Take all offsets and every owner. Do not change its route, the body screen, the required hold, or the rule that any static contact also disqualifies a run.

A pending arrival cancels an armed move and restarts the standard dwell. The separate intent and terminal logs distinguish solver work from the added veto. Recompute them with [terminals.py](../road/terminals.py), then apply the full tick and envelope checks. A path can expire before arrival, new paths can appear in motion, and an unowned path can keep the strip closed. Measure those limits in the actual trial. This gate cannot certify future vacancy. It is independent of the request logic. Keep the prior three paired arms unchanged.

The same run later showed a parking manoeuvre at tick 45,061 against the restored starting position, 1 m from the centre. For the next trial use `-Centre -EndGuard` on the same four links. The new start is the road centre, the same end remains 6 m out, and the transfer still takes at least 416 steps. This expands the screened area. The existing raised median remains in the game, so the wheels and moving fence demonstrate kinematics only. Keep both vetoes and check the whole 49,152-tick run including all post-return ticks. Evaluate the combined design as an engineering trial. It cannot isolate the effect of either change or show that new road capacity saves time.
