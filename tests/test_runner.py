"""用受控消息验证会话循环，不访问外部模型。"""

from copy import deepcopy

import pytest

from agentlinkability.jsonio import decode
from agentlinkability.providers import Decision, ModelError, ToolCall
from agentlinkability.runner import MAX_CALLS, run_session


class Script:
    """记录每轮已交给模型的完整消息，便于核对回传与重试。"""

    def __init__(self, *steps):
        self.steps = iter(steps)
        self.history = []
        self.definitions = []

    def decide(self, messages, tools):
        self.history.append(deepcopy(messages))
        self.definitions.append(deepcopy(tools))
        step = next(self.steps)
        if isinstance(step, Exception):
            raise step
        return step


def call(number, name="document_metadata", arguments='{"doc_id":"D03"}'):
    return ToolCall(f"tool_{number}", name, arguments)


def attempt(*calls):
    return Decision(calls=calls, finish_reason="tool_calls")


def test_zero_call_and_empty_reply(single_plan, registry):
    completed = run_session(single_plan, Script(Decision("无须调用。")), registry)
    failed = run_session(single_plan, Script(Decision("  ")), registry)
    protocol = run_session(single_plan, Script(ModelError("PROTOCOL_ERROR")), registry)
    assert (completed.run_status, completed.events, completed.final_answer) == ("completed", [], "无须调用。")
    assert (failed.run_status, failed.failure_code, failed.events) == ("failed", "EMPTY_RESPONSE", [])
    assert (protocol.run_status, protocol.failure_code) == ("failed", "PROTOCOL_ERROR")


def test_multi_call_serial_order_and_original_id(single_plan, registry):
    script = Script(attempt(call(4), call(1, "document_read")), Decision("答复"))
    result = run_session(single_plan, script, registry)
    assert [(e.step, e.tool, e.status) for e in result.events] == [
        (1, "document_metadata", "ok"), (2, "document_read", "ok"),
    ]
    messages = script.history[1]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "tool", "tool"]
    assert [m["tool_call_id"] for m in messages[-2:]] == ["tool_4", "tool_1"]
    assert [c["id"] for c in messages[2]["tool_calls"]] == ["tool_4", "tool_1"]
    assert "body" not in decode(messages[-2]["content"])["data"]
    assert "body" in decode(messages[-1]["content"])["data"]


def test_invalid_and_unknown_can_recover(single_plan, registry):
    script = Script(
        attempt(call(1, name="unknown_private_name"), call(2, arguments="{broken"), call(3)),
        Decision("已获得资料。"),
    )
    result = run_session(single_plan, script, registry)
    assert result.run_status == "completed"
    assert [(e.tool, e.status) for e in result.events] == [
        ("UNKNOWN", "error"), ("document_metadata", "error"), ("document_metadata", "ok"),
    ]
    assert [decode(m["content"]).get("code") for m in script.history[1][-3:]] == [
        "UNKNOWN_TOOL", "INVALID_ARGUMENT", None,
    ]


def test_exactly_ten_attempts_then_final_decision(single_plan, registry):
    # 一轮一个调用，恰好验证第 11 轮能返回最终答复。
    script = Script(*(attempt(call(i)) for i in range(MAX_CALLS)), Decision("最终答复"))
    result = run_session(single_plan, script, registry)
    assert len(script.history) == 11
    assert result.run_status == "completed" and len(result.events) == MAX_CALLS


def test_exactly_ten_then_extra_call_truncates(single_plan, registry):
    script = Script(attempt(*(call(i) for i in range(10))), attempt(call(10)))
    result = run_session(single_plan, script, registry)
    assert (result.run_status, result.failure_code, len(result.events)) == ("truncated", "CALL_LIMIT", 10)
    assert len(script.history) == 2


def test_over_budget_batch_runs_only_remaining_calls(single_plan, registry):
    script = Script(attempt(*(call(i) for i in range(8))), attempt(call(8), call(9, "document_read"), call(10)))
    result = run_session(single_plan, script, registry)
    assert (result.run_status, result.failure_code, len(result.events)) == ("truncated", "CALL_LIMIT", 10)
    assert result.events[-1].tool == "document_read"
    assert result.final_answer is None and len(script.history) == 2


@pytest.mark.parametrize("code", ["MODEL_TIMEOUT", "MODEL_RATE_LIMIT", "MODEL_SERVER_ERROR"])
def test_retry_does_not_repeat_tool_execution(single_plan, registry, code):
    script = Script(attempt(call(1)), ModelError(code, retryable=True), Decision("已完成。"))
    result = run_session(single_plan, script, registry)
    assert result.run_status == "completed" and result.model_retries == 1 and len(result.events) == 1
    assert script.history[1] == script.history[2]


def test_retry_stops_at_once(single_plan, registry):
    retry = ModelError("MODEL_RATE_LIMIT", retryable=True)
    script = Script(retry, retry, Decision("不会用到的答复"))
    result = run_session(single_plan, script, registry)
    assert (result.run_status, result.model_retries, result.failure_code) == ("failed", 1, "MODEL_RATE_LIMIT")
    assert len(script.history) == 2


def test_non_retryable_transport_error(single_plan, registry):
    script = Script(ModelError("MODEL_CONNECTION"))
    result = run_session(single_plan, script, registry)
    assert (result.run_status, result.model_retries, result.failure_code) == ("failed", 0, "MODEL_CONNECTION")
    assert len(script.history) == 1


def test_sessions_reset_and_have_independent_random_ids(single_plan, registry):
    script = Script(attempt(call(1)), Decision("第一次"), Decision("第二次"))
    first = run_session(single_plan, script, registry)
    second = run_session(single_plan, script, registry)
    assert first.sid != second.sid
    assert script.history[0] == script.history[2] == single_plan.messages()
    assert script.definitions[0] == script.definitions[2]
    assert len(first.events) == 1 and not second.events

@pytest.mark.parametrize("reason,status,code", [
    ("length", "truncated", "MODEL_LENGTH"),
    ("content_filter", "failed", "MODEL_CONTENT_FILTER"),
])
def test_incomplete_finish_does_not_store_answer_or_execute_partial_calls(single_plan, registry, reason, status, code):
    # 上一轮的合法工具事件仍保留，当轮的部分文本与工具不执行、不保存。
    script = Script(attempt(call(1)), Decision(
        content="部分正文", calls=(call(2),), usage={"total_tokens": 5}, finish_reason=reason,
    ))
    result = run_session(single_plan, script, registry)
    assert (result.run_status, result.failure_code, result.final_answer) == (status, code, None)
    assert len(result.events) == 1 and len(script.history) == 2
    assert result.usage[-1] == {"total_tokens": 5}


@pytest.mark.parametrize("decision", [
    Decision("答复", calls=(call(1),)),
    Decision("答复", finish_reason="tool_calls"),
    Decision("答复", finish_reason="unknown"),
])
def test_runner_rejects_inconsistent_internal_decision(single_plan, registry, decision):
    result = run_session(single_plan, Script(decision), registry)
    assert (result.run_status, result.failure_code, result.final_answer) == ("failed", "PROTOCOL_ERROR", None)
    assert not result.events
