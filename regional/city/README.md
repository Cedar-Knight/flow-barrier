# Tidal · City lab

This lab runs a disposable copy of **Fix the Traffic** in the locally installed Cities: Skylines. The city, road meshes, cars, drivers, path finder, signals and UI come from the game and installed mods. The experiments do not save a city. The older [3.0 demonstration](../sight/README.md) uses a different test road.

Open the [offline player](../../output/Tidal-City-Day1.html) for the four recordings in the [evidence archive](../../output/Tidal-City-Day1.zip). Unpack all files first. Click a time to pause at that frame. Film 1 pairs 255 time windows with near-stop rates for the city, road and each direction. Its totals count each sample once. Film 2 shows the divider shift at 14.00 s, vehicle entry at 26.05 s and the return at 46.50 s. Select **三车同段** at 32.85 s to see three cars in the same lane. B made a westbound detour earlier. The [position check](view/passage.py) joins 280 measurements to the frame clock and leaves missing observations blank. These data are for playback only. The third and fourth films document failed tests.

[Day 1 results](../../output/pdf/Tidal-City-Day1.pdf) include the failed vehicle clearance review on page 10. The [inspection video](../../output/Tidal-City-Inspection.mp4) first shows a red marker at 46.85 s. Compare it with the [six measured positions](../../output/Tidal-City-Incident.png) and the [access ledger](evidence/street/access.md). A vehicle can make a full crossing after turning around beyond the study road.

## Open the comparison

For the precompiled local version, unpack [Tidal-City-Player.zip](../../output/Tidal-City-Player.zip) and choose **Play.cmd**. **Baseline.cmd** opens two untreated runs. **Check.cmd** verifies the local version, DLL and both input sets without opening the game. This package uses the installed Steam game, Mass Transit and TM:PE. It contains no game assets, saves, third-party binaries or Python. Read the [player guide](player/README.md). For the measured results and media without a game installation, open the separate [evidence archive](../../output/Tidal-City-Day1.zip).

Use [启动全城对照.cmd](../../启动全城对照.cmd) for an **interactive** session. The [viewer](Play.ps1) stages the selected comparison, checks the source digests and starts a temporary mod on this machine. The local Steam client, Cities: Skylines, installed dependencies and the lab's vision Python environment must be available. The interactive player leaves the user's audio setting in place. Background verification uses a different launch path.

The [selected pair](evidence/view/current.json) is the scripted pilot, `shadow05` and `long04`. Over the complete 32,768 simulation ticks, near-stop share was 16.03% and 16.77% citywide. It was 16.47% and 24.52% along the trial road. Four vehicles crossed all four links on the borrowed lane and the original direction returned. Weather, calendar time, population and subsequent vehicle behaviour diverged. The pilot had a fixed median and no articulated mechanism. The [two dry comparisons](evidence/street/study.csv) each missed a requirement of the [protocol](protocol.md). None establishes a citywide saving or autonomous control.

The player starts with full-run totals. Compare **未借道**, **换向试验** and **变化** at one camera pose. Use **查看试验路段** to approach the four segments and **返回全城** to return. **借道时段** loads a short window during the loan. **从头播放** returns to the beginning of the paired timeline. The [full-interval recording](../../output/Tidal-City-Review.mp4) spends 12 seconds on each scale. The [other A/B recording](../../output/Tidal-City-AB.mp4) shows shorter windows from the same pair. The city backdrop is paused. Its individual cars do not replay historical trips. [City](../../output/Tidal-City-Overview.png) and [road](../../output/Tidal-City-Corridor.png) stills show the full comparison. A one-road intervention can change measurements far from the trial site.

**观看移栏实录** opens the independent motion test. The three chapter buttons and **返回交通视图** use the same game UI. The [accepted rehearsal](evidence/view/cinema04/view.json) displayed 1,195 frames and sought to frames 280, 521 and 930. It took 60.607 seconds to reach the last frame, including the pause test. The 59.75-second film plays at most 20 fps. The background scene remained paused. The camera stayed enabled while the underlying scene was masked. The same 1,222 strokes returned at the same simulation tick. Mean absolute channel difference between the two road views was 0.3391 on a 0–255 scale. Interactive foreground speed is unmeasured.

The first two tests reached the last frame after 76.606 and 88.829 seconds. [One intermediate build](evidence/view/cinema03/rejected.json) disabled the world camera and caused 2,473 exceptions in the native selection tool. It was rejected. Background load varied across the four launches.

The [60-second synchronized view](../../output/Tidal-City-Cycle.mp4) puts the untreated run on the left and the scripted trial on the right. The upper row shows the city. The lower row shows the same 328 m section. Four opening seconds and five closing seconds use the full-run totals. The middle 51 seconds show every 256-tick window at a stride of 128 ticks. Only the timeline track is shortened to fit. The panel names the state at the window end. At tick 24,000 the controller stopped accepting new routes. Vehicles with existing bookings could continue until the lane closed at 28,640.

The [phase measurements](evidence/street/long04-shadow05/differences.csv) show why a comparison needs an early window. The direction giving up a lane already had a 6.41 percentage point near-stop gap before closure. The gap was 8.47 points while the lane was on loan. The direction gaining a lane had a control near-stop share of only 0.43% before closure.

The independent [street recording](../../output/Tidal-City-Street.mp4) follows the same physical road under a different script. It shows actual game frames in chronological excerpts. The city and film counts use independent vehicle histories. A parked divider can still conflict with a vehicle. Motion tests count every such tick. The [lamp survey](fixtures/README.md) separately checks objects fixed in the street. The stock central strip stands 0.30 m above the inner lanes. Wheel contact and kerb climbing remain unverified.

The [last restriction test](../../output/Tidal-City-Refusal.mp4) added a departure rule. It rejected 12,814 path-search steps, which can repeat within one trip. After 47,392 ticks of closure the lane reopened in its original direction. [Six vehicles](evidence/street/railF4/recovered.json) each moved at least 20 m on it after cancellation. [The police car](evidence/street/railF4/end_turn.csv) was waiting for a route at tick 24,136. The temporary segment value changed while its position stayed constant. The new path went from slot 4 to 5 on segment 2739. Its body overlapped the resting divider for 16 ticks.

## How to read the evidence

- [Two untreated runs](evidence/aa/summary.json) measure run-to-run variation. The two recordings in the [traffic layer](evidence/view/maps.json) both have lane control off. All pairs use simulation frames for alignment. Calendar and wall time can differ.
- The two full loggers used 1.330 and 1.392 ms per tick in the observer and reached 131.3 and 123.2 ticks/s. Two clock-only sessions used 0.002 and 0.003 ms per tick and reached 133.5 and 81.4 ticks/s. Those times describe observed overhead. Variability between loads precludes a constant speed penalty.
- The base layer scores 256-tick windows every 128 ticks. The city figure counts all active road-vehicle samples. A near-stop means raw engine speed below 0.10. For the map, the current lane slot must exist and its polyline must be within 4 m of the vehicle. Fewer than eight accepted samples leaves the road grey. Repeated samples from one stopped car count as time spent.
- The full-run [layer](evidence/view/long04-shadow05/overview.json) needs 128 samples, four lifetimes and four distinct 256-tick bins per road per arm. There are 1,193 common road segments and 29 with insufficient data. The breakdown counts changes at the displayed 0.1 percentage point resolution. On the change layer, green means lower, red higher, and grey unavailable. The blue trace identifies the reversible route. Directional values cover the four trial segments. Missing readings remain blank or marked unavailable.
- [Road trials](evidence/street/attempts.csv) use a scripted request. Each row retains the final state, follow-up on rerouting, and the strongest available evidence of real travel. A completed data file can describe an unsuccessful test. No vehicle is generated, removed or moved by the test code.
- [Camera timing](evidence/eyes/blocks.csv) measures images, coverage, result age and simulation speed. [Camera accuracy](evidence/eyes/accuracy.csv) compares the resulting observations to a separate eight-tick planar reference. The reference does not label visibility or provide a runtime decision input.
- [Candidate streets](plan/streets.csv) and [camera poses](plan/poses.csv) are proposals. Observed positions from a previous survey helped shortlist the roads. No cross-map generalisation can be inferred from this scene.

## Batch checks

Run the [batch entry point](Batch.md) for a compact result and the full local receipts. The default `review` command checks the published ledgers, recordings and both archives offline. Use `regression` for tests and playback checks, or `replay` with the [Day 1 list](plan/replay-day1.json) to rebuild results from raw records. Only an explicit live command can launch a new experiment.

## Local storage

Run `python -I -B regional/city/checks/storage.py` to list the size of eligible raw recordings. With `--apply` and optional trial names, the [storage tool](checks/storage.py) uses NTFS compression on large files from completed trials. It skips linked files, checks the original modification time and size, then compares the SHA-256 of a memory-mapped read to the original stream. Receipts stay in `build/regional/city`. This has no effect on saved games or the distributed archives. It is optional.

## Isolation

Use [Run.ps1](Run.ps1) with a new name for each background trial. The launcher refuses to start over another game session. The local Steam client must already be running. Each trial starts a fresh process and reloads the stock scenario. Reusing a process across the two arms would require a verified reset of the simulation, route queues, static mod state and camera history. Only the within-run camera sweeps share a process.

The [Day 1 session summary](evidence/quiet/summary.json) covers all 85 city launches with session telemetry. Each of 86 audio sessions was muted and restored. The 197,144 desktop samples show zero appearances on the user's desktop and zero focus transfers. The longest time from process launch to the first confirmed mute was 3.501 s, including the time to create a session. This cannot exclude a sound before the first check.

The launcher tests a [separate Windows desktop](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-createdesktopw) with a helper, then sets [the process desktop](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/ns-processthreadsapi-startupinfow). It never switches the input desktop. It records the game's foreground and ordinary desktop window counts, process CPU, memory, and the local save file names, sizes and timestamps before and after launch. The save check compares metadata.

Only a rendering session with [a single matching PID](https://learn.microsoft.com/en-us/windows/win32/api/audiopolicy/nf-audiopolicy-iaudiosessioncontrol2-getprocessid) qualifies. [Session notifications](https://learn.microsoft.com/en-us/windows/win32/api/audiopolicy/nf-audiopolicy-iaudiosessionmanager2-registersessionnotification) wake a scan. Polling backs them up. The player also pauses its listener and mixer in this process. Session gains and the system master control are left alone. The original mute flags are restored and read back. Early builds restored at simulation shutdown. Starting with view05, restoration follows process exit. The logs verify software state. Pre-mix peaks cannot establish audible speaker output.

The [historical test adapter](Run-Previous.ps1) accepts Study, Probe, Barrier, Capture and Sight, plus the Bridge, Confirm and Curb capture variants when staged. Use this adapter for background work on those versions. It checks the frozen source digest and substitutes only the guarded launch and status handling in memory. The original development scripts remain byte-identical for historical source checks. Running one of those files directly still invokes the old Hidden launcher and can show a window or play sound. Normal game and user-facing release launchers are unaffected. The old mods use the process mixer guard without the city lab's additional Unity listener checks. The adapter aborts on an unsupported source or missing guard.

```powershell
# Check the adapter without starting the game.
& ./regional/city/Run-Previous.ps1 -Profile Probe -Check
```

## Road test

The original 2+2 medium road keeps its lane IDs. The main test uses a 328 m inner lane on segments 35778, 5620, 35006 and 2739. Private templates withdraw it, invert it while closed, open it as 3+1 and return it. Shared prefabs and other streets retain their lane definitions. The original road paint and the built-in median remain in place. Separate engineering tests add a [segmented divider](spine/README.md), [internal lane connections and curb rules](channel/README.md) and [a westbound entrance](west/README.md). The archived pilot used a broad segment refresh. Later runs found a risk of disturbing parked cars, so subsequent work uses lane-only refresh and a two-sided curb census.

Every protected tick checks moving vehicles, parked vehicles and the currently assigned slot. Every 32 ticks the guard examines retained path units, including positions possibly behind a car. Unknown, pending, occupied or reserved results veto movement. After two clear scans the controller waits 416 ticks before inversion and 128 before release. A one-tick obstruction aborts the current wait. The 384-tick fault starts after the withdrawal scan, so 383 later protected rows show the missing signal. A cancelled request can reopen in its original direction only before movement. Each new divider step also needs a fresh path and swept-area check. The [opening ledger](evidence/street/wait_causes.csv) counts separate reasons every 32 ticks between withdrawal and opening. The reserved-only class requires a valid signal, no pending or unknown paths, and no current, parked or physical occupation of the loan slot. It can coincide with a separate mechanical veto. The pilot recorded 319 such checks out of 398. Every 256 ticks a separate census deduplicates vehicle IDs across path units. In 15 of the 43 censuses with reservations, multiple units belonged to one vehicle. The largest of these single-owner distances was 479.1 m to the nearest study segment midpoint. These are snapshots of path ownership. They do not imply a vehicle on the lane.

The [closure timeline](evidence/street/exchange_times.csv) includes the full wait and both movements. The entry guard can refuse an opening even though the road looks empty. A service vehicle can still own a path. On the return, a separate admission filter first prevents new searches from booking the lane. Old cars may continue until it is safe to close. The two actions have different clocks.

Native AI may replan an upstream vehicle. The stricter tests require a stable target, stable booking and at least 8 m of motion over 128 ticks. Follow-up covers 256 ticks. A lost vehicle never counts as an arrival. Early tests included service vehicles. The current launcher excludes health, police, fire and disaster-service vehicles and either emergency flag from requested reroutes. These vehicles remain part of the clearance checks.

The optional [CitiesHarmony](https://github.com/boformer/CitiesHarmony) filter applies only to the private borrowed templates on the listed links. It tests nearest-lane endpoint selection separately from [pedestrian transfers in TM:PE](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Custom/PathFinding/CustomPathFind.cs). Probes are excluded from natural trips. The fixed signal treatment uses the installed [TM:PE signal manager](https://github.com/CitiesSkylinesMods/TMPE/blob/master/TLM/TLM/Manager/Impl/TrafficLightSimulationManager.cs) on existing junctions. One approach runs for 320 ticks after 96 ticks of all red. A separate 160-tick walk phase follows another 96-tick clearance. The paired control uses the same schedule without a loan.

### Evidence thresholds

A linked traversal requires an independently tracked lifetime, the same positive path ID at each paired body and vehicle observation, an assigned slot within 1.35 m, measurements on every segment, at least four samples, entry and exit in the outer quarters, and at least 68% longitudinal coverage. Gaps above 80 ticks or backward steps over 1 m fail the through check. A linked crossing additionally needs aligned movement and both external turns in the lane graph. Four-tick witness records and eight-tick city samples are joined at common times.

The expanded overlap screen tests oriented body rectangles every tick, including the ends of articulated vehicles. It groups tractor and trailer and keeps the closest approach per root pair and orientation. Opposing means a heading dot product below −0.5. Counts of overlapping pair samples and counts of affected pairs answer different questions. The game can also produce overlaps during unmodified traffic. A screen pass is bounded to the observed interval and vehicle set. It does not prove collision freedom.

## Camera tests

See [timing](evidence/eyes/envelope.csv), [process cost](evidence/eyes/cost.csv), [per-site polls](evidence/eyes/sites.csv), the [predeclared placement test](optics/plan.md) and [diagnostic protocol](optics/depth.md). The 78-site capture used time slicing, a GPU and the laptop NPU with a slower clock. It reached 8.545 simulation ticks per real second with the entire set fresh at 94 of 96 polls. The ordinary-clock trials supported few simultaneous cameras. The 100 and 200 settings are unmeasured.

After the first 256 ticks of each block, each character in the per-site `polls` field covers an eight-tick poll. The codes are v for valid, m for missing poll, n for no result, e for a time ahead of the clock, s for stale and i for insufficient history. Warmup replies count for replay consistency only. The [offline verifier](checks/camera_replay.py) reconstructs concurrent coverage, directional votes and tracker comparisons from the compact records. Repeated windows in one reload are correlated.

## Deployment limits

- [Demand duration](plan/followup.md) examines the same 35 roads in both directions in all three untreated arms. The longest continuous qualifying period common in scale to all three controls reached 2,304 ticks on the four eligible roads. This definition allows different start times. The three measured request-to-open delays ranged from 4,864 to 15,296 ticks. The current road cannot demonstrate effective reactive control on that evidence.
- [Geometry](plan/layouts.md) checks five road graphs. The original four shortlisted streets receive a separate three-dimensional check. Site 0 offers 152.17 m of common axial span. A 46-link follow-up leaves 30.09 m at either end. The [joint check](evidence/siting/alignment/summary.csv) cannot approve junction turns, service access, a fixed median or the swept path.
- [Busy-road camera images](evidence/depth/depth02/mismatch.png) expose errors hidden by empty windows. A fixed single-image supplement moved the exact count from 169 to 172 of 247 nonempty views. The tracker recognised 359 of 510 eligible slow observations. These measurements stayed separate from the controller.

## Local verification

The launcher resolves the local game assemblies, TM:PE, CitiesHarmony when requested, and the pinned vision worker for image tests. The graphics runs render on the GPU and use [framebuffer readback](https://docs.unity3d.com/560/Documentation/ScriptReference/Texture2D.ReadPixels.html). GPU batching checks [texture copies](https://docs.unity3d.com/560/Documentation/ScriptReference/Graphics.CopyTexture.html) against the direct path. Positive [capture rates](https://docs.unity3d.com/560/Documentation/ScriptReference/Time-captureFramerate.html) can slow the simulation. A value of zero tests normal frame pacing.

From the repository root, these checks do not launch the game.

```powershell
& ./复核全城对照.cmd --no-pause
& .\.venv-tidal-vision\Scripts\python.exe -B -m unittest discover -s regional/city/checks
& ./regional/city/Play.ps1 -Check
& ./regional/city/checks/DevProfiles.ps1
& ./regional/city/checks/Quiet.ps1
& ./regional/city/Run.ps1 -Name compile -CompileOnly -Mode Street -Site 1 -Separate -EndSignals
```

With Playwright and Edge available, `node regional/city/checks/test_page.cjs` checks the offline HTML, navigation and media. Run `python -I -B regional/city/checks/bundle.py` to rebuild, extract and check the offline archive. The graph check uses the node, road, lane and turn files from the five city surveys.

Raw per-run logs, framebuffers and private binaries are kept under `build/regional/city`. The repository retains compact audit records and source. The fixture suite checks rejection behaviour on deliberately altered inputs. Only files from completed game observations contribute measured traffic values.
