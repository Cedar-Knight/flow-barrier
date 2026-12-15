# Native film and evidence checks

The mod records the live game camera and the native overlay at the render clock. The camera follows a measured joint during a shift and returns to the road view between shifts. Vehicles, routes and signal states come from the game. The rail geometry is rebuilt from the published joint coordinates. The original road paint and raised centre remain in the city. This limits the visual and physical model.

[review.py](review.py) decodes every frame. Match the clock, displayed stage, direction, counts and independent entry and exit witnesses. Check the publication time of each rail pose. [visible.py](visible.py) also samples nine projected strip pairs on the rendered rail. Each leg needs at least 60 moving frames, with three or more orange and ivory pairs visible on at least 65% of them. This tests presentation. The movement and traffic checks live in the [road scripts](../road/). The reflector measurements never control a lane.

- [Full review](review.py) can inspect a failed run. Interrupted recordings have a separate receipt and cannot supply a showcase.
- [Highlight](highlight.py) requires both a passed road trial and a checked film. It preserves source order and the source frame rate within each shot. The first linked user, the two stroke intervals, opening, closing and return define the automatic cut. A gap between shots skips time. The map comparison remains a separate measurement.
- [Inspection](inspection.py) handles a rejected test in a separate file. It requires a verified sequence with 832 steps, no contact while advancing, a linked crossing, restoration and nonpositive margins while stationary. It includes every logged episode with a permanent Chinese warning and a red indicator during recorded overlap. A projected envelope is a conservative test. No statement about a physical crash follows from a hit.
- [Picture](picture.py) exports an unchanged frame with visible reflectors nearest the midpoint of the shift. The receipt records the selection, source and output digests.

Both cutters verify each decoded image against its source frame, check presentation time and reject out-of-order, extra or missing frames. The diagnostic check excludes the small warning area from the source comparison and tests its text, trim and indicator separately. The normal highlight accepts no post-production warning layer. The two films have different names and receipts. Only the normal highlight can pass [the playback checks](../view/Stage.ps1).

The viewer uses a [ColossalFramework UI panel](https://github.com/ion-tichy/CitiesSkylinesModdingGuide/blob/master/docs/source/modding/Development/How-to-Use-ColossalFramework.UI.rst). [FFmpeg pipes](https://ffmpeg.org/ffmpeg-protocols.html#pipe) carry decoded RGB frames to [Unity's raw texture upload](https://docs.unity3d.com/560/Documentation/ScriptReference/Texture2D.LoadRawTextureData.html). The map pauses during the separate film. The diagnostic export uses [FFmpeg drawtext](https://ffmpeg.org/ffmpeg-filters.html#drawtext) with installed fonts.

Run checks in the repository's vision Python environment from the repository root.

```powershell
& .\.venv-tidal-vision\Scripts\python.exe -B regional/city/film/review.py <run>
& .\.venv-tidal-vision\Scripts\python.exe -B regional/city/film/picture.py <run>
```

Replace the bracketed run name with a local recorded trial. These scripts require the original ledgers and recording. The summary checker can read the retained results without loading the game.
