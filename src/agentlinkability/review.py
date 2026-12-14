"""只在私有目录汇总运行状态、人工评分和同源配对示例。"""

from .planner import MODES, PlannedRun
from .runner import RunResult

PAIR_EXAMPLES = (
    ("同源", "v7m4", "g8v3"),
    ("同画像异源", "v7m4", "j6n4"),
    ("跨画像异源", "v7m4", "x5p8"),
)


def summarize(
    rows: list[tuple[PlannedRun, RunResult]], planned: dict[str, int], backend: str
) -> str:
    """结束状态只反映程序流程，初始评分全部交给研究者。"""
    title = "# 私有运行摘要"
    description = (
        "本批由离线脚本生成，仅验证工程流程，不能用于实测结论。"
        if backend == "offline" else "本批由真实后端采集，答案与偏好仍待人工复核。"
    )
    lines = [
        title, "", description, "",
        "| 模式 | 计划 | 实际 | 零调用 | 调用尝试 | 工具错误 | 模型重试 | 截断 | 失败 | 完成 | 已评分 | 答对 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode in MODES:
        group = [result for plan, result in rows if plan.mode == mode]
        values = [
            planned[mode], len(group), sum(not r.events for r in group),
            sum(len(r.events) for r in group), sum(e.status == "error" for r in group for e in r.events),
            sum(r.model_retries for r in group), sum(r.run_status == "truncated" for r in group),
            sum(r.run_status == "failed" for r in group), sum(r.run_status == "completed" for r in group), 0, 0,
        ]
        lines.append("| " + " | ".join(map(str, [mode, *values])) + " |")
    lines.extend(["", "评分初始为 pending。完成表示返回了最终答复，评分以评测卡片为准。"])
    # 原办公实验的固定配对示例只适用于包含这些请求的批次。
    if len(rows) != 24 or any(plan.repeat_id is not None for plan, _ in rows):
        return "\n".join(lines) + "\n"

    by_condition = {(plan.mode, plan.request.request_id): (plan.request, run.sid) for plan, run in rows}
    if not {left for _, left, _ in PAIR_EXAMPLES} <= {key for _, key in by_condition}:
        return "\n".join(lines) + "\n"
    lines.extend(["", "## 同一模式内的私有配对", "",
                  "| 模式 | 关系 | 左请求 | 右请求 | 左 sid | 右 sid |",
                  "| --- | --- | --- | --- | --- | --- |"])
    for mode in MODES:
        for expected, left, right in PAIR_EXAMPLES:
            if (mode, left) not in by_condition or (mode, right) not in by_condition:
                continue
            a, a_sid = by_condition[mode, left]
            b, b_sid = by_condition[mode, right]
            if a.user_id == b.user_id:
                relation = "同源"
            elif a.profile_id == b.profile_id:
                relation = "同画像异源"
            else:
                relation = "跨画像异源"
            # 示例采用附录指定配对，核对实际标签后再写入。
            if relation == expected:
                lines.append(f"| {mode} | {relation} | {left} | {right} | {a_sid} | {b_sid} |")
    lines.extend(["", "同一请求的 M0 与 M1 只用于比较实验条件。"])
    return "\n".join(lines) + "\n"
