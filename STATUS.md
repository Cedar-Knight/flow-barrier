# Tidal 当前状态

更新于 2026-12-13（Asia/Shanghai） · Tidal Lane / Flow Barrier

- **阶段**　先模拟后原型。已完成[一代游戏实验方案](docs/simulation-validation.md)和 SUMO 单段预实验，尚无游戏内效益结论。
- **目标**　多路观测判断是否借道，降低 A、C 经 J 接入 B 的双向总车时，检查反向、支路与下游代价。道路形状、四车道假设与通过门槛均为方案提案。
- **已有证据**　[单段预实验](docs/evidence/sumo-pilot/README.md)的 180 次合成运行全部完成，另重跑 18 次逐字段一致。准点时刻表较好，错峰观测规则较好，双向均衡应保持。两种潮汐情境约 96% 的观测规则收益来自少等入场。
- **游戏环境**　[只读复核](docs/game-environment.md)发现一代 1.21.1-f9 旧日志、TM:PE 和 Harmony 加载记录，Steam 构建号可能变化。当前游戏版本、存档内生效、计量以及安全动态切换未验。
- **下一任务**　在独立母档预热，锁定版本、道路、需求与消车设置。先验证 2/2 的双向过线、队尾与 B 末端到达，再单独比较等宽 3/1。需要确认旧路径不能闯入后才测试换向。
- **范围**　[旧源码](docs/source-review.md)仅供参考。保留[五模块](docs/architecture-draft.md)，状态输入、视频识别、实际动作分开验收。硬件恢复、道路部署与外部发布不在本轮。
- **记录**　[计划导图](docs/Tidal-plan.md)与[阶段日志](docs/session-log.md)。已核对共享来源与[既有接入记录](docs/github-sync-2026-11-02.md)一致。AI 方案交付，未评估个人独立能力，人工投入时间未记录。
- **工作区**　任务开始时 Git 已报告 `SAM Projcet 1.pdf` 缺失。未恢复或改动该文件，[历史审查](docs/source-review.md)与页面证据仍在。

## Source publication — 2026-11-02

Task `20261102-github-sync`: current project materials prepared for GitHub. See [publication record](docs/github-sync-2026-11-02.md) for scope, verified shared-source hashes, checks and upload outcome. Simulation and hardware statuses are unchanged.

Source publication for `20261102-github-sync` verified on 2026-11-02: https://github.com/Cedar-Knight/Tidal, source snapshot `4f8b436ec2e3158135e469a16b82b50943f09347`. Final closeout records are committed separately; existing engineering and learning tasks retain their prior status.
