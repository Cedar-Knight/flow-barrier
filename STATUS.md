# Tidal 当前状态

更新：2026-10-06（Asia/Shanghai）

- Current Phase：模拟验证优先；具体原型延后。
- Active Project：Tidal Lane / Flow Barrier。
- Current Objective：多道路视频输入，判断城市区域内某条道路是否需要增加车流容量，并调整潮汐车道；旧代码仅作参考。
- Current Task：本人确认 1.21.1-f9；进入 Choose，候选 TM:PE 稳定版与 Harmony 的最小加载检查，之后验证方向分配与结果记录。
- Completed：读取项目 PDF 五页；只读审查新加入的两份 Python 与一份 Arduino 程序，记录可借鉴模块与边界。
- Completed：建立[最小道路模型草案](docs/minimal-road-model.md)及交互示意图；736/320 宽度交互与排版检查通过。道路拓扑/车道数为假设，未进行交通效果或实体动作测试。
- Current Decisions：本人明确旧代码与目标差距很大，准备重新设计；保留旧源码与旧计划快照，不默认修补或运行。继续本聊天完成需求界定，无并行代理；新目标边界确定后再判断是否需要新聊天。
- Current Decisions：本人要求更快节奏；跳过基础问答，AI 直接提出完整设计与验证草案，仅保留影响方向的取舍。本人已正确指出下游 B 堵塞时不应增加 A 的入城车道；尚非完整区域规则验收。
- Current Decisions：本人最新提出先模拟验证，有效后才讨论原型；取代第一版必须实体执行的安排。平台名称尚未确认，不推定为 Cities: Skylines。
- 平台确认：本人已确认 Cities: Skylines；一代/二代与安装状态待回复。[模拟验证草案](docs/simulation-validation.md)已建立；一代 TM:PE 作者资料已核对，尚未确认真实车道反向/自动接入能力。
- Blockers：模组在 f9 的实际加载、道路方向容量调整与观测/记录能力未验证；评价量未定；当前 UI 工具不能直接操作本机游戏。
- Next：确认游戏入口 → 单段道路能力核对 → 区域对照实验 → 结果解释 → 决定是否进入原型阶段。

详细计划：[Tidal Markmap](docs/Tidal-plan.md)。已标明重设计优先、旧复现路径延期；新架构未定稿，待本人需求与审阅。仅检查 Markdown 源文件，未验证 Markmap 预览。

证据：[材料审查](docs/source-review.md)、[阶段日志](docs/session-log.md)、原件 [SAM Projcet 1.pdf](SAM%20Projcet%201.pdf)。

当前需求：[新系统定义](docs/system-definition.md)。多道路协同是本人新目标，超出旧 T0 的原型复现范围；不自动沿用旧预算与日期。

架构候选：[五模块与数据契约](docs/architecture-draft.md)。尚未运行、未冻结硬件部署或算法。

环境证据：[游戏安装核对](docs/game-environment.md)：安装路径有效，已查路径未发现 TM:PE；游戏未启动，不把引擎版本当作游戏补丁版本。

项目验收：未运行；学习验收：尚未进行本人独立追踪、修改与变化案例。

版本管理：当前目录不在 Git 仓库内；本轮新增文档、保留原件，无提交。本人主动投入时长未记录。

总日志同步：自动审批拒绝项目外写入，共享日志未修改；本地摘要与同步脚本已准备，待本人批准。

## Source publication — 2026-11-02

Task `20261102-github-sync`: current project materials prepared for GitHub. See [publication record](docs/github-sync-2026-11-02.md) for scope, verified shared-source hashes, checks and upload outcome. Simulation and hardware statuses are unchanged.

Source publication for `20261102-github-sync` verified on 2026-11-02: https://github.com/Cedar-Knight/Tidal, source snapshot `4f8b436ec2e3158135e469a16b82b50943f09347`. Final closeout records are committed separately; existing engineering and learning tasks retain their prior status.
