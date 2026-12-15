# Curb departure diagnostic • railF4

Fixed after railF3, before railF4. Run the same fresh Fix the Traffic load, site 3, dry conditions, 57,344 ticks and 4,096-tick minimum open period once. Retain the same bent divider and all previous filters. The only extra rule targets the reverse path-search step from car slot 5 to sidewalk 1 for passenger-compatible requests on the four temporary road variants. Count tests apart from game requests. Keep existing paths and vehicles. No teleport, despawn or forced opening.

**Reason.** A hatchback in railF3 reached car slot 5 from outside the carriageway and its body envelope overlapped the stationary rail in two intervals. A vehicle's assigned lane alone cannot exclude this movement. A search filter can miss an existing reservation or a direct spawn.

**Readbacks.** Check all four links on both sides before changes, after each state transition and on restoration. Count rejected arrival and departure steps separately. A positive test probe alone gives no evidence of a real search decline. Preserve the first adverse outcome, including a cancellation. Do not retune the same run.

**Admission for a demonstration.** Require continuous native lane use across all four links while reversed, recovery of through traffic after restoration, complete movement and clearance checks, no body overlap, no opposing overlap, lamp clearance, correct access readbacks and an observed game rejection for each active filter. Preserve negative results. A single clean run cannot establish prevention, service quality or traffic benefit.

**Cost.** Extra restrictions can displace trips and change who enters the road. Report the count of rejected search steps. These are not unique people, trips or lost visits. The comparison with railF3 is descriptive only. Do not use this intervention as evidence of a delay reduction. Require a matched access control and origin/destination accounting before any efficiency test.

Command arguments for Run.ps1 with a new run ID

    -Mode Street -Player Graphics -Speed 1 -Film -CaptureRate 20 -Site 3 -Request 2048 -Hold 4096 -Frames 57344 -Eligibility Civil -Drop 384 -Separate -Repath -EndSignals -Gap -Drain -Dry -TurnLimit -Rail -Channel -LaneRefresh -Centre -ArrivalGate -EndGuard -Bow -DepartureGate
