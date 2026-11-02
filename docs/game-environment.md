# 游戏环境核对

2026-10-06，只读检查；未启动游戏、订阅模组、修改配置或存档。

## 当前证据

- 本人提供路径：D:/steam/steamapps/common/Cities_Skylines。
- 已确认 Cities.exe、Cities_Data/Managed/Assembly-CSharp.dll 等游戏文件存在；Steam appmanifest_255710.acf 名称为 Cities: Skylines，StateFlags=4，buildid=22724702。
- 此 Steam 库的 workshop/content/255710 目录不存在；检查的本地用户 Addons 路径亦不存在。游戏 Files/Mods 仅发现内置困难、无限金钱/资源/土壤、解锁和模板文件。未在这些路径发现 TM:PE/Harmony；不排除其他用户目录、启动参数指定路径或尚未下载的订阅。
- Cities.exe 的 5.6.7.15207619 是引擎文件版本，不作为游戏补丁版本。二进制内散落版本字符串也不足以认定运行版本。游戏主菜单/运行日志尚未核对。
- 本人随后提供主菜单游戏版本：1.21.1-f9；来源为本人观察，本轮未直接查看游戏画面。
- Steam 库文件列出的库路径为 D:/steam；此前注册入口查找失败已由本轮明确路径弥补，不再作为安装缺失线索。

## 工具候选与未验证能力

TM:PE 作者 [主项目](https://github.com/CitiesSkylinesMods/TMPE) 与 [安装说明](https://doc.tmpe.me/installation.html)支持 Steam 订阅和主菜单 Content Manager → Mods 启用。当前 [稳定版页面](https://steamcommunity.com/sharedfiles/filedetails/?id=1637663252)列出 Harmony 依赖。此为工具候选，未替本人订阅或安装。

TM:PE 的转向/连接工具不作为真正动态潮汐方向切换的证明。道路布局工具/资产与交通记录方式必须在实际版本核实后选择；避免先装一批模组再找可行性。

## 下一实际检查

本人打开游戏到主菜单，确认游戏版本和内容管理中的实际模组/资产。当前可调用 UI 工具只支持浏览器，不能直接操作本机游戏画面。

随后在独立测试存档检查一段道路的同总车道数不同方向分配，区分静态布局比较与运行中切换；观察车辆是否保留、连接是否正确、结果是否可记录。通过该能力门槛后再搭区域实验。

## 当前工具选择：最小启动候选

候选为 TM:PE 11.9.4.1 STABLE 与其 Harmony 依赖。作者 [变更日志](https://raw.githubusercontent.com/CitiesSkylinesMods/TMPE/master/CHANGELOG.md)明确 11.9.4.0 内部版本检查适配 1.21.1-f5，随后 11.9.4.1 修复路径查找问题；本轮未找到作者明确针对 f9 的实测结论，不能写成已确认完全兼容。

本人退出游戏后，通过 Steam 订阅稳定版及依赖，再启动并在内容管理启用、建立独立测试存档，先检查加载与交通工具。该候选用于路口连接/交通规则控制，真正方向容量调整所需资产或接口仍需下一能力检查，不宣称 TM:PE 单独实现动态潮汐车道。未实际安装。
