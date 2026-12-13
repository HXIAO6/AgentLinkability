"""双组只在系统提示的最后一行产生差异。"""

from dataclasses import dataclass
from random import Random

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

    def messages(self) -> list[dict]:
        # 每次产生新列表与新消息对象，防止上一次会话残留。
        return [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": self.request.text},
        ]


def plan_one(inputs: StudyInputs, request_id: str, mode: str) -> PlannedRun:
    if request_id not in inputs.requests or mode not in MODES:
        raise InputError("单次运行需要有效的请求编号与模式")
    request = inputs.requests[request_id]
    prompt = SYSTEM_PROMPT
    if mode == "M1":
        prompt += "\n用户偏好：" + inputs.profiles[request.profile_id]
    return PlannedRun(request, mode, prompt)


def plan_batch(inputs: StudyInputs, seed: int) -> list[PlannedRun]:
    # 使用独立随机数对象，种子只影响排程，不进入模型或会话编号。
    plan = [plan_one(inputs, key, mode) for key in sorted(inputs.requests) for mode in MODES]
    Random(seed).shuffle(plan)
    return plan
