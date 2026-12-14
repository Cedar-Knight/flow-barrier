# Checking both counting lines

Two night clips on By The Dam had zero recorded passages. We kept the full city test unchanged. This note documents a **post-test diagnosis** and an exploratory check for future camera placements. The check does not modify the production controller or any measured outcome.

## Was the vehicle visible?

[Line support](line_support.py) locates the two exposures bracketing the instant the engine reports each lead vehicle crossing each line. The script independently re-interpolates the crossing times. It counts label acceptance, visible pixels and positive pixel differences between the traffic-only and scene masks. We divide the sum of these positive differences by the sum of those differences and actual visible pixels. The ratio estimates how much line of sight was lost to scenery after allowing for other traffic. Pixel weights favour large vehicles. The render passes can disagree at object edges.

The [per-event table](evidence/line_visibility.csv) and [summary](evidence/line_visibility.json) show a sharp difference between a missing vehicle and a missing measurement. On DAM03 every one of 102 vehicles had zero visible lead pixels on both sides of the 30 m crossing. For DAM05 the far line lost 70.90% of its pixel support to scenery. At least one label survived near each line for 71 of 99 vehicles on that clip. None yielded a complete model count. Geometric obstruction alone cannot explain every missed event. Two other night clips from Clean Up Crew yielded 60 matched passages out of 61. The lighting, structure, weather, camera height and traffic also vary. There is no controlled estimate of a night penalty.

## Can the camera report a suspect view by itself?

[Line watch](line_watch.py) only receives previously recorded model detections, camera geometry and clock. A near crossing is an entry for a receding vehicle or an exit for an approaching one. Its counterpart on a full passage is a far crossing. The watch counts consecutive crossings at just one of the two physical lines, in either travel direction. It resets when the other line responds, including simultaneous responses. A rolling horizon of 1,024 simulation ticks expires individual crossings. The watch uses arrival time to avoid reporting an earlier warning than it could have delivered.

Flag a site for review when 12 or more crossings arrive at one line without any at the other. The chosen allowance of three observations per lane on a four-lane road is a heuristic. Traffic can wait between lines, enter from the side or reverse. Jitter can also produce false line crossings. This threshold has no statistical confidence interpretation. Report 4, 8, 12, 16 and 20 as sensitivity checks. No traffic at either line means **insufficient evidence**. Even when both report, their agreement cannot prove good visibility, an empty lane or an absence of demand.

Run the unchanged rule on all five development and ten withheld clips and the early eye03 game captures. Where raw packets exist in the formal first block, test the same rule again. This is an exploratory comparison after observing two failures. It has no fresh city holdout. Keep the test cities out of any future confirmation set. The operational response to a warning should be to inspect the sightline before adding hardware. The current experiment does not move or add cameras based on this flag.
