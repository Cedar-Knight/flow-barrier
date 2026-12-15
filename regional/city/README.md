# Tidal · City lab

This lab runs a disposable copy of **Fix the Traffic** in the locally installed Cities: Skylines. The city, road meshes, cars, drivers, path finder, signals and UI come from the game and installed mods. The experiments do not save a city. The older [3.0 demonstration](../sight/README.md) uses a different test road.

## How to read the evidence

- [Two untreated runs](evidence/aa/summary.json) measure run-to-run variation. The two recordings in the [traffic layer](evidence/view/maps.json) both have lane control off. Their common horizontal axis is the simulation frame, not the calendar or wall clock.
- The base layer scores 256-tick windows every 128 ticks. The city figure counts all active road-vehicle samples. A near-stop means raw engine speed below 0.10. For the map, the current lane slot must exist and its polyline must be within 4 m of the vehicle. Fewer than eight accepted samples leaves the road grey. Repeated samples from one stopped car count as time spent.
- [Road trials](evidence/street/attempts.csv) use a scripted request. Each row retains the final state, follow-up on rerouting, and the strongest available evidence of real travel. A completed data file can describe an unsuccessful test. No vehicle is generated, removed or moved by the test code.
- [Camera timing](evidence/eyes/blocks.csv) measures images, coverage, result age and simulation speed. [Camera accuracy](evidence/eyes/accuracy.csv) compares the resulting observations to a separate eight-tick planar reference. The reference does not label visibility or provide a runtime decision input.
- [Candidate streets](plan/streets.csv) and [camera poses](plan/poses.csv) are proposals. Observed positions from a previous survey helped shortlist the roads. No cross-map generalisation can be inferred from this scene.

## Isolation

Use [Run.ps1](Run.ps1) with a new name for each background trial. The launcher refuses to start over another game session. The local Steam client must already be running. Each trial starts a fresh process and reloads the stock scenario. Reusing a process across the two arms would require a verified reset of the simulation, route queues, static mod state and camera history. Only the within-run camera sweeps share a process.

The launcher tests a [separate Windows desktop](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-createdesktopw) with a helper, then sets [the process desktop](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/ns-processthreadsapi-startupinfow). It never switches the input desktop. It records the game's foreground and ordinary desktop window counts, process CPU, memory, and the local save file names, sizes and timestamps before and after launch. The save check compares metadata.

Only a rendering session with [a single matching PID](https://learn.microsoft.com/en-us/windows/win32/api/audiopolicy/nf-audiopolicy-iaudiosessioncontrol2-getprocessid) qualifies. [Session notifications](https://learn.microsoft.com/en-us/windows/win32/api/audiopolicy/nf-audiopolicy-iaudiosessionmanager2-registersessionnotification) wake a scan. Polling backs them up. The player also pauses its listener and mixer in this process. Session gains and the system master control are left alone. The original mute flags are restored and read back. Early builds restored at simulation shutdown. Starting with view05, restoration follows process exit. The logs verify software state. Pre-mix peaks cannot establish audible speaker output.

## Road test

The original 2+2 medium road keeps its lane IDs. Two contiguous segments share a controlled inner lane. Private templates withdraw it, invert it while closed, open it as 3+1 and return it. Shared prefabs and other streets retain their lane definitions. Road paint and the built-in median remain static in this timing test. Coloured guides show the measured lane.

Every protected tick checks moving vehicles, parked vehicles and the currently assigned slot. Every 32 ticks the guard examines retained path units, including positions possibly behind a car. Unknown, pending, occupied or reserved results veto movement. After two clear scans the controller waits 416 ticks before inversion and 128 before release. A one-tick obstruction aborts the current wait. The 384-tick fault starts after the withdrawal scan, so 383 later protected rows show the missing signal. A cancelled request can reopen in its original direction only before inversion.

Native AI may replan an upstream vehicle. The stricter tests require a stable target, stable booking and at least 8 m of motion over 128 ticks. Follow-up covers 256 ticks. A lost vehicle never counts as an arrival. Early tests included service vehicles. The current launcher excludes health, police, fire and disaster-service vehicles and either emergency flag.

The optional [CitiesHarmony](https://github.com/boformer/CitiesHarmony) filter applies only to the private borrowed templates on the listed links. It tests nearest-lane endpoint selection separately from [pedestrian transfers in TM:PE](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Custom/PathFinding/CustomPathFind.cs). Probes are excluded from natural trips. The fixed signal treatment uses the installed [TM:PE signal manager](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Manager/Impl/TrafficLightSimulationManager.cs) on existing junctions. One approach runs for 320 ticks after 96 ticks of all red. A separate 160-tick walk phase follows another 96-tick clearance. The paired control uses the same schedule without a loan.

### Evidence thresholds

A linked traversal requires an independently tracked lifetime, the same positive path ID at each paired body and vehicle observation, an assigned slot within 1.35 m, measurements on every segment, at least four samples, entry and exit in the outer quarters, and at least 68% longitudinal coverage. Gaps above 80 ticks or backward steps over 1 m fail the through check. A linked crossing additionally needs aligned movement and both external turns in the lane graph. Four-tick witness records and eight-tick city samples are joined at common times.

The expanded overlap screen tests oriented body rectangles every tick, including the ends of articulated vehicles. It groups tractor and trailer and keeps the closest approach per root pair and orientation. Opposing means a heading dot product below −0.5. Counts of overlapping pair samples and counts of affected pairs answer different questions. The game can also produce overlaps during unmodified traffic. A screen pass is bounded to the observed interval and vehicle set. It does not prove collision freedom.

## Local verification

The launcher resolves the local game assemblies, TM:PE, CitiesHarmony when requested, and the pinned vision worker for image tests. The graphics runs render on the GPU and use [framebuffer readback](https://docs.unity3d.com/560/Documentation/ScriptReference/Texture2D.ReadPixels.html). GPU batching checks [texture copies](https://docs.unity3d.com/560/Documentation/ScriptReference/Graphics.CopyTexture.html) against the direct path. Positive [capture rates](https://docs.unity3d.com/560/Documentation/ScriptReference/Time-captureFramerate.html) can slow the simulation. A value of zero tests normal frame pacing.

From the repository root, these checks do not launch the game.

```powershell
& .\.venv-tidal-vision\Scripts\python.exe -B -m unittest discover -s regional/city/checks
& ./regional/city/checks/Quiet.ps1
& ./regional/city/Run.ps1 -Name compile -CompileOnly -Mode Street -Site 1 -Separate -EndSignals
```

Raw per-run logs, framebuffers and private binaries are kept under `build/regional/city`. The repository retains compact audit records and source. The fixture suite checks rejection behaviour on deliberately altered inputs. Only files from completed game observations contribute measured traffic values.
