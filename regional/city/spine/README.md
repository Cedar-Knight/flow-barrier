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
