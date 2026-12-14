# Measuring speed and reopening a lane

The non-image trial uses the original four strips, native passenger cars, request log and controller. Each run measures a fixed 2+2 road and a reversible road at the same time. The articulated barrier has a 416-frame movement budget. The original truck has 576. Earlier opening can reduce the entrance queue. This comparison cannot establish a physical speed for either machine.

## Two independent issues

1. **Position refresh.** The 2.0 detector estimated speed from adjacent positions. In the instrumented 2.1 repeat, all 28,958 measured intervals between position changes in the central 140 metres were 16 simulation ticks long. Replaying both estimators on the same measurements produced 168,041 false stopped samples out of 179,249 station samples under the one-tick rule. The comparison assumes the 16-tick measurement as reference. Twelve of 528 two-station proposals differed. Replaying proposals cannot recover the unobserved trip outcomes.
2. **Vote age.** A separate 2.1 release check returned to 2+2 at tick 5,083. A recommendation from tick 4,992, made while the previous move was under way, triggered a new closure at 5,084. The next vote at 5,120 would have retained 2+2. We kept the [rejected run](evidence/rejected) outside the twelve planned pairs and withdrew that build. The new guard accepts a fresh decision only on the policy clock, with a separate cancellation and restoration path. A fixed replay of the failing interval found 36 eligible stale ticks in 2.1 and zero in both the revised counter build and the optical build. See [the compiled tests](evidence/regression.json).

[Generation](generate.py) applies these two changes in a separate directory. The original [2.0 source](../src) and [2.0 report](../../../output/pdf/Tidal-Regional-2.0.pdf) remain available. In the source project the regular launcher consults the release marker. A standalone package always runs the assembly it contains. The 1.0 demonstration has a different assembly and installation directory.

## Audit trail

- [2.0 trial](../evidence/factorial.csv), [first corrected trial](evidence/factorial.csv), [speed reconstruction](evidence/velocity.csv), [rejected episode](evidence/rejected/changes.csv).
- For each repeat the audit groups samples by vehicle, recomputes crossings on both approaches and the fraction stopped, and checks the controller votes against the motion timeline. It rechecks trips and accounting against the game records, including time spent waiting at the entry.
- Every traffic profile, demand seed, mechanism and controller is matched across versions. The engine can still vary the exact spawn times and headways. Differences between runs cannot be attributed to the code change alone. The results are specific to this supplied demand.

The following checks read the recorded trials in this workspace. They require the corresponding build trees. The release comparison is written only when the dedicated launch, source checks, physical tests and scheduled repeat all pass.

```powershell
python -BS regional/show/cadence/regression.py
python -BS regional/show/cadence/tables.py --fresh
python -BS regional/show/cadence/release.py
```

To build a new 2.1.1 copy from the original source, use `python -BS regional/show/cadence/generate.py --fresh` and the build script under `build/regional/renewed/regional/show`. Recompilation can change assembly IDs. Keep the supplied releases and run journals separate.

## Verified repeat on the same demand

| Version | Two stations, articulated | Two stations, truck | Entry, articulated | Entry, truck |
| --- | ---: | ---: | ---: | ---: |
| 2.0 | 29.72% | 23.36% | 30.12% | 25.06% |
| 2.1 | 27.21% | 24.21% | 29.08% | 24.82% |
| 2.1.1 | 29.83% | 24.25% | 29.70% | 23.71% |

Each cell pools the two peaks and divides time saved by time on the paired fixed roads. In [2.1.1](evidence/repeat/rounds.csv) the game completed 4,384 trips across twelve pairs. The articulated barrier with two stations reduced the mean peak queue from 29.5 to 15 requests. Entry time fell by 173.40 frames per trip. Time on the road rose by 0.56 frames and mean time for opposing trips rose by 0.77%. [The full table](evidence/repeat/factorial.csv) includes the cost of draining and closing the lane.

A separate AM launch of the extracted [certified package](release.json) completed 200 trips per arm with a 27.39% saving. The launcher preserved the 1.0 assembly. See the [version comparison](evidence/comparison.json), [updated report](../../../output/pdf/Tidal-Regional-Results.pdf) and [2.1.1 package](../../../output/Tidal-Regional-2.1.1.zip). The existing film uses 2.0.
