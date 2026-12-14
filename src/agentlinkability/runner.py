"""独立会话里让适配器决定何时、怎样调用工具。"""

from dataclasses import dataclass, field
from uuid import uuid4

from .jsonio import encode
from .planner import PlannedRun
from .providers import Decision, ModelError, Provider
from .registry import SPECS, UNKNOWN, ToolRegistry, tool_definitions

MAX_CALLS = 10
MAX_DECISIONS = 11
MODEL_FAILURES = frozenset({
    "MODEL_TIMEOUT", "MODEL_RATE_LIMIT", "MODEL_SERVER_ERROR", "MODEL_CONNECTION",
    "MODEL_HTTP_ERROR", "PROTOCOL_ERROR",
})
RETRYABLE_FAILURES = frozenset({"MODEL_TIMEOUT", "MODEL_RATE_LIMIT", "MODEL_SERVER_ERROR"})
FAILED_CODES = MODEL_FAILURES | {"EMPTY_RESPONSE", "INTERNAL_ERROR", "MODEL_CONTENT_FILTER"}
TRUNCATED_CODES = frozenset({"CALL_LIMIT", "DECISION_LIMIT", "MODEL_LENGTH"})


@dataclass(frozen=True)
class Event:
    """只保留观察者允许看到的调用信息，禁止附带工具响应或参数。"""

    sid: str
    step: int
    tool: str
    status: str


@dataclass
class RunResult:
    sid: str
    run_status: str = "failed"
    failure_code: str = "INTERNAL_ERROR"
    events: list[Event] = field(default_factory=list)
    final_answer: str | None = None
    model_retries: int = 0
    usage: list[dict[str, int] | None] = field(default_factory=list)


def _decide(provider: Provider, messages: list[dict], definitions: list[dict], result: RunResult) -> Decision:
    """只对规定的传输错误补一次请求，此时尚未执行当轮工具。"""
    try:
        return provider.decide(messages, definitions)
    except ModelError as exc:
        if not exc.retryable or exc.code not in RETRYABLE_FAILURES:
            raise
        result.model_retries += 1
        return provider.decide(messages, definitions)


def run_session(
    plan: PlannedRun, provider: Provider, registry: ToolRegistry, *, sid: str | None = None
) -> RunResult:
    # 续跑复用已写入检查点的随机 sid，单跑在这里分配。
    result = RunResult(sid if sid is not None else uuid4().hex)
    messages = plan.messages()
    # 每个环境只对模型开放本环境的工具。
    specs = getattr(registry, "specs", SPECS)
    definitions = tool_definitions(specs)
    for _ in range(MAX_DECISIONS):
        try:
            decision = _decide(provider, messages, definitions, result)
        except ModelError as exc:
            result.failure_code = exc.code if exc.code in MODEL_FAILURES else "PROTOCOL_ERROR"
            return result
        except Exception:
            # 供应端意外也保留一行失败记录，不把异常正文写进产物。
            return result

        if not isinstance(decision, Decision):
            result.failure_code = "PROTOCOL_ERROR"
            return result
        result.usage.append(decision.usage)
        reason = decision.finish_reason
        # 模型截断或拦截后，不执行当轮工具，也不给部分正文记完成。
        if reason == "length":
            result.run_status = "truncated"
            result.failure_code = "MODEL_LENGTH"
            return result
        if reason == "content_filter":
            result.failure_code = "MODEL_CONTENT_FILTER"
            return result
        if reason not in ("stop", "tool_calls") or bool(decision.calls) != (reason == "tool_calls"):
            result.failure_code = "PROTOCOL_ERROR"
            return result
        if reason == "stop":
            if isinstance(decision.content, str) and decision.content.strip():
                result.run_status = "completed"
                result.failure_code = ""
                result.final_answer = decision.content
            else:
                result.failure_code = "EMPTY_RESPONSE"
            return result

        remaining = MAX_CALLS - len(result.events)
        replies = []
        for call in decision.calls[:remaining]:
            public_name = call.name if call.name in specs else UNKNOWN
            try:
                response = registry.execute(call.name, call.arguments)
                content = encode(response)
                status = response["status"]
            except Exception:
                # 仍记下已尝试的调用，之后终止该会话，下一会话可以继续。
                result.events.append(Event(result.sid, len(result.events) + 1, public_name, "error"))
                return result
            result.events.append(Event(result.sid, len(result.events) + 1, public_name, status))
            replies.append({"role": "tool", "tool_call_id": call.call_id, "content": content})
        if len(decision.calls) > remaining:
            result.run_status = "truncated"
            result.failure_code = "CALL_LIMIT"
            return result

        # 完整批次的结果一起回传，维持模型返回数组中的声明顺序。
        assistant = {"role": "assistant", "content": decision.content,
                     "tool_calls": [call.message() for call in decision.calls]}
        # 推理字段只用于当前会话的下一轮请求，不进入持久化的 RunResult。
        if decision.reasoning_content is not None:
            assistant["reasoning_content"] = decision.reasoning_content
        messages.append(assistant)
        messages.extend(replies)

    result.run_status = "truncated"
    result.failure_code = "DECISION_LIMIT"
    return result
