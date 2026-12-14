# Can two endpoints track the cars between them?

The user suggested a pipe model. This exploratory analysis was specified during the last two request blocks, after seeing travel outcomes and camera timing in earlier blocks. It uses the existing end-pair and five-camera sessions. It does not affect the primary test or the mod. There are no intermediate entries or exits on this strip. On a road with such movements one must count each source and sink.

## Inputs without identities

Use all 15 end-pair and 15 array rounds. Evaluate both directions at all 41 polls from 128 through 5,248, even during movement. Use the last exposure shared by all sites on that road and no later than the earliest of the delivered time stamps. A poll is unavailable if any site has no delivered image, no common exposure is available, or that exposure is older than 28 ticks. Report unavailable polls. For a separate quality check, also require a valid colour image, at least 104 of 128 ticks covered at every site and no exposure gap over 21 ticks. The shared clock keeps all sensor budgets on the same traffic and time within a run. A sparse rig in isolation can run at different times.

The worker counts complete passages for 128 ticks ending at each exposure. Overlapping windows cannot be added. Each site reconstructs its own cumulative count by adding its current window total to its cumulative count at the last exposure at or before the left edge of the window. Counts use the time of recognition. Recheck the exact sequence against the individual detector events available on the first seed. A deployment could transmit that cumulative number, retaining the identities locally. This analysis does not require vehicle IDs, boxes, pixels or cross-camera association.

## Estimators fixed before running this analysis

The two endpoints are 72 m apart. A receding car leaves each gate pair at +5 m from its midpoint. An approaching car leaves at −5 m. The sections are thus [−31, 41) m and (−41, 31] m respectively. Both are empty at startup.

* **Inlet only.** Count inlet passages received in the last 90 ticks. This uses the 0.8 m per tick prior of the earlier stock estimator for a 72 m trip. It is a delay forecast. It cannot identify when a vehicle actually leaves.
* **Count difference.** Subtract the cumulative outlet count from the cumulative inlet count. Keep the signed residual and any negative values. Use a lower bound of zero for the physical stock estimate. Test bias at the last delivered exposure against actual occupancy.
* **Local density.** Scale the mean stock reported at the two ends by 72 / 26. Each site observes a band 26 m long. This proxy uses the preceding 128 ticks and assumes uniform density. For each five-camera recording, also score the central instrument alone, the ends plus the centre, and all five positions, using the same scale. Never sum overlapping bands as separate cars.
* **Correction.** Add the change in signed count difference since the previous available poll to the previous corrected stock. Move 13% of the way from that prediction towards the local density estimate, then apply a lower bound of zero. The gain comes from the earlier [nonvisual estimator](../control/pipeline.py). Start from zero and retain the last state when a poll is unavailable. Use only the endpoint anchor on the pair. Compare endpoints, three and five sites on the same five-camera recordings. No tuning against the evaluation trajectories.

## Independent check

Write forecasts before opening the game evaluator. Count vehicles at their rendered positions in the stated section and direction at each common exposure. Independently account for entries and exits at the boundaries using successive signed positions. Check that both counts agree, the section starts and ends empty, each tidal trip crosses each boundary once, and the reference contains every expected passage. In each group report instantaneous stock MAE in cars per direction, bias, maximum error, mean absolute terminal error and unavailable fractions. Include a separate comparison on high-coverage polls. A correct estimate of stock does not prove clearance, incident diagnosis, a correct vote or lower travel time.
