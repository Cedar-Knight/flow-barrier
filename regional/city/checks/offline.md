# Tidal · Day 1

完整解压后打开[本地播放页](output/Tidal-City-Day1.html)。不需要联网、安装模组或启动游戏。可选择全城对照、移栏、沿街越栏与撤回四段录像，点击关键时刻暂停。也可慢放、逐帧或全屏。第 2 段在 14 秒开始横移，26.05 秒看车辆驶入，32.85 秒可点「三车同段」，46.5 秒看归位。第 4 段 14 秒是警车与端部短暂重叠，19 秒是撤回。每段来自不同试验。近停差值先用原始数值相减，再四舍五入。

[24 秒全城与道路实录](output/Tidal-City-Review.mp4)的前 12 秒看全城，后 12 秒看试验道路，依次比较未借道、换向试验、变化。全程统计包含 32,768 个模拟帧。还可以看[全城变化图](output/Tidal-City-Overview.png)、[试验道路图](output/Tidal-City-Corridor.png)、[同一组试验的分时对照](output/Tidal-City-AB.mp4)和[两次均未借道的实录](output/Tidal-City-AA.mp4)。[英文报告](output/pdf/Tidal-City-Day1.pdf)给出了对向代价、试验限制和测量口径。

[60 秒同步分屏](output/Tidal-City-Cycle.mp4)左侧未借道，右侧换向试验。上方看全城，下方看蓝线标出的 328 米道路。前 4 秒和末 5 秒是全程汇总。中间按模拟时钟依次显示 255 个窗口，每窗 256 帧，相邻窗口重叠一半。汇总时每条样本只计算一次。播放页可逐时段切换查看全城、道路和两个方向的近停占比。差值以百分点计。鼠标悬停百分比可看样本数。少于 8 个样本的格子显示横线。

第 2 段下方按 A、B、C 分行标出三辆原生车距西端的实测位置。三车走的是同一条借用车道。B 车之前向西绕过路段。第 39,984 刻三辆车分别位于 165.2、159.2、146.2 米。[车身记录](regional/city/evidence/street/railF2/linked_witness.csv)中的 280 个位置通过了[路径匹配](regional/city/evidence/street/railF2/linked_paths.csv)，只供回看，每 8 刻取样。仅显示当前采样周期已有的位置，缺测留空。未用这些记录做换向决策。

[移栏与换向实录](output/Tidal-City-Street.mp4)来自同一路另一轮游戏试验，按时间顺序节选。它与全城图的四辆贯通车分开计数。直线护栏在原位与六根灯杆冲突。[原路测量](regional/city/fixtures/README.md)另列弯曲避让方案、校准失败和适用范围。原路中央带比内侧车道高 30 厘米，车轮爬升尚未验证。

减道方向在封口前的近停占比已经比对照高 6.41 个百分点。借道期间相差 8.47 个百分点。两个时段的[实际分区数据](regional/city/evidence/street/long04-shadow05/differences.csv)都应保留，不能只看动作后的数值。

本包可以离线查看。双击 `复核全城对照.cmd` 可用 Python 3.10 或更高版本复算，不会启动游戏。没有打包游戏、存档、第三方模组、模型权重和全量逐车数据。保留实测摘要、公式、读数、失败结果及用于复核的车辆记录节选。

[沿街出入和绕行](regional/city/evidence/street/access.md)列出请求限制和等待原因。查看[故障实录](output/Tidal-City-Inspection.mp4)第 46.85 秒起的红条，再对照[车身位置图](output/Tidal-City-Incident.png)。两次重叠发生在护栏静止期间。这个片段未通过车身检查。[后续实录](output/Tidal-City-Refusal.mp4)中车道没有反向开放。[取消记录](regional/city/evidence/street/railF4/cancelled_rail.json)有 47,392 刻封闭等待。警车在等待新路径时[路段编号暂变](regional/city/evidence/street/railF4/end_turn.csv)，同一辆车在静止护栏端部重叠 16 刻。

[游戏内回放测试](regional/city/evidence/view/cinema04/view.json)保留全部 1,195 帧。三次跳转均与源录像匹配，含暂停测试至末帧用时 60.607 秒。[返回游戏后的道路视图](regional/city/evidence/view/cinema04/restored-map.png)与播放前处于同一模拟刻。只测了后台排演，前台帧率会随负载变化。

## Read the comparison

Review shows the entire pilot interval including closure and restoration. AB follows shorter time windows of that same pair. AA uses two independent untreated runs. Cycle aligns all four views at the same simulation tick. These recordings use the in-game traffic view over a paused city. The traffic layer and panel show historical data. Individual background cars do not replay the two runs. In the change view, green marks less near-stop time and red marks more. Grey marks missing data. The blue line identifies the test route. Only one road received a scripted request. Separate engineering runs tested the moving divider. No citywide improvement or autonomous control is established.

## Recheck the numbers

Use Python 3.10 or later. The check reads local files and uses only the standard library.

```
python -I -B regional/city/checks/recompute.py --media
```

The check repeats the ledger arithmetic and verifies the included media against their receipts. The local game recordings are needed for the original extraction and vehicle checks. SHA256.json lists all payload digests. These checks detect changes within the supplied files. They cannot independently certify the original game run.

- [Study protocol](regional/city/protocol.md) and [paired measurements](regional/city/evidence/street/study.csv).
- [All street attempts](regional/city/evidence/street/attempts.csv) and [opening waits](regional/city/evidence/street/wait_causes.csv).
- [Fixed objects](regional/city/evidence/fixtures/fixture01/projections.csv) and [calibration](regional/city/evidence/fixtures/metrology/fixture04/summary.json). The checks project measured lamp bases against every two-metre segment at all 417 steps.
- [Five road surveys](regional/data) include the four graph tables for each scenario. The [independent geometry check](regional/city/checks/network_ledger.py) rebuilds all 67 chains and verifies the directions of 37,608 turn records. Only the first city had a live intervention.
- [Geometry plan](regional/city/plan/alignment.md), [road alignment](regional/city/evidence/siting/alignment/summary.csv) and [excess demand by direction](regional/city/evidence/siting/controls/durations.csv). Site 0 also includes a 46-link check added after the 48-link calculation.
- [Visibility protocol](regional/city/optics/depth.md), [busy-road count results](regional/city/evidence/depth/depth02/instant.json) and [an occluded view](regional/city/evidence/depth/depth02/mismatch.png).
- [Camera timing and directional estimates](regional/city/evidence/eyes/envelope.csv) and [placement protocol](regional/city/optics/plan.md).
- [Rejected player build](regional/city/evidence/view/cinema03/rejected.json). Disabling the main game camera interrupted the native selection tool. Its timing is excluded.
- [Replay selection](regional/city/evidence/view/current.json) and [road coverage](regional/city/evidence/view/long04-shadow05/link_counts.csv).
