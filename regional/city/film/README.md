# Native film and evidence checks

The mod records the live game camera and the native overlay at the render clock. The camera follows a measured joint during a shift and returns to the road view between shifts. Vehicles, routes and signal states come from the game. The rail geometry is rebuilt from the published joint coordinates. The original road paint and raised centre remain in the city. This limits the visual and physical model.

[review.py](review.py) decodes every frame. Match the clock, displayed stage, direction, counts and independent entry and exit witnesses. Check the publication time of each rail pose. [visible.py](visible.py) also samples nine projected strip pairs on the rendered rail. Each leg needs at least 60 moving frames, with three or more orange and ivory pairs visible on at least 65% of them. This tests presentation. The movement and traffic checks live in the [road scripts](../road/). The reflector measurements never control a lane.

- [Full review](review.py) can inspect a failed run. Interrupted recordings have a separate receipt and cannot supply a showcase.
- [Highlight](highlight.py) requires both a passed road trial and a checked film. It preserves source order and the source frame rate within each shot. The first linked user, the two stroke intervals, opening, closing and return define the automatic cut. A gap between shots skips time. The map comparison remains a separate measurement.
- [Inspection](inspection.py) handles a rejected test in a separate file. It requires a verified sequence with 832 steps, no contact while advancing, a linked crossing, restoration and nonpositive margins while stationary. It includes every logged episode with a permanent Chinese warning and a red indicator during recorded overlap. A projected envelope is a conservative test. No statement about a physical crash follows from a hit.
- [Picture](picture.py) exports an unchanged frame with visible reflectors nearest the midpoint of the shift. The receipt records the selection, source and output digests.

Both cutters verify each decoded image against its source frame, check presentation time and reject out-of-order, extra or missing frames. The diagnostic check excludes the small warning area from the source comparison and tests its text, trim and indicator separately. The normal highlight accepts no post-production warning layer. The two films have different names and receipts. Only the normal highlight can pass [the playback checks](../view/Stage.ps1).

The viewer uses a [ColossalFramework UI panel](https://github.com/ion-tichy/CitiesSkylinesModdingGuide/blob/master/docs/source/modding/Development/How-to-Use-ColossalFramework.UI.rst). [FFmpeg pipes](https://ffmpeg.org/ffmpeg-protocols.html#pipe) carry decoded RGB frames to [Unity's raw texture upload](https://docs.unity3d.com/560/Documentation/ScriptReference/Texture2D.LoadRawTextureData.html). The map pauses during the separate film. The diagnostic export uses [FFmpeg drawtext](https://ffmpeg.org/ffmpeg-filters.html#drawtext) with installed fonts.

## Pixel coordinates

The camera projects each reflector into its own viewport. The ordinary game camera reserves 10.5% of the screen for the toolbar. Converting the viewport directly to the full 1,600 × 900 frame missed all nine pairs on each of three stationary images in the first rail film. [CameraRect.ps1](CameraRect.ps1) reads the menu viewport from the installed game assembly matched to that run's build manifest. The result is [0, 0.105, 1, 0.895] in screen coordinates. This yields 9, 9 and 8 visible pairs in frames 24, 48 and 64, respectively. Those images precede the request and do not count toward either movement test. The recorded camera rectangle now accompanies every frame. Only the original railF1 film uses the [version-specific rectangle](../evidence/film/railF1/viewport.json).

Run checks in the repository's vision Python environment from the repository root.

```powershell
& .\.venv-tidal-vision\Scripts\python.exe -B regional/city/film/review.py <run>
& .\.venv-tidal-vision\Scripts\python.exe -B regional/city/film/picture.py <run>
```

Replace the bracketed run name with a local recorded trial. These scripts require the original ledgers and recording. The summary checker can read the retained results without loading the game.

## Timing of the moving links

In railF1 the renderer sometimes requested the current time before the simulation thread had published it. The drawing stopped at the latest available joint. The counter continued to the scene reference. The outbound motion alone had 43 mismatched images. Keep this test in the traffic ledger and exclude the video from the player. [Clock checks](../checks/film_clock.py) reconstruct every exposure from the movement log. The diagnostic comparison to the latest available pose cannot qualify a failed recording.

For railF2 repeat the 4,096-tick minimum, identical road, clearance, lighting mode, loan direction and recording budget. Change only presentation and telemetry. Publish the clock after all guard work finishes for that tick. The panel and the joint use the earlier of the scene reference and the last completed tick. Retain both original timestamps. Reject drift of 0.001 steps or more, any display ahead of available state, or an outdated observation. The optical and vehicle tests still apply.

## Native recording after the curb trials

The first full-width rail test used the road centre as its starting position, the outer terminal screen and a 6,656-tick minimum loan. The initial hold protected the moving links but a hearse approached a building while the divider stood at its far stop during the return wait. Retain that failure. The next native recording tests a shorter 4,096-tick window with the same motion, path, curb, entrance and return criteria. With less time exposed to a new curb visit, the lane may also attract fewer drivers. The controller must wait past the minimum as long as needed for clearance. Capture 57,344 ticks. Use the existing inspection rules for every frame after return. A repeat or an original-duration comparison cannot erase a failed run.

The first complete overview recording also failed. An animated library tutorial covered the category bar at image 548. Preserve the [original image](../evidence/view/wide01/blocked.png). The private player now pauses tutorials on the in-memory GuideManager while the overlay exists and restores the previous state on disposal. No tutorial preference is saved. The [repeat](../evidence/view/wide02/video.json) passed all 576 frame checks, including 192 checks of the category bar. The weakest category retained 98.99% coverage. The tutorial flag was restored on closing the overlay.
