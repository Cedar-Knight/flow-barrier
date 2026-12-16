# Tidal 当前状态

更新于 2026-12-16（Asia/Shanghai） · Tidal Lane / Flow Barrier

## 城市级对照演示 · 第 1 天 [已实测，收益未证实 · 2026-12-16]

- **直接观看**　打开[本地播放页](output/Tidal-City-Day1.html)，可逐帧查看四段独立试验。第 1 段左侧不干预，右侧脚本申请换向，可逐一对照 255 个时段的全城、道路与两个方向。第 2 段在 14 秒移栏、26.05 秒车辆驶入、32.85 秒三车同段、46.5 秒归位。位置只用于回看，缺测留空。第 3、4 段保留越栏和撤回。另有[全城变化图](output/Tidal-City-Overview.png)和[试验道路](output/Tidal-City-Corridor.png)。
- **在游戏中回看**　[启动全城对照](启动全城对照.cmd)或解压[免编译回放包](output/Tidal-City-Player.zip)后双击 `Play.cmd`。用原版交通视图切换“未借道、换向试验、变化”，可点进道路、观看独立移栏实录、返回同一时刻。城市底图暂停，颜色和数字来自配对记录。保留个人音量。后台排演通过，前台未代开。[说明](regional/city/player/README.md)
- **实测结果**　Fix the Traffic 约 3.1 万人，1,222 段道路，只干预其中连续 4 段共 328 米。脚本触发 2+2 → 3+1 → 2+2，4 辆原生车沿借用车道贯通。近停占比全城 16.032% → 16.765%，试验路段增加 8.052 个百分点，减道方向增加 6.191 个百分点。两次加载在封道前已有差异，天气不同。其余两组干燥对照未通过通行或车身检查。暂不能认定有效或据此确定因果。
- **主要限制**　全城主对照保留固定中央带。另一次试验中，136 节护栏覆盖 272 米、横移 6 米，3 辆车贯通。直线原位与 6 根灯杆重叠，中央带高 30 厘米。曲线绕开灯杆后仍有[沿街车辆越栏](output/Tidal-City-Incident.png)。限制驶出后仍出现警车端部重叠，车道封闭 47,392 刻后取消借用。[实测沿街代价](regional/city/evidence/street/access.md)
- **摄像头**　正常推进下 5、10、25 个点同时有效的轮询比例约为 73%、26%、0%。降低游戏速度后测试到 78 个点，每秒推进 8.55 刻，94/96 次轮询全部有效。仅选 3 颗的留出时段没有达到参考触发阈值，仍误发 2 次。视觉只旁路验证，不控制换向。100、200 颗未测。
- **后台与复核**　[独立桌面启动器](regional/city/Run.ps1)按进程静音并回读。85 次有记录的启动中，197,144 次采样均未见前台占用或普通桌面窗口。86 个音频会话已核实静音并恢复。物理声音和首次确认前的瞬间未测。原 Hidden 方式可弹窗，旧实验统一走[后台适配器](regional/city/Run-Previous.ps1)。[英文报告](output/pdf/Tidal-City-Day1.pdf) · [离线数据与录像](output/Tidal-City-Day1.zip) · [一键复算](复核全城对照.cmd)
- **自动复核**　[批处理入口](regional/city/Batch.md)默认离线。相同交付复核 1 组，非缓存输入加输出从 2,882 降至 452，降幅 84.3%。含后续一次读数确认的口径为 75.8%。[实测与成本](docs/city-automation.md)单列一次性开发验证。已复算 55 轮记录，保留 [29 轮未通过](docs/evidence/city-batch-20261216/exceptions.csv)和[穿栏画面定位](docs/evidence/city-batch-20261216/contact_frames.csv)。实机调度降幅待原定开工后同规模补测。
- **第 2 天第一优先**　按原定时间开工。先复核[横移 49% 的原图](regional/city/evidence/film/railF2/move-11779.png)，让路面、原生车辆实际路径、标线箭头和移动护栏全程对齐。覆盖沿街进出与路口。现有方案未通过几何验收。按[分阶段验收表](docs/day2-geometry.md)保留实录和失败证据，通过后再测区域协同放行。
- **剩余安排**　第 1 天约 13 小时，余约 37–47 小时。[第 5 节](docs/Tidal-plan.md)保留第 2 天约 14 小时，优先把前 11 小时用于道路修复与复测。未通过时顺延协同和收益试验，优先缩减相机扩容补测。视觉继续独立比对。[导图](build/Tidal-plan.html) · [阶段日志](docs/session-log.md)

## 3.0 已交付 · 2026-12-15

- **开始演示**　[启动视觉潮汐 3.0](启动视觉潮汐.cmd) · [中文说明](regional/sight/使用说明.md) · [63 秒游戏短片](output/Tidal-Highlights.mp4) · [带章节的完整实录](output/Tidal-Vision.html)。一代 Steam 版需安装 Mass Transit。空格开始，M、Z 查看和放大中央相机，C 切换玩家视角，1、2、3 选择早峰、晚峰和均衡。上路固定，下路等清空后移栏，复核通过才反向放车。专用试验路，无需打开原存档。
- **结论**　[英文报告](output/pdf/Tidal-Vision-Results.pdf) · [连续车道及逐车对照](output/Tidal-Comparison.html) · [镜位补测](output/pdf/Tidal-Camera-Check.pdf)。在 10 组高峰配对中，单颗中央相机将请求到终点时间从 578.42 帧降至 398.46 帧，平均峰值排队 29.9→14.2。2,000 组请求中，1,476 趟更快、45 趟持平、479 趟更慢。节时 31.11%，主要来自入口准入等待。绝对值不能外推到开放路网。
- **三份独立文件**　[游戏包](output/Tidal-Vision.zip) · [离线观看包](output/Tidal-Watch.zip) · [数值与复现包](output/Tidal-Vision-Evidence.zip)。操作和版本见[交付索引](docs/delivery-20261215.md)。[一键复核](复核潮汐实验.cmd)用游戏包内运行时复算。实录、正式实验、安装复测分别统计。原始图像和标注留在本机。游戏资产、玩家存档和账号信息不入包。
- **可靠性**　15 次正式启动在游戏退出流程前未发现受监测的寻路、仿真错误或异常。保留了 1,995 条未知资源与 150 条本地化消息以及退出后的 60 条组件消息。附加城市场景的退出日志另含 TM:PE 错误。827 张黑图未借道。连续 96 次缺清空读数时未移栏，恢复后重新确认两次。机构采用运动学动画，未模拟真实受力。

## 分阶段结果与历史对照

- **演示模组 1.0 · 已验证**　[启动潮汐车道](启动潮汐车道.cmd)　[操作说明](demo/README.md)　[英文结果单](output/pdf/Tidal-Show-Results.pdf)　[原始明细](demo/evidence/README.md)。本机正式版已安装。Steam 版一代 + Mass Transit，在全新独立场景看封口、清空、移栏、复核、通行和归还。输入为游戏状态。按空格开始、C 切镜头、R 重播。
- **演示结果**　录像两组同时接收相同的合成请求，早晚峰分别各跑 200 趟，平均总耗时减少 24.8% 和 27.5%。收益主要来自入口等待。均衡时保持 2+2。共 7 轮有效对照、2,696 趟、12 次换向，核验用 `python -BS demo/verify.py`。本地 `output/Tidal-Show.mp4` 与 `output/Tidal-Show.zip` 单独交付。此组隔离道路演示与下列研究分开统计，不推断全城效果。
- **研究交付**　[英文报告](output/pdf/Tidal-Lane-Study.pdf)、[实验包及复跑说明](study/README.md)和[研究设计记录](study/design.md)。原实验仅用非视觉感知。新授权仅在完成 4.1–4.4 后开始独立图像实验。使用游戏状态与官方过车量，所有节时均为模拟值。
- **信号路口**　[双峰主试验](study/results/lights-launches.csv)连同均衡对照共 77,760 趟。两个高峰分别为 108/12 和 12/108，支路各 12 趟。队列规则全程均值从 643.0 帧降至 598.1 帧，节省 6.99%，入路后节省 1.33%。相较定时仅快 0.12%，区间跨零。准时高峰按表更快，晚到则队列略胜。40 对中未发生反向或支路 P95 增幅超过 10%。主试验没有达到项目提议的 10% 总节时目标。
- **负荷复核**　[另测 77,760 趟](study/results/load-launches.csv)。72/12 和 144/12 全程分别节省 1.13%、18.40%，入路后分别节省 0.39%、0.87%。重负荷节时的 97.3% 来自入口等待。两批信号试验共完成 524 次同段换向，详见[对照表](study/results/key-results.csv)。
- **原城**　[延长观测](study/data/watch/)的 2,048 次采样中，103 号路在 1,536 次红灯中有 1,529 次存在近乎静止的车辆，在 128 次纯绿灯中为零。其余为过渡灯态。连续追踪的 44 次离开中 42 次进入 15853 号路。先查信号和接收路，不把这一观察当成干预结果。
- **隔离试验道**　实测一代 1.21.2-f5，TM:PE 11.9.4.1。原场景只读观察，另建不存档的受控试验路。隔离试验共 66,560 趟、690 次同段反向。双峰 72 对 12、入口最小间距 22 时，队列规则节时 37.8%，反向 P95 增 3.4%。收益主要来自入口等待。[环境约束](docs/game-environment.md)包含旧资源和退出阶段错误。
- **入口复核**　独立间距标定后，[6 单位间距的 86,472 趟](study/results/native-summary.csv)全部完成。72、108、144 对 12 三个负荷下节时 2.56%、16.66%、49.30%。11 月过车量每 50 辆折成一辆，耗时增加 0.08%，未见稳定收益。
- **共用出口**　[游戏 48,240 趟](study/results/merge-summary.csv)全部完成，280 次换向。144/12/12 的可预测高峰中，固定、定时和队列规则分别耗时 987.6、641.5、661.7 帧。队列规则总时间下降 33.0%，入路后增加 0.8%。主路流量减半时总节时只有 0.4%。
- **区域**　[联通 SUMO 试验](study/results/region.csv)下游畅通时平均节时 22.3%，受阻时保持 2/2。另在支路高负荷下用五个种子选配时，[20 组新种子](study/results/signal-eval.csv)在相同 16 秒支路绿灯下节时 22.8%，两策略各用优化配时则差 28.4%。
- **外部计数**　[11 月隧道过车量](study/data/nov-hourly.csv)共 481,536 辆次。均匀模拟发车节时 1.08%，[进城方向十分钟分布](study/results/ten.csv)下节时 0.94%。既有通勤借道会影响这些过车量，不提供现实的 2/2 对照或实地节时。
- **复核**　项目根目录运行 `python -BS study/verify.py`。包括逐车记录、关闭及复开、对照输入、汇总及错误注入检查。原先导 180 次和本轮 SUMO 共 2,608 条结果，97 条重跑字段一致。两批最小车距不足车长的试验[独立留档](study/data/rejected/)并排除。
- **范围**　[项目导图](docs/Tidal-plan.md)、[阶段日志](docs/session-log.md)和[系统定义](docs/system-definition.md)。先仿真，实体原型、真实道路和对外发布暂缓。AI 交付，未评估个人独立能力，人工时长未记录。共享来源哈希与[既有接入记录](docs/github-sync-2026-11-02.md)一致。
- **已执行的非视觉计划**　[跨城市潮汐车道系统](docs/Tidal-plan.md)。先只读提取并验证简化路网，再推进有限局部观测、分区协同、自主移栏与跨城随机事件对照。4.1–4.4 只用游戏状态。1.0 保留作基线，验证通过后按新增授权独立执行 4.5。
- **4.1 已验证**　[交互路网](output/Tidal-Atlas.html)覆盖 5 座城市。6,124 个有向路段归约为 3,371 条边，逐一核对 12,472 条车道。实测连续行程重建误差为零，前期均值预测的平均绝对误差为 39.6–97.3 帧。[核验表和范围](regional/README.md)记录缺测和退出错误。4.2 仅用有限断面供控制，独立评估与固定车道对照。
- **4.2 已验证**　[开发组对照](regional/results/dev/overview.csv)同一批 40 组请求，两处断面节时 8.05%，随机两处 1.45%，已知方向定时 10.63%。反向 P95 增逾 10% 的案例分别为 3、0、9 组。复用 [SUMO](regional/results/dev/sumo-summary.csv)做独立检查。记录[哈希与留出种子](regional/control/frozen.json)。4.3 沿用同一个决策源文件。
- **4.3 原版 2.0 机构与控制已验证**　[启动分节护栏](启动分节护栏.cmd) · [用法](regional/show/使用说明.md) · [比较设计和数据](regional/show/README.md)。游戏内 12 轮对应 4,384 趟、16 次换向。两处断面与轮式分节护栏合用时，早、晚峰分别节时 29.18%、30.25%，两次排队峰值均从 30 降至 15。均衡车流没有换向。模拟速度不代表真实机构性能。已验证清空信号缺失时保持静止。[双峰回放](output/Tidal-Regional.html)、[实录](output/Tidal-Regional.mp4)、[原英文报告](output/pdf/Tidal-Regional-2.0.pdf)和[原游戏包](output/Tidal-Regional.zip)已复核。安装包实机晚峰 31.29%，与正式矩阵分列。
- **4.3 非视觉修订版 2.1.1**　[当前游戏包](output/Tidal-Regional-2.1.1.zip) · [英文简报](output/pdf/Tidal-Regional-Results.pdf) · [故障和回归](regional/show/cadence/README.md)。按 16 帧位置刷新周期测速，复开后须新投票。12 轮、4,384 趟、16 次换向。双断面与分节护栏早晚峰合计节时 29.83%，平均峰值排队 29.5→15。反向平均多耗时 0.77%。独立安装测试早峰节时 27.39%。1.0 未覆盖。
- **4.4 跨城已验证**　[冻结方案](regional/control/frozen.json)下五城各 120 组，22 种策略，另跑 SUMO 336 次。开发城另报。[四座留出城](regional/results/test/overview.csv)每个方案 1,265,635 趟，合并节时为定时 18.26%、两处拓扑选址 12.85%、随机两处 4.47%。反向 P95 增逾 10% 的场景为 249、201、87 组。拓扑两处有 32/480 组总耗时变差。扣除接入排队后仍有收益。简化模型含实际路网、路径片段和合成需求，未在开放存档借道。
- **反向保护追加实验**　[五座已用城市及新种子](regional/protection/README.md)，双断面超限数从 210 降至 61 组，节时从 11.28% 降至 6.34%。更早否决降至 16 组，节时 3.23%。独立提供原始结果，未修改游戏发布版。
- **4.5a–b 图像留出测试已验证**　[相机回放](output/Tidal-Camera-Lab.html) · [逐段数据](regional/vision/evidence/performance.csv) · [自动标注和模型](regional/vision/README.md)。5 座游戏城市 40 段共 32,064 帧。2 座训练城筛出 16,800 帧训练，1 座选型城，2 座图像留出城。留出 596 次过线，选定模型匹配 337 次、误计 22 次、漏计 259 次，F1 为 0.706。两段桥下远检测线完全漏计，另建[独立诊断](regional/vision/sightlines.md)。保留全部失败记录。
- **4.5c 游戏内实测已复核**　[冻结设计](regional/sight/test_plan.md)下的 15 次游戏启动共完成 75 轮、27,400 趟、100 次换向。中央单镜头 10 轮高峰节时 31.11%，合计 325 趟车用了借道车道。全程平均少 179.96 帧，其中入口少 179.71 帧，入路后少 0.25 帧。反向平均多耗时 0.31%，最差一轮的反向 P95 增加 3.57%。[对照及限制](regional/sight/findings.md)
- **测点预算**　两端协同节时 30.74%，五相机 28.35%，五断面完整计数 30.61%。中央单镜头保留了 101.64% 的完整计数收益，五组需求的重抽区间为 95.80–108.68%。只适用于这条试验路。单点看不到远端回溢。[区间守恒](regional/sight/stock.md)和[停驶错向](regional/sight/shadow.md)单列。
- **4.5d 跨城诊断已复核**　[高低镜位](output/Tidal-Mounts.html)同场景 1,536 对图像。两段桥下低镜位匹配 99/154 次过线，另一段从 26/36 降至 19/36。独立追加 [Tornado Country](regional/confirm/README.md) 与 [Alpine Villages](regional/curb/README.md)，各采 3,072 帧。在这两座较空的城市，按实测车道宽度缩小范围降低存量误差，两城均无应调节样本。
- **4.5e 选址和误调反例**　[九处路段](regional/commission/README.md)前半段只看高机位，后半段独立重启跟踪。选址对两座桥调低，找回 47/76 次过线，但 5 次应借道只判断正确 1 次，另多报 1 次。低速方向记忆在旧十段回放将正确调节由 33/72 提到 42/72，在另一批道路又漏掉两次正确调节并多报两次。以上变化均未替换正式版本。开放路网的误报、漏报和受阻下游仍需验证。
- **工作区**　任务开始时 Git 已报告 `SAM Projcet 1.pdf` 缺失。未恢复或改动该文件，[历史审查](docs/source-review.md)与页面证据仍在。

## Source publication — 2026-11-02

Task `20261102-github-sync`: current project materials prepared for GitHub. See [publication record](docs/github-sync-2026-11-02.md) for scope, verified shared-source hashes, checks and upload outcome. Simulation and hardware statuses are unchanged.

Source publication for `20261102-github-sync` verified on 2026-11-02: https://github.com/Cedar-Knight/Tidal, source snapshot `4f8b436ec2e3158135e469a16b82b50943f09347`. Final closeout records are committed separately; existing engineering and learning tasks retain their prior status.
