# Tidal · Day 1

解压后先读 [英文报告](output/pdf/Tidal-City-Day1.pdf)，再看[全城变化](output/Tidal-City-Overview.png)、[试验路段](output/Tidal-City-Corridor.png)和 [24 秒游戏内对照](output/Tidal-City-AB.mp4)。图中全城统计覆盖 32,768 个模拟帧。视频显示借道期间的局部时间窗。两者取自同一对试验。另有[两次均未借道的实录](output/Tidal-City-AA.mp4)供参考。

本包可以离线查看。双击 `复核全城对照.cmd` 可用 Python 3.10 或更高版本复算，不会启动游戏。没有打包游戏、存档、第三方模组、模型权重和原始车辆记录。保留实测摘要、公式、读数、失败结果及校验文件。标为 Inspection 的片段如有提供，记录了未通过的实验。

## Read the comparison

The full-run picture and 24-second clip use the same pilot trial. The clip follows short, matched windows. The two screenshots pool the complete interval, including closure and restoration. In the change view, green marks less near-stop time and red marks more. Grey marks missing data. The blue line identifies the test route. Only one road received a scripted request. Separate engineering runs tested the moving divider. No citywide improvement or autonomous control is established.

## Recheck the numbers

Use Python 3.10 or later. The check reads local files and uses only the standard library.

```
python -I -B regional/city/checks/recompute.py --media
```

The check repeats the ledger arithmetic and verifies the included media against their receipts. The local game recordings are needed for the original extraction and vehicle checks. SHA256.json lists all payload digests. These checks detect changes within the supplied files. They cannot independently certify the original game run.

- [Study protocol](regional/city/protocol.md) and [paired measurements](regional/city/evidence/street/study.csv).
- [All street attempts](regional/city/evidence/street/attempts.csv) and [opening waits](regional/city/evidence/street/wait_causes.csv).
- [Camera timing and directional estimates](regional/city/evidence/eyes/envelope.csv) and [placement protocol](regional/city/optics/plan.md).
- [Replay selection](regional/city/evidence/view/current.json) and [road coverage](regional/city/evidence/view/long04-shadow05/link_counts.csv).
