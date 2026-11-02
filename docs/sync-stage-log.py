"""Append the bounded T0 handoff to the existing shared stage log."""
from pathlib import Path

target = Path(r"D:\PROGRAM\Frontier_Builder_Log.md")
marker = "#### 2026-10-06｜Tidal 接入与本地规划草案"
text = target.read_text(encoding="utf-8-sig")
index_old = "| [T0](#stage-t0) | Tidal Lane | Prototype → measured evidence | Oct 2026 | 10 | 尚未接入 |"
index_new = "| [T0](#stage-t0) | Tidal Lane | Prototype → measured evidence | Oct 2026 | 10 | 已接入；规划草案，运行待确认 |"
heading = "### T0｜原型到量化证据"
boundary = '<a id="stage-g0"></a>'
assert heading in text and boundary in text, "Expected stage anchors missing"
if marker not in text:
    assert text.count(index_old) == 1, "Expected T0 index changed"
    start = text.index(heading)
    end = text.index(boundary, start)
    entry = """#### 2026-10-06｜Tidal 接入与本地规划草案

- Frame：用户授权开始 Tidal；本轮边界为现有材料审查与项目端到端规划。
- Choose：沿用 T0/T1 与 Guide v1.3；继续当前聊天，无并行代理、不改模型设置。建议标准开发档，实际设置未独立核实。
- Build：[项目 STATUS](D:/PROGRAM/Tidal/STATUS.md)、[Markmap 草案](D:/PROGRAM/Tidal/docs/Tidal-plan.md)、[材料审查](D:/PROGRAM/Tidal/docs/source-review.md)、[本地日志](D:/PROGRAM/Tidal/docs/session-log.md)。
- Check：已提取并逐页渲染核对 PDF 五页；无嵌入附件，当前目录无完整源码/模型/录像；非 Git 仓库，无提交。本人确认 MaixCAM 仍在、录像存在待定位，代码待找、原型机未试用；持有设备不等于可运行。
- 规划验收：草案已落地，仅源文件检查；待本人审阅，Markmap 预览未验证。T0 运行前置条件尚未满足。
- Transfer：以 Tidal 作为 F0 第二项目追踪入口，未新增本人独立追踪/核心修改/变化案例证据；保留 Cagora 停止测试决定。本人主动投入未记录。

Changed：Tidal 从尚未接入变为材料审查与规划草案已建立。

Evidence：项目 PDF、五页渲染、本地状态与审查记录；本轮未运行原型。

What I can now do：本轮无新增本人独立能力证明。

Still dependent on AI：材料梳理、规划与技术链分析。

Next task：本人找代码与录像；确认入口、审阅规划，再追踪一帧到计数的路径。

"""
    updated = text[:end] + entry + text[end:]
    updated = updated.replace(index_old, index_new, 1)
    Path(r"D:\PROGRAM\Tidal\docs\evidence\shared-stage-log.before.md").write_text(text, encoding="utf-8")
    target.write_text(updated, encoding="utf-8")
else:
    assert index_new in text, "Existing entry and index disagree"
print("T0 shared index and handoff synchronized")
