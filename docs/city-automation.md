# Tidal | City batch verification

16 December 2026 · [Runbook](../regional/city/Batch.md) · [Counters and coverage](evidence/city-batch-20261216/usage.json)

**One matched offline review used 84.3% fewer tokens.** Both reviews covered the same 40 road attempts and the same releases. The game was closed. Live launch and monitoring savings remain unmeasured.

| Measure | Earlier workflow | Batch command | Reduction |
|---|---:|---:|---:|
| Uncached input | 1,987 | 287 | 85.6% |
| Output including reasoning | 895 | 165 | 81.6% |
| Combined per verified batch | 2,882 | 452 | 84.3% |
| Model calls | 5 | 1 | 80.0% |
| Elapsed seconds | 33.599 | 22.416 | 33.3% |
| Equivalent reviews per hour | 107.1 | 160.6 | — |

**Timing.** Beijing time, 08:36:43.384–08:37:16.983 and 11:15:03.928–11:15:26.344. Each interval starts at the previous thread counter and ends when the last tool returns. The batch process itself took 14.961 seconds. Hourly rates scale these short intervals and do not measure game throughput.

**Scope.** Both runs checked the evidence, videos, document links, local deliverables and player ZIP. The earlier check initially misread an implicit ZIP directory and repeated the link check. The new command handles directories directly and also validates every archive digest. It covered 1,322 files and compared 12 delivered files byte for byte. Neither run changed the experiment sample.

Of 40 attempts, 38 completed. The equivalent cost per completed source run fell from 75.84 to 11.89 tokens. The [three prespecified comparisons](evidence/city-batch-20261216/street.csv) include one mechanism pass and two retained failures. There is one qualified pair per review, so cost per qualified pair equals cost per batch. These are repeat checks of the same observations. No citywide benefit is established.

**Uncertainty.** There is one before/after batch. Including the next model turn to read each result gives 3,687 versus 892 tokens, down 75.8%. The surrounding work differs slightly. Use a fresh matched batch to test repeatability.

## Independent verification

- A separate offline rebuild completed in 815.902 seconds. It used 55 archived runs, including two interrupted attempts. It matched 2,267 source digests, [one untreated pair](evidence/city-batch-20261216/baseline.csv), 12 paired tables, 52 camera blocks and 672 site rows. City and corridor balances closed across 154,944 intervals.
- The [29 flagged trials](evidence/city-batch-20261216/exceptions.csv) remain visible. Proof paths start under [the evidence directory](../regional/city/evidence). Eight trials produced 1,472 vehicle–barrier overlap samples over 1,392 distinct ticks counted within runs. The [two diagnostic movies](evidence/city-batch-20261216/contact_frames.csv) cover three of those episodes. Multiple vehicles can overlap during the same tick.
- All 5,392 camera decision windows were retained. Across 650 depth-audited frames, 88 count mismatches yielded 13 original images selected by camera and error direction. Missing frames stay missing.
- A separate regression took 42.126 seconds. All 237 tests passed. Playback checks covered 1,500 comparison frames and 1,195 street frames. Four compile checks passed. No live session was launched.

## Accounting

The [meter](../regional/city/checks/usage.py) subtracts cached input from cumulative input and adds output once. Reduction equals 100 × (1 − new / old). These counts do not represent fees.

One-time work from 10:47:56 to 11:19:27 used 104,157 uncached input and 55,163 output tokens, 159,320 combined. This includes implementation and independent verification, with 142,918 before the timed review and 16,402 for subsequent checks. It excludes the timed review and later report writing.

The 14.5-hour history used 4,407,005 uncached input and 1,168,219 output tokens. It includes mixed development and testing and is excluded from the comparison.
