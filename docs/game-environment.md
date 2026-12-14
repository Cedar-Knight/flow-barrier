# Cities: Skylines 一代环境与复用证据

## 2026-12-14 可交互演示

- [TidalShow 1.0](../demo/README.md) 沿用研究试验的启动、车辆与道路管理方法。默认入口是[专用启动器](../启动潮汐车道.cmd)。也可从主菜单模组选项请求同一场景。在游戏内已载入的城市不接受启动请求。测试只加载 Mass Transit 的内置 Fix the Traffic。
- 两条路各设四条物理车道，每条对应三个原生 HighwayRamp 路段。两组收到同批请求。记录实际路径的中段编号、中线通过时刻、带正负号的位移和车道复原。入口最小间距为 6 个游戏长度单位，完成线与回收线分别距入口 150、165 单位。核对脚本见 [verify.py](../demo/verify.py)。
- 同一组路段停止接收车辆，既有车退出后扫描游戏中已生成的车辆。清空、移栏和复查期间按状态复核。移栏 576 模拟帧，翻转路段方向后再检查 128 帧。移栏车、滚轮、隔离栏、门架与标线由程序生成。演示镜头隐藏道路装饰层，避免重复路灯穿过邻道，不更改共享路网模板。
- [验证记录](../demo/evidence/README.md) 单列游戏自身强制暂停、手动暂停、中途重播和旧资源警告。正式版直接读取车辆管理器。检查画面与录制使用独立的 Test 构建，数据只从仿真流向显示。开发版原始日志含机器路径，不入包。

## 2026-12-13 至 14 日实验运行

Steam 客户端启动后完成游戏更新，实测为 1.21.2-f5-steam-win，Steam build 25432556。运行日志显示 TM:PE 11.9.4.1 STABLE / 11.9.4.25100 和寻路补丁已加载。直接用 C# 读取游戏管理器和模拟帧。没有修改共享道路模板，也未使用视频或图像输入。测试需要已安装的 Mass Transit 和内置 Fix the Traffic 场景。

- 每次从内置场景全新加载，创建独立实验道路，仅在进程内运行。研究插件不写入存档。记录[城市观测](../study/data/city/run.txt)、[首批正式试验](../study/data/game/main1/run.txt)和[复跑步骤](../study/README.md)。游戏原场景有旧资源缺失警告，包括 Two Lane Highway 及其高架版，原城市的交通诊断有此限制。受控轨道另外创建 HighwayRamp，车辆为 Sedan / PassengerCarAI。
- 联通试验使用两条 Highway 作为下游，各有三条汽车车道。反转三段 HighwayRamp，保留接入路口的连接段不变。每次分配主路和支路车辆到不同的外侧车道。核对接入段 ID、共享段 ID、目标车道、路径车道、通过时刻和车距，见[联通试验复核](../study/model/merge.py)。不能由此估算单车道强制合流、开放城市动态绕路或公共车辆优先权的效果。
- [定周期信号试验](../study/game/connected/Signals.cs)只设置新建试验路口，用游戏自带的 RoadBaseAI 信号状态，主路、支路绿灯分别为 144 和 96 帧，中间各隔 8 帧全红。两种布局共用时序。每帧记录写入前后的回读，不把当前信号等同于驾驶员实际看到的灯色。参考 [TM:PE 信号补丁](https://github.com/CitiesSkylinesMods/TMPE/blob/11.9.4.1/TLM/TLM/Patch/_RoadBaseAI/SetTrafficLightStatePatch.cs)和[车辆行为](https://github.com/CitiesSkylinesMods/TMPE/blob/11.9.4.1/TLM/TLM/Manager/Impl/VehicleBehaviorManager.cs#L1360-L1376)。没有为玩家道路启用自定义配时。
- [延长原城观测](../study/game/Watch.cs)只读取节点 12489 和五条接路的路径、方向、速度及信号。将道路 ID、车辆 ID 和相邻样本匹配，用真实游戏路径转移验证流向。该模式没有借道控制和视觉输入。
- 不假定全局自动消车开关或特殊车辆豁免。受控实验检查每辆车逐帧连续、出口前存在、出口后回收及换向互斥。原有城市车辆没有同等级记录。部分退出阶段日志含寻路或对象清理错误，按退出标记分开统计，见[检查记录](../study/results/engine-checks.csv)。
- SHA-256 为 `3D8F659993C54BA0444136ABBB8C3B07FBF10786337DC0F1CAA9BC5E3275A74C`（场景）和 `EA319CA84D96EA004FC413762370AE32F08279ED9EE6B164BE97016B05265FAD`（Assembly-CSharp.dll）。复查两项 TM:PE 组件与下文相同。不分发游戏资产、DLL 或包含个人路径的日志。

## 2026-12-13 早期只读复核（运行前）

**直接从独立测试存档做读数检查。** 本机已经有两个工坊包，先核对实际版本和开关。今天没有启动游戏、安装模组、修改 Steam、游戏配置或存档。

| 位置 | 查到的证据 | 仍需在存档验证 |
| --- | --- | --- |
| `D:/steam/steamapps/appmanifest_255710.acf` | buildid 22724702，TargetBuildID 25432556，StateFlags 6。两构建号不同 | 下次运行重新读取实际补丁号，不把目标构建当成已运行版本 |
| `common/Cities_Skylines/Cities_Data/output_log.txt`，2026-10-06 | 第 60 行为 1.21.1-f9-steam-win。763、813、833 行分别记录 CitiesHarmony、TMPE.API、TrafficManager 程序集加载。849 行记录 Harmony 安装成功 | 日志来自旧会话。1104 行有 TMPE_Keybinds 设置提示，不能据此推断成功或失败。需验证界面、开关、读数更新与重载 |
| `workshop/content/255710/1637663252` | TMPE.API.dll 与 TrafficManager.dll 的文件版本均为 11.9.4.25100 | 文件版本不等同于发行标签。下文用 11.9.4.1 源码作接口参考，未验证二进制与标签一一对应 |
| `workshop/content/255710/2040656402` | CitiesHarmony.dll 和 CitiesHarmony.Harmony.dll 已在磁盘 | 保留现有依赖。首轮无须为 Tidal 添加运行时补丁 |
| 游戏用户目录 | 扫描的本地 Saves 目录当时为空 | 未检查云端存档，不推断玩家没有城市。新建隔离测试存档，保留未动的母档 |

路径后两项相对 `D:/steam/steamapps/`。SHA-256 指纹用于下次识别变化，不分发专有游戏文件。

```text
247C1B4061C8E9F4EC7D1870FC9E8AD41182D28D8F297B0640CA15761410F127  TMPE.API.dll
2CD504E24B4D89A7361E037610BD5A6BFFC8C2184BF62094F9D3F32CE86A52DF  TrafficManager.dll
6C9B1B24D024DAC943A0B71F415516BFF5B15DCF872BB218CD6DE669FF894FE1  CitiesHarmony.dll
466586ADB50DCC2E1382D9F7683FA50FEBA82A376D736FB65F1C34A53D0B9C90  ICities.dll
```

### 可从哪里接入

本机只核对了文件和符号字符串。ICities.dll 可见 `ThreadingExtensionBase`、`OnAfterSimulationFrame`，TMPE.API.dll 可见 `IManagerFactory`、`GetLaneTrafficData`、`AreLanesConnected` 等。以下链接核对至作者发行源码。Context7 未匹配 TM:PE，实际兼容性和调用时机仍需测试。

1. C# 只读插件从加载完成后的模拟帧开始采集，按路段 ID、车道索引和方向缓存映射。先试 [Implementations.ManagerFactory](https://github.com/CitiesSkylinesMods/TMPE/blob/11.9.4.1/TLM/TMPE.API/Implementations.cs) 与 [ITrafficMeasurementManager](https://github.com/CitiesSkylinesMods/TMPE/blob/11.9.4.1/TLM/TMPE.API/Manager/ITrafficMeasurementManager.cs)。优先读缓存，失效时明确标缺测。
2. [LaneTrafficData](https://github.com/CitiesSkylinesMods/TMPE/blob/11.9.4.1/TLM/TMPE.API/Traffic/Data/LaneTrafficData.cs) 的速度是相对量。[实现](https://github.com/CitiesSkylinesMods/TMPE/blob/11.9.4.1/TLM/TLM/Manager/Impl/TrafficMeasurementManager.cs)会缩减或重置 trafficBuffer。用车辆过线事件另算去重流量和畅通时间，禁止把缓冲值当辆/分钟或把缺数据当畅通。
3. [ILaneConnectionManager](https://github.com/CitiesSkylinesMods/TMPE/blob/11.9.4.1/TLM/TMPE.API/Manager/ILaneConnectionManager.cs) 可查连接。[IVehicleRestrictionsManager](https://github.com/CitiesSkylinesMods/TMPE/blob/11.9.4.1/TLM/TMPE.API/Manager/IVehicleRestrictionsManager.cs) 有车型权限操作。这两个接口都未给出直接、安全的整段换向动作。[限制](https://doc.tmpe.me/vehicle-restrictions.html)存在寻路惩罚和例外，[连接](https://doc.tmpe.me/lane-connectors.html)受已有路径和紧急车辆影响。必须独立验证旧路径、入口和在途车辆。
4. [关闭拥堵消车](https://doc.tmpe.me/toggle-despawn.html)并核对过滤类别。保留逐车去向核账，监测绕行、寻路失败和提前消失。设置开关本身不构成零消车证据。

下一步见[当前实验方案](simulation-validation.md)。下方为旧查验记录，安装和模组状态由以上新证据更新。

## 2026-10-06 历史记录

当时未启动游戏、订阅模组、修改配置或存档。

### 当时证据

- 本人提供路径：D:/steam/steamapps/common/Cities_Skylines。
- 已确认 Cities.exe、Cities_Data/Managed/Assembly-CSharp.dll 等游戏文件存在；Steam appmanifest_255710.acf 名称为 Cities: Skylines，StateFlags=4，buildid=22724702。
- 此 Steam 库的 workshop/content/255710 目录不存在；检查的本地用户 Addons 路径亦不存在。游戏 Files/Mods 仅发现内置困难、无限金钱/资源/土壤、解锁和模板文件。未在这些路径发现 TM:PE/Harmony；不排除其他用户目录、启动参数指定路径或尚未下载的订阅。
- Cities.exe 的 5.6.7.15207619 是引擎文件版本，不作为游戏补丁版本。二进制内散落版本字符串也不足以认定运行版本。游戏主菜单/运行日志尚未核对。
- 本人随后提供主菜单游戏版本：1.21.1-f9；来源为本人观察，本轮未直接查看游戏画面。
- Steam 库文件列出的库路径为 D:/steam；此前注册入口查找失败已由本轮明确路径弥补，不再作为安装缺失线索。

### 当时的工具候选与未验证能力

TM:PE 作者 [主项目](https://github.com/CitiesSkylinesMods/TMPE) 与 [安装说明](https://doc.tmpe.me/installation.html)支持 Steam 订阅和主菜单 Content Manager → Mods 启用。当前 [稳定版页面](https://steamcommunity.com/sharedfiles/filedetails/?id=1637663252)列出 Harmony 依赖。此为工具候选，未替本人订阅或安装。

TM:PE 的转向/连接工具不作为真正动态潮汐方向切换的证明。道路布局工具/资产与交通记录方式必须在实际版本核实后选择；避免先装一批模组再找可行性。

### 当时计划的下一次检查

本人打开游戏到主菜单，确认游戏版本和内容管理中的实际模组/资产。当前可调用 UI 工具只支持浏览器，不能直接操作本机游戏画面。

随后在独立测试存档检查一段道路的同总车道数不同方向分配，区分静态布局比较与运行中切换；观察车辆是否保留、连接是否正确、结果是否可记录。通过该能力门槛后再搭区域实验。

### 当时的最小启动候选

候选为 TM:PE 11.9.4.1 STABLE 与其 Harmony 依赖。作者 [变更日志](https://raw.githubusercontent.com/CitiesSkylinesMods/TMPE/master/CHANGELOG.md)明确 11.9.4.0 内部版本检查适配 1.21.1-f5，随后 11.9.4.1 修复路径查找问题；本轮未找到作者明确针对 f9 的实测结论，不能写成已确认完全兼容。

本人退出游戏后，通过 Steam 订阅稳定版及依赖，再启动并在内容管理启用、建立独立测试存档，先检查加载与交通工具。该候选用于路口连接/交通规则控制，真正方向容量调整所需资产或接口仍需下一能力检查，不宣称 TM:PE 单独实现动态潮汐车道。未实际安装。
