# Can passage counts tell us how many cars are on the road?

This is a [secondary analysis](stock_plan.md) of existing traffic. It was specified while the main study was running. These estimates did not control the game.

On the test section the true count starts at zero, with no side entries or exits. Each car that crosses the inlet increases the count by one until crossing the outlet. A missed crossing leaves a persistent error. With both directions active, the two inlets are at opposite ends. The inlet forecast still uses **two physical instruments** for a two-way estimate.

| Estimate | Two end cameras | Five-camera recordings |
|---|---:|---:|
| Cumulative in minus out, signed | 1.962 | 1.874 |
| Count difference with a floor at zero | 1.750 | 1.760 |
| End density scaled to 72 m | 0.520 | 0.550 |
| Correction towards end density, gain 0.13 | 0.630 | 0.734 |
| Inlet forecast, fixed 90-tick travel time | 0.244 | 0.332 |
| Centre density only | — | 0.707 |
| Three / five density samples | — | 0.568 / 0.574 |

Values are mean absolute errors in cars per direction. The two columns use separate runs with the same requests. Within a column every estimate uses the same exposure. The five-camera recordings let us ignore readings in software while retaining that rig's timing and traffic. Neighbouring views overlap.

* The two end cameras supplied 611 of 615 polls. Of these, 594 met the stronger quality check. The five-camera setup supplied 598 of 615, with 534 meeting that check. Across both, 21 unavailable polls account for 42 of 2,460 directional records. They are never interpreted as zero.
* The raw count difference was negative 141 times with two cameras and 62 times with five. The mean absolute errors on the last available directional samples were 3.00 and 2.87 cars. Correction reduced these to 0.31 and 0.59. Simple density was more accurate on average than this correction.
* The inlet forecast worked best on this short moving section. Its largest errors still reached 4 and 6 vehicles. Queues waiting for admission are outside the section. A red light, spillback or a new side road breaks the forecast assumptions. Entry counts alone cannot identify actual exits.
* The observer consumed only past optical aggregates. A separate evaluator checked every native vehicle crossing and both boundaries for 5,480 journeys. The first seed also allowed checks of 28,966 intervals against individual detector events. No estimate is used to assert that the road is empty.

[View the synchronized estimates](../../output/Tidal-Comparison.html#inventory) · [Forecasts](inventory/forecasts.csv) · [Reference samples](inventory/observations.csv) · [Checks](inventory/check.json)
