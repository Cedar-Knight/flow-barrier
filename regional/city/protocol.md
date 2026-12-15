# City road test protocol

## Scope

This phase tests one scripted lane and the ability to measure local costs. It does not use a camera to request a lane. The test does not estimate travel savings for an automated controller.

The built-in *Fix the Traffic* scenario is reloaded in a new process. No cars are spawned, teleported or removed by the experiment. The stock vehicle simulation and TM:PE choose routes. Every attempt retains its outcome, including a request which never moves. The 1.0, 2.1.1 and 3.0 demonstrations remain separate.

## Pilot and follow-up

The initial full exchange on links 35778, 5620, 35006 and 2739 was paired with a fresh run at the same simulation frames. The traffic, game calendar and rain intensity diverged. This pilot is retained as a descriptive case. A higher opposite-direction near-stop share and long waits for old bookings motivated the two checks below. These are follow-up hypotheses.

This protocol was written on 15 December 2026 at 23:50 in Beijing, before starting the dry pairs. No sample size is presented as adequate to estimate a citywide effect.

| Order | Run | Assigned condition |
|---:|---|---|
| 1 | dryC1 | Original 2+2. No lane withdrawal. |
| 2 | dryT1 | Request one additional lane towards node 24701. |
| 3 | westT1 | Request one additional lane towards the signal at 17368. |
| 4 | westC1 | Original 2+2. Use the same orientation in the observer as westT1. |

Both directions use the same signal calendar in physical space. The arm order at 17368 is 16012, 16519 and 35778. The other end has no manual light. The first pair starts with control and the second with intervention. A run may be repeated to diagnose a failure. Any such repeat receives a new name and a separate result. The first verified dry pair in this list is the proposed replay, regardless of whether the comparison favours the intervention. If no dry pair passes, the historical pilot is identified as such. A live graphics recording is an independent run.

## Schedule and measurement

- Read the initial vehicle roster and motion on the first simulation callback. Preserve the 1,024-tick warmup and measure differences again at tick zero. Compare stock scenario, simulation frame, road and lane identifiers, day frame and phase schedule. Report calendar drift and differences in the loaded and post-warmup populations separately.
- Hold rain, fog, cloud cover and ground wetness at zero in the private scenario. Record each pre-adjustment value, weather target and readback from warmup through the last frame. A nonzero pre-adjustment value is disclosed. Do not change the user's options. Restore the manager fields before release.
- Use 32,768 observed ticks. Request at 2,048. Wait for the first eligible pair of scans. Simulate a missing clearance signal for 384 ticks from withdrawal. Require the protected waits on both transfers. Maintain the loan for at least 6,656 ticks. Then reject new path extensions into the borrowed lane while old bookings clear. Keep the original path, body and occupancy vetoes in force.
- Compare the full timeline, including the two transfers. Also compare the actual open interval and the period before the first withdrawal, always at identical simulation ticks. Report the fraction of vehicle samples below 0.10 engine speed in the city, corridor, receiving and donating directions and adjoining arms. Count unassigned direction separately. The sign convention is trial minus control. A negative difference means fewer near-stop samples as a share of that population.
- For the four straight links, measure passage between two lines 24 m inside the ends of the selected lane. Check 16 m and 32 m as sensitivity cases. Use all assigned lanes. Require the same vehicle lifetime, continuous eight-tick sampling, correct segment order, no reverse motion over 1 m per step and no excursions beyond 9.5 m from the road centreline. Interpolate within a single observation interval at either line. Report entries, finished and unresolved passages. Summarise elapsed ticks only for continuous passages. These times exclude the junctions and approach queues.
- The main test is a completed, independently audited exchange and return, including route and real-use evidence. Record an adverse change in either direction even if the operation passed. Do not attribute variation between single reloads to a lane effect. No demand seeds are claimed to match.

## Reproduction

The flags below assume an idle local game, the installed dependencies and a new run name on every invocation. The guarded launcher owns background isolation and the game-only mute. See [the lab notes](README.md).

~~~powershell
$shared=@{Mode='Street';Player='Headless';Site=3;Frames=32768;Request=2048;Hold=6656;Drop=384;EndSignals=$true;Gap=$true;Dry=$true;Eligibility='Civil'}
& ./regional/city/Run.ps1 @shared -Name dryC1 -Shadow
& ./regional/city/Run.ps1 @shared -Name dryT1 -Repath -Drain
& ./regional/city/Run.ps1 @shared -Name westT1 -Repath -Drain -Reverse
& ./regional/city/Run.ps1 @shared -Name westC1 -Shadow -Reverse
~~~

Keep launch attempts sequential. A failed isolation or mute check must be resolved before the next experiment.
