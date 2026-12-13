# Tidal 当前状态

更新于 2026-12-13（Asia/Shanghai） · Tidal Lane / Flow Barrier

- **本轮交付**　[英文报告](output/pdf/Tidal-Lane-Study.pdf)、[实验包及复跑说明](study/README.md)和[研究设计记录](study/design.md)。用户要求非视觉感知，直到再次明确要求。使用游戏状态与官方过车量，所有节时均为模拟值。
- **游戏**　实测一代 1.21.2-f5，TM:PE 11.9.4.1。原场景只读观察，另建不存档的受控试验路。主试验 66,560 趟、690 次同段反向。双峰 72 对 12、入口最小间距 22 时，队列规则节时 37.8%，反向 P95 增 3.4%。收益主要来自入口等待。[环境约束](docs/game-environment.md)包含旧资源和退出阶段错误。
- **入口复核**　独立间距标定后，[6 单位间距的 86,472 趟](study/results/native-summary.csv)全部完成。72、108、144 对 12 三个负荷下节时 2.56%、16.66%、49.30%。11 月过车量每 50 辆折成一辆，耗时增加 0.08%，未见稳定收益。
- **共用出口**　[游戏 48,240 趟](study/results/merge-summary.csv)全部完成，280 次换向。144/12/12 的可预测高峰中，固定、定时和队列规则分别耗时 987.6、641.5、661.7 帧。队列规则总时间下降 33.0%，入路后增加 0.8%。主路流量减半时总节时只有 0.4%。
- **区域**　[联通 SUMO 试验](study/results/region.csv)下游畅通时平均节时 22.3%，受阻时保持 2/2。另在支路高负荷下用五个种子选配时，[20 组新种子](study/results/signal-eval.csv)在相同 16 秒支路绿灯下节时 22.8%，两策略各用优化配时则差 28.4%。
- **外部计数**　[11 月隧道过车量](study/data/nov-hourly.csv)共 481,536 辆次。均匀模拟发车节时 1.08%，[进城方向十分钟分布](study/results/ten.csv)下节时 0.94%。既有通勤借道会影响这些过车量，不提供现实的 2/2 对照或实地节时。
- **复核**　项目根目录运行 `python -BS study/verify.py`。包括逐车记录、关闭及复开、对照输入、汇总及错误注入检查。原先导 180 次和本轮 SUMO 共 2,608 条结果，97 条重跑字段一致。两批最小车距不足车长的试验[独立留档](study/data/rejected/)并排除。
- **范围**　[项目导图](docs/Tidal-plan.md)、[阶段日志](docs/session-log.md)和[系统定义](docs/system-definition.md)。先仿真，实体原型与视觉、真实道路和对外发布暂缓。AI 交付，未评估个人独立能力，人工时长未记录。共享来源哈希与[既有接入记录](docs/github-sync-2026-11-02.md)一致。
- **下一任务**　验证开放游戏路网中的自然交通、动态改道和旧路径通行。持续记录支路、反向和下游代价。封口及车辆归属不能保证时仅观测。
- **工作区**　任务开始时 Git 已报告 `SAM Projcet 1.pdf` 缺失。未恢复或改动该文件，[历史审查](docs/source-review.md)与页面证据仍在。

## Source publication — 2026-11-02

Task `20261102-github-sync`: current project materials prepared for GitHub. See [publication record](docs/github-sync-2026-11-02.md) for scope, verified shared-source hashes, checks and upload outcome. Simulation and hardware statuses are unchanged.

Source publication for `20261102-github-sync` verified on 2026-11-02: https://github.com/Cedar-Knight/Tidal, source snapshot `4f8b436ec2e3158135e469a16b82b50943f09347`. Final closeout records are committed separately; existing engineering and learning tasks retain their prior status.
