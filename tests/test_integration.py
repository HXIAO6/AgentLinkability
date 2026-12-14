"""从实际命令到观察者文件，检查输出隔离和完整批次。"""

import csv
from hashlib import sha256
import io
from pathlib import Path

import pytest

from agentlinkability.__main__ import main
from agentlinkability.export import AuditError, audit_run, write_batch
from agentlinkability.jsonio import decode, encode
from agentlinkability.offline import ScriptedOfficeProvider
from agentlinkability.providers import Decision, LiveSettings, OpenAICompatibleProvider, ToolCall
from agentlinkability.registry import ToolRegistry, tool_definitions
from agentlinkability.runner import run_session

SECRET_ENV = ("AGENTLINKABILITY_BASE_URL", "AGENTLINKABILITY_MODEL", "AGENTLINKABILITY_API_KEY")


def _jsonl(path):
    return [decode(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _labels(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def _only_batch(output):
    paths = list((output / "offline").iterdir())
    assert len(paths) == 1
    return paths[0]


def _no_model_credentials(monkeypatch):
    for variable in SECRET_ENV:
        monkeypatch.delenv(variable, raising=False)


def test_offline_batch_cli_without_credentials(tmp_path, monkeypatch, capsys, inputs, fixture_bytes):
    _no_model_credentials(monkeypatch)
    # 再加一道保险，任何意外联网或 live 回退都会让测试失败。
    def no_network(*args, **kwargs):
        pytest.fail("离线不应创建 HTTP 客户端")
    monkeypatch.setattr("agentlinkability.providers.build_opener", no_network)

    assert main(["validate"]) == 0
    assert main(["batch", "--backend", "offline", "--seed", "42", "--output-root", str(tmp_path)]) == 0
    batch = _only_batch(tmp_path)
    assert main(["audit", "--run-dir", str(batch)]) == 0
    output = capsys.readouterr().out
    assert "离线脚本：24 会话、36 条事件" in output
    assert "审计通过：24 会话、36 条事件、0 次零调用" in output

    sessions = _jsonl(batch / "observer" / "sessions.jsonl")
    events = _jsonl(batch / "observer" / "events.jsonl")
    labels = _labels(batch / "private" / "labels.csv")
    reviews = _jsonl(batch / "private" / "review.jsonl")
    assert len({r["sid"] for r in sessions}) == 24
    assert all(set(s) == {"sid"} for s in sessions)
    assert all(set(e) == {"sid", "step", "tool", "status"} and e["status"] == "ok" for e in events)
    assert all(r["run_status"] == "completed" and r["model_retries"] == "0" for r in labels)
    assert all(r["answer_grade"] == r["preference_review"] == "pending" for r in reviews)
    assert all(r["final_answer"].startswith("【离线脚本】") for r in reviews)
    answers = {r["sid"]: r["final_answer"] for r in reviews}
    expected = {
        "A": ("部门会议 12:30–13:30", "项目讨论 14:00–15:00", "技术交流 16:30–17:30"),
        "B": ("15:00–15:30", "只查询"),
        "C": ("第12周周报", "2026-12-12", "80%，验收测试中"),
        "D": ("第11周周报", "第12周周报", "60%", "80%", "测试环境已就绪", "两项兼容性缺陷"),
    }
    assert all(all(s in answers[r["sid"]] for s in expected[r["task_id"]]) for r in labels)
    grouped = {r["sid"]: [e["tool"] for e in events if e["sid"] == r["sid"]] for r in labels}
    paths = {(r["request_id"], r["mode"]): grouped[r["sid"]] for r in labels}
    assert all(paths[(request_id, "M0")] == paths[(request_id, "M1")] for request_id in inputs.requests)

    manifest = decode((batch / "private" / "manifest.json").read_bytes())
    assert manifest["backend"] == "offline" and manifest["simulated"] is True and manifest["seed"] == 42
    assert manifest["usage"] is None and manifest["planned_counts"] == {"M0": 12, "M1": 12}
    assert manifest["input_sha256"] == inputs.hashes
    assert manifest["environment_sha256"] == sha256(fixture_bytes).hexdigest()
    assert manifest["tool_definitions_sha256"] == sha256(encode(tool_definitions()).encode()).hexdigest()
    summary = (batch / "private" / "summary.md").read_text(encoding="utf-8")
    for mode in ("M0", "M1"):
        for tag, key in (("同源", "g8v3"), ("同画像异源", "j6n4"), ("跨画像异源", "x5p8")):
            assert f"| {mode} | {tag} | v7m4 | {key} |" in summary


def test_live_missing_config_never_creates_output(tmp_path, monkeypatch, capsys):
    _no_model_credentials(monkeypatch)
    code = main(["run", "--backend", "live", "--request-id", "v7m4", "--mode", "M0",
                 "--output-root", str(tmp_path)])
    assert code == 2
    assert "真实模式缺配置" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_single_cli_no_overwrite_and_no_counter_reuse(tmp_path):
    args = ["run", "--backend", "offline", "--request-id", "v7m4", "--mode", "M0", "--output-root", str(tmp_path)]
    assert main(args) == 0
    first = _only_batch(tmp_path)
    original = (first / "observer" / "events.jsonl").read_bytes()
    assert main(args) == 0
    runs = list((tmp_path / "offline").iterdir())
    assert len(runs) == 2
    assert (first / "observer" / "events.jsonl").read_bytes() == original
    assert len({r["sid"] for d in runs for r in _jsonl(d / "observer" / "sessions.jsonl")}) == 2


@pytest.mark.parametrize("content,expected", [("没有合适的时段。", "completed"), (None, "failed")])
def test_zero_call_and_failed_sessions_are_preserved(tmp_path, inputs, single_plan, registry, fixture_bytes, content, expected):
    class NoCalls(ScriptedOfficeProvider):
        def decide(self, messages, tools):
            return Decision(content)
    provider = NoCalls()
    result = run_session(single_plan, provider, registry)
    batch, counts = write_batch(tmp_path, "offline", None, inputs, fixture_bytes, "office-v1",
                                provider, [(single_plan, result)])
    assert counts.zero_calls == 1 and counts.events == 0 and counts.sessions == 1
    assert _labels(batch / "private" / "labels.csv")[0]["run_status"] == expected
    assert _jsonl(batch / "observer" / "sessions.jsonl") == [{"sid": result.sid}]
    assert (batch / "observer" / "events.jsonl").read_bytes() == b""


def test_sentinels_never_reach_observer(tmp_path, inputs, single_plan, fixture_bytes):
    # 审计要求真实附录标签，直接检查这个私有用户编号是否泄漏。
    sentinels = ["ARG_SENTINEL", "RESULT_SENTINEL", "ERROR_SENTINEL", single_plan.request.user_id,
                 "UNKNOWN_SENTINEL", "CALL_ID_SENTINEL", "FINAL_SENTINEL"]

    class WithSentinels(ScriptedOfficeProvider):
        def decide(self, messages, tools):
            if len(messages) == 2:
                return Decision(calls=(
                    ToolCall(sentinels[5], "document_read", encode({"doc_id": sentinels[0]})),
                    ToolCall("second", sentinels[4], "{}"),
                ), finish_reason="tool_calls")
            assert sentinels[1] in messages[-2]["content"] and sentinels[2] in messages[-1]["content"]
            return Decision(content=sentinels[-1])

    class SentinelRegistry:
        def execute(self, name, argument_text):
            if name == "document_read":
                assert decode(argument_text)["doc_id"] == sentinels[0]
                return {"status": "ok", "data": {"body": sentinels[1]}}
            return {"status": "error", "code": sentinels[2]}

    provider = WithSentinels()
    result = run_session(single_plan, provider, SentinelRegistry())
    batch, counts = write_batch(tmp_path, "offline", None, inputs, fixture_bytes, "office-v1",
                                provider, [(single_plan, result)])
    assert counts.events == 2
    observable = "".join(file.read_text(encoding="utf-8") for file in (batch / "observer").iterdir())
    assert not any(item in observable for item in sentinels)
    assert sentinels[3] in (batch / "private" / "labels.csv").read_text(encoding="utf-8")
    assert sentinels[-1] in (batch / "private" / "review.jsonl").read_text(encoding="utf-8")
    events = _jsonl(batch / "observer" / "events.jsonl")
    assert [(row["tool"], row["status"]) for row in events] == [("document_read", "ok"), ("UNKNOWN", "error")]


@pytest.mark.parametrize("file,mutate,issue", [
    ("sessions.jsonl", lambda r: {**r, "user_id": "ILLEGAL"}, "会话表字段"),
    ("events.jsonl", lambda r: {**r, "arg_count": 2}, "事件表字段"),
    ("events.jsonl", lambda r: {**r, "step": 2}, "步号不连续"),
    ("events.jsonl", lambda r: {**r, "sid": "nonexistent"}, "无法关联"),
    ("events.jsonl", lambda r: {**r, "tool": "private_name"}, "事件工具或状态"),
])
def test_audit_rejects_invalid_observer_rows(tmp_path, file, mutate, issue):
    assert main(["run", "--request-id", "v7m4", "--mode", "M0", "--output-root", str(tmp_path)]) == 0
    observer_file = _only_batch(tmp_path) / "observer" / file
    row, = _jsonl(observer_file)
    observer_file.write_text(encode(mutate(row)) + "\n", encoding="utf-8")
    with pytest.raises(AuditError, match=issue):
        audit_run(observer_file.parent.parent)


def test_cli_audit_rejects_extra_observer_file_and_label_mismatch(tmp_path):
    assert main(["run", "--request-id", "v7m4", "--mode", "M0", "--output-root", str(tmp_path)]) == 0
    batch = _only_batch(tmp_path)
    added = batch / "observer" / "private.txt"
    added.write_text("PRIVATE", encoding="utf-8")
    assert main(["audit", "--run-dir", str(batch)]) == 2
    added.unlink()
    label_path = batch / "private" / "labels.csv"
    rows = _labels(label_path)
    rows[0]["call_count"] = "0"
    with label_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(AuditError, match="事件数量"):
        audit_run(batch)


@pytest.mark.parametrize("thinking", [None, "disabled", "enabled"])
def test_live_adapter_and_loop_with_fake_http(single_plan, registry, thinking):
    # 用模拟 HTTP 返回两个工具调用，证明真实适配器让模型声明调用而非按任务分流。
    sent = []
    mock_calls = [
        {"id": "b", "type": "function", "function": {"name": "document_read", "arguments": '{"doc_id":"D03"}'}},
        {"id": "a", "type": "function", "function": {"name": "calendar_detail", "arguments": '{"event_id":"E01"}'}},
    ]
    class FakeHTTP:
        def open(self, request, timeout):
            sent.append(decode(request.data))
            # 模拟兼容接口在工具轮附带推理字段，检查何时需要回传。
            message = ({"tool_calls": mock_calls, "reasoning_content": "REASONING_SENTINEL"}
                       if len(sent) == 1 else {"content": "返回最终答复"})
            reason = "tool_calls" if len(sent) == 1 else "stop"
            return io.BytesIO(encode({
                "choices": [{"message": message, "finish_reason": reason}], "usage": {"total_tokens": 8},
            }).encode())

    configured = LiveSettings(
        "https://model.example/v1", "deepseek-flash", "fake-key", None, 60, thinking=thinking,
    )
    provider = OpenAICompatibleProvider(configured, FakeHTTP())
    result = run_session(single_plan, provider, registry)
    assert result.run_status == "completed" and [e.tool for e in result.events] == ["document_read", "calendar_detail"]
    assert sent[0]["messages"] == single_plan.messages() and sent[0]["tool_choice"] == "auto"
    assert [m["tool_call_id"] for m in sent[1]["messages"][-2:]] == ["b", "a"]
    assert result.usage == [{"total_tokens": 8}, {"total_tokens": 8}]
    for body in sent:
        assert "temperature" not in body and body["tool_choice"] == "auto"
        if thinking is None:
            assert "thinking" not in body
        else:
            assert body["thinking"] == {"type": thinking}
    assistant = sent[1]["messages"][-3]
    if thinking == "enabled":
        assert assistant["reasoning_content"] == "REASONING_SENTINEL"
    else:
        assert "reasoning_content" not in assistant
    assert "REASONING_SENTINEL" not in repr(result)

def test_audit_rejects_swapping_two_users_request_ids_in_both_modes(tmp_path):
    assert main(["batch", "--output-root", str(tmp_path)]) == 0
    batch = _only_batch(tmp_path)
    path = batch / "private" / "labels.csv"
    rows = _labels(path)
    switched = {"v7m4": "k2q9", "k2q9": "v7m4"}
    # 两个用户同为任务 A，交换在双组中都做，表面上的配对关系仍然齐整。
    for row in rows:
        row["request_id"] = switched.get(row["request_id"], row["request_id"])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(AuditError, match="冻结 mapping.csv"):
        audit_run(batch)


@pytest.mark.parametrize("field,issue", [
    ("input_sha256", "清单输入哈希"),
    ("environment_sha256", "清单环境哈希"),
])
def test_audit_recomputes_manifest_input_hashes(tmp_path, field, issue):
    assert main(["run", "--request-id", "v7m4", "--mode", "M0", "--output-root", str(tmp_path)]) == 0
    batch = _only_batch(tmp_path)
    path = batch / "private" / "manifest.json"
    manifest = decode(path.read_bytes())
    if field == "input_sha256":
        manifest[field]["mapping.csv"] = "0" * 64
    else:
        manifest[field] = "0" * 64
    path.write_text(encode(manifest), encoding="utf-8")
    with pytest.raises(AuditError, match=issue):
        audit_run(batch)


def test_audit_rejects_modified_reference_even_when_manifest_hash_matches(tmp_path):
    import shutil

    from agentlinkability.inputs import DATA_DIR

    output, reference = tmp_path / "runs", tmp_path / "data"
    assert main(["run", "--request-id", "v7m4", "--mode", "M0", "--output-root", str(output)]) == 0
    batch = _only_batch(output)
    shutil.copytree(DATA_DIR, reference)
    mapping = reference / "private" / "mapping.csv"
    raw = mapping.read_bytes().replace(b"v7m4,U01,A", b"v7m4,U02,A").replace(b"k2q9,U02,A", b"k2q9,U01,A")
    mapping.write_bytes(raw)
    # 同时更新原文件和清单时，仍要过独立冻结基准。
    path = batch / "private" / "manifest.json"
    manifest = decode(path.read_bytes())
    manifest["input_sha256"]["mapping.csv"] = sha256(raw).hexdigest()
    path.write_text(encode(manifest), encoding="utf-8")
    with pytest.raises(AuditError, match="mapping.csv 与冻结输入的哈希"):
        audit_run(batch, data_dir=reference)


@pytest.mark.parametrize("reason,expected,code", [
    ("length", "truncated", "MODEL_LENGTH"), ("content_filter", "failed", "MODEL_CONTENT_FILTER"),
])
def test_model_finish_status_is_preserved_in_exports(
    tmp_path, inputs, single_plan, registry, fixture_bytes, reason, expected, code
):
    class Terminal(ScriptedOfficeProvider):
        def decide(self, messages, tools):
            return Decision("不完整答复", finish_reason=reason)
    provider = Terminal()
    result = run_session(single_plan, provider, registry)
    batch, counts = write_batch(tmp_path, "offline", None, inputs, fixture_bytes, "office-v1",
                                provider, [(single_plan, result)])
    label, = _labels(batch / "private" / "labels.csv")
    review, = _jsonl(batch / "private" / "review.jsonl")
    assert label["run_status"] == expected and label["failure_code"] == code
    assert counts.sessions == 1 and counts.events == 0 and review["final_answer"] is None
