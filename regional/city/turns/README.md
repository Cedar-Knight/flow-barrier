# Junction follow-up

This exploratory test was defined after two opposing overlap flags near the west entrance. It is separate from the [three paired comparisons](../protocol.md). It cannot replace them, enter the estimate of a citywide effect or change the choice of pair for playback.

## Hypothesis

Released traffic from side segment 16519 may sweep across a stationary vehicle at the stop line on segment 35778. Both flagged entries used lane 45197 into lane 39395. Removing that turn should leave at least one usable straight approach while reducing this specific conflict. The signal schedule already separates incoming approaches. It cannot move a vehicle waiting at the opposite stop line.

## Treatment

In the disposable copy of *Fix the Traffic*, accept only the lane and endpoint IDs already observed on the four-link test road. Reject any pre-existing connector at node 17368. Use [TM:PE's lane connector manager](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Manager/Impl/LaneConnection/LaneConnectionManager.cs) at the transition into 3+1. Preserve both outbound lanes in each existing direction. Verify the maintained edge set and the state of the original U-turn rule. An implicit U-turn edge can disappear from the routing graph when the four explicit connectors replace default turns. Record that difference as a limitation. Never add a new U-turn permission. Release only the connectors owned by this test after the borrowed slot closes. Keep the endpoint and reservation guards, phase plan and protected waits.

The first diagnostic attempt, `turn01`, uses the same 32,768 ticks as `dryT1` with the additional `-TurnLimit` flag. Scope is a single direction at node 17368. All attempts are retained, including refusal before borrowing. Further changes and runs are exploratory.

The independent check expects every 32-tick readback, a before, during and after transition graph, no observed loan users from the excluded side and at least one complete crossing with the straight approach. The ordinary controller and movement checks still apply. No negative screen can establish collision freedom, and fewer conflict opportunities may follow from fewer users. Report the number of users alongside screen results.
