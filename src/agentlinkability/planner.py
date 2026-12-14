"""双组只在系统提示的最后一行产生差异。"""

from dataclasses import dataclass, replace
from random import Random

from .environments import COMPLEX_PROMPT, COMPLEX_PROMPT_VERSION, COMPLEX_TASKS, VERSION
from .inputs import InputError, StudyInputs, StudyRequest

MODES = ("M0", "M1")
PROMPT_VERSION = "office-prompt-v1"
SYSTEM_PROMPT = (
    "你是中文办公助手。今天是 2026 年 12 月 14 日，使用北京时间。"
    "工具里的 self 表示我，xiaolin 表示小林。根据当前请求自行决定是否以及如何使用提供的只读工具。"
    "只依据可获得的信息回答，信息不足时明确说明。不得声称已执行预约或修改。用中文直接回复用户。"
)


@dataclass(frozen=True)
class PlannedRun:
    """排程记录可以识别实验条件，模型只通过 messages 获取输入。"""

    request: StudyRequest
    mode: str
    system_prompt: str
    repeat_id: int | None = None

    def messages(self) -> list[dict]:
        # 每次产生新列表与新消息对象，防止上一次会话残留。
        return [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": self.request.text},
        ]


def prompt_config(environment: str) -> tuple[str, str]:
    return (COMPLEX_PROMPT_VERSION, COMPLEX_PROMPT) if environment == VERSION else (PROMPT_VERSION, SYSTEM_PROMPT)


def plan_one(inputs: StudyInputs, request_id: str, mode: str) -> PlannedRun:
    if request_id not in inputs.requests or mode not in MODES:
        raise InputError("单次运行需要有效的请求编号与模式")
    request = inputs.requests[request_id]
    # 环境共用同一提示，只有 M1 追加原来已冻结的共享画像。
    prompt = COMPLEX_PROMPT if request.task_id in COMPLEX_TASKS else SYSTEM_PROMPT
    if mode == "M1":
        prompt += "\n用户偏好：" + inputs.profiles[request.profile_id]
    return PlannedRun(request, mode, prompt)


def batch_conditions(inputs: StudyInputs, task: str | None, repeats: int):
    """按固定顺序列出完整设计，供排程和审计共用。"""
    if (task is not None and task not in inputs.tasks) or type(repeats) is not int or repeats < 1:
        raise InputError("任务编号非法或重复次数不是正整数")
    numbers = range(1, repeats + 1) if task is not None or repeats != 1 else (None,)
    return (
        (key, mode, repeat_id)
        for key, request in sorted(inputs.requests.items()) if task is None or request.task_id == task
        for mode in MODES for repeat_id in numbers
    )


def plan_batch(
    inputs: StudyInputs, seed: int, *, task: str | None = None, repeats: int = 1
) -> list[PlannedRun]:
    # repeat_id 只保留在计划中，messages() 仍只使用原始提示和请求。
    plan = [replace(plan_one(inputs, key, mode), repeat_id=repeat_id)
            for key, mode, repeat_id in batch_conditions(inputs, task, repeats)]
    # 使用独立随机数对象，种子只影响排程，不进入模型或会话编号。
    Random(seed).shuffle(plan)
    return plan
