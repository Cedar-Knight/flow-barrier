# Tidal Sight | City cameras

The user proposed one camera above the moving divider. It looks along the road and observes both directions. The player can move the game view independently. The working hypothesis was that one useful site might recover most of the benefit of more sensors. That question requires [live control tests](../sight/test_plan.md). The city experiment on this page measures what the camera can see and count.

## Where the measurements come from

[The camera plan](plans/manifest.json) separates whole cities. Fix the Traffic and Ferry Empire supplied training images. City of Gardens supplied development images. Clean Up Crew and By The Dam were withheld from visual development. These same maps had appeared earlier in the non-image study. They are independent of detector training, not of every project decision.

[Capture code](game/Station.cs) uses the local game's roads, vehicles and renderer. Each exposure has a time stamp, height, pitch, field of view and sideways offset. The camera renders a 640 × 360 colour image, a depth-tested body mask, a second traffic-only pass and isolated silhouettes. Every 24 exposures it also records the scene without the vehicle layer. The pipeline checks projected coordinates, visibility, frame order and RGB differences. A weak difference can mean low contrast, a faulty silhouette or a dark scene. It does not prove a vehicle is absent.

The estimator reads only the colour feed and its clock and mount geometry. The game reference is written separately for training and evaluation. Local tracks are transient. No track identifiers pass from one camera to another or into lane control. Engine occupancy and path reservations have a separate, veto-only role during clearance. The player images in the two MP4 files are compressed previews. They are never substituted for the original pixels.

## What changed during development

* [The first detector](model.py) follows the centre-point idea in [Objects as Points](https://arxiv.org/abs/1904.07850). It estimates visible extents, a road contact point, heading and object role. Training includes a silhouette loss.
* Early failures on trucks led to [eight additional training clips](freight/plan.json). [Grouping](units.py) links a trailer to its lead vehicle during training. A [pixel support check](screen.py) excluded 1,824 questionable training exposures. No development or held-out frames were removed.
* [The tracker](tracking.py) applies the high/low confidence association idea from [ByteTrack](https://arxiv.org/abs/2110.06864) with a road-plane motion model, [linear assignment](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html) and two ordered detection lines. Low-confidence boxes can continue a track. Only a high score can start one. Two crossings establish direction. Partial crossings and stationary occupancy are measured separately.
* The off-the-shelf comparison uses [YOLOX-Nano COCO](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0). It has no special parked-vehicle or trailer output. It uses the same event rules and a separately selected score threshold. See [the protocol](protocol.md) for targets and limitations.

The camera configuration was frozen in [locked.json](locked.json) at commit `030f1ad` before the final city images were recorded. The primary optical result uses the same 12 m lateral extent for every candidate. The surveyed road test restricts estimated traffic to the outer surveyed lane centre plus 1.25 m. The reference event list stays identical. A stale calibration holds the camera offset at the old position. Only the preregistered variants can be scored as final cases. Further analysis, including grouped demand episodes in [onsets.py](onsets.py), is descriptive.

## Results on the two image holdouts

[Ten full sequences](../../output/Tidal-Camera-Lab.html) contain 8,960 exposures and 596 directional passages. The primary test covers the same 12 m on either side of the centreline for every model. One event must cross both gates and agree in direction. A unique match requires the second crossing within 12 simulation frames and 2.25 m laterally. All crossings remain in the denominator, including hidden vehicles.

| CPU detector | Matches | Extra | Missed | F1 | Count WAPE |
| --- | ---: | ---: | ---: | ---: | ---: |
| YOLOX-Nano | 196 | 28 | 400 | 0.478 | 67.3% |
| First training run | 273 | 19 | 323 | 0.615 | 53.2% |
| Selected model | 337 | 22 | 259 | 0.706 | 43.7% |

Count WAPE divides absolute errors over 386 complete direction windows by their 581 true passages. F1 uses all 596 passages, including partial final windows. Matched speeds had 4.93% WAPE. The selected model improved event recall at the cost of some wrong commands. It agreed on 143 of 193 advisory windows and 47 of 86 non-neutral windows, with three wrong-way indications and 11 unnecessary interventions suggested. The first trained model had slightly better all-window agreement (76.2%) and just one wrong-way indication. No city vehicle was redirected.

Surveyed lane bounds reduced unnecessary suggestions to five and improved agreement to 151 of 193. The CPU and NPU delivered 337 matches with 20 extras each in that setting. Freezing the old mount position cost 29 matches on the primary view. Aggregate volume error stayed the same under that stale calibration. Volume alone cannot check alignment.

[Episode review](evidence/onsets.json) found a matching demand indication within 25 of 41 runs of consecutive same-direction reference votes, including 23 with no extra window of delay. Of the 29 episodes away from both sequence boundaries, 18 were detected. This measures demand agreement, without identifying accidents or signal faults. [Per-clip, site and device results](evidence/performance.csv) include the zero-count clips. [Line-of-sight checks](sightlines.md) explain why a silent gate requires review.

The [split audit](evidence/partitions.json) rehashed all original colour frames, including those excluded from fitting. None of the three partitions share a city, a capture session or a byte-identical colour image. Adjacent images within one clip are correlated. This audit cannot detect every possible near-duplicate across scenarios.

The [capture audit](evidence/corpus.json) covers 32,064 frames and 248,030 accepted boxes in 40 clips, of which 16,800 **frames** were used for the final fit. The largest projection difference was 0.0262 pixels. The render-without-vehicles control changed 94.8% of sampled mask pixels on the held-out cities. Scenery and lighting can also affect this diagnostic. The 12 capture logs contain older resource and translation warnings. Simulation and road-path errors before shutdown were zero. Traffic Manager thread messages during shutdown are counted separately.

## Recheck the released measurements

From the project root or the extracted numerical evidence, run `python -BS regional/vision/partitions.py` to verify the image inventory and `python -BS regional/vision/crosscheck.py` to recalculate the scores. This reconstructs passage matches, velocity error, directional count error and agreement from rows using the Python standard library. [The full review](review.py) also checks prediction caches, time causality, reference windows, engine and model versions. It needs the original local data. The optical worker shipped with the game is independent of the training environment.

## Reproduce the pipeline in a separate workspace

The original machine used Windows x64, Cities: Skylines 1 with Mass Transit, a running Steam client, PowerShell 7 and Python 3.13 for the perception tools. A new game launch produces a new capture, including different engine and render timing. Keep the archived evidence and locks intact. A new experiment needs fresh file names and its own data split. Each numbered stage below operates on the preceding stage's files.

1. Use [capture.ps1](capture.ps1) with a unique `-Run` and a [plan](plans) file. [batches.ps1](batches.ps1) groups the ordinary clips into short sessions. The additional training plans are [cargo](freight/cargo.txt) and [haul](freight/haul.txt). The script only starts a dedicated session when no game is open.
2. Use [batch_qa.py](batch_qa.py) with each run name. The script waits for complete clips and rechecks results after shutdown. Labels, time stamps and raw RGB remain in separate paths under `build/regional/vision`. Use [visibility.py](visibility.py) to run shifted-mask controls. Reacquire incomplete sequences from the same plan.
3. In the perception environment, the selected model used the following commands after collecting the two training cities and the one development city. The project stores run-specific configuration in `models/<name>/setup.json`. Replace the example run name for another training job.

```powershell
$py = '.venv-tidal-vision/Scripts/python.exe'
& $py -B regional/vision/prepare.py train
& $py -B regional/vision/prepare.py dev
& $py -B regional/vision/enrich.py pack cargo haul
& $py -B regional/vision/screen.py --extra cargo haul
& $py -B regional/vision/train.py units02 --epochs 26 --seed 41019 --batch 48 --width 32 --extra cargo haul --screened --joined
& $py -B regional/vision/export_onnx.py units02
```

4. [replay.py](replay.py) reads one or more two-file sensor folders and caches predictions. [tune.py](tune.py) compares 28 settings with `--wide` on Garden. The three learned variants are the original, grouped width 32 and grouped width 16. The fourth candidate is the unmodified external baseline. Run `freeze.py` without arguments to check the recorded selection. Fit and select only before opening the test split.
5. [score.py](score.py) accepts `test` results only for the detector, device, cache, subjects and parameters in the lock. Each row in `evaluation/<tag>/reference.csv` represents a true passage. A blank match is a miss. A blank match in `estimates.csv` is an extra prediction. The [city viewer](../../output/Tidal-Camera-Lab.html) uses those same rows and allows inspection of all ten clips, without retraining.
6. [describe.py](describe.py) reads the sealed label checks and weather records. Its distance bands count body appearances, so a slow vehicle can contribute repeatedly. [paired_speed.py](paired_speed.py) rotates device order over the same contiguous development images. Its timing excludes game rendering and process transport. Live latency is logged separately in each run's `optical.csv`.

For the shipping model and runtime licenses, see [credits](../sight/CREDITS.md). No original game, game asset library or third-party detector weight is part of the numerical evidence.

### Local road policy on the ten city recordings

The [128-tick decision replay](../sight/shadow.md) keeps the image model and game rule fixed. The [viewer](../../output/Tidal-Camera-Lab.html#dam04-2432) can jump to any of the 391 decisions. The image and reference recommendations agreed 347 times, but only 33 of 72 reference requests got the right direction. There were 36 misses, three opposite requests and five extras. This separate, exploratory replay preserves the original 256-tick advisory results above. No city road changed.

### Storage of local training layers

The original 40 clips have 120 generated mask layers. Transparent NTFS compression reduced the space they occupy from 66,487,910,400 to 3,783,020,544 bytes. [The manifest](evidence/storage.json) lists the relative source paths, SHA-256 values and allocated bytes. The local maintenance script in `build/regional/vision/preserve_masks.py` measured each layer before and after and checked the file identity, logical size and digest. Paths and data are unchanged. Colour images are separate and were left alone. The raw game images and layers stay local.
