"""测试重复会话的输入隔离、审计和续跑。"""

import csv
import json
from collections import Counter

import pytest

from agentlinkability import checkpoint
from agentlinkability.__main__ import main
from agentlinkability.export import AuditError, audit_run
from agentlinkability.planner import plan_batch, plan_one


def test_repeats_preserve_original_messages(inputs):
    plan = plan_batch(inputs, 42, task="B", repeats=5)
    assert plan == plan_batch(inputs, 42, task="B", repeats=5)
    assert plan != plan_batch(inputs, 43, task="B", repeats=5)
    assert len(plan) == 30
    assert Counter((p.request.request_id, p.mode, p.repeat_id) for p in plan) == {
        (request, mode, rep): 1
        for request in ("w3f6", "r4j7", "n9z2") for mode in ("M0", "M1") for rep in range(1, 6)
    }
    for item in plan:
        assert item.messages() == plan_one(inputs, item.request.request_id, item.mode).messages()
        messages = item.messages()
        messages[0]["content"] = "模拟上次会话留下的内容"
        assert item.messages() != messages


def test_repeat_batch_resumes_and_audits(tmp_path, monkeypatch):
    # 第三次会话前中断，随后使用原有种子、任务和次数继续。
    run = checkpoint.run_session
    started = []
    def interrupted(plan, provider, registry, *, sid):
        if len(started) == 2:
            raise KeyboardInterrupt
        started.append(sid)
        return run(plan, provider, registry, sid=sid)
    flags = ["--output-root", str(tmp_path)]
    monkeypatch.setattr(checkpoint, "run_session", interrupted)
    assert main(["batch", "--task", "B", "--repeats", "5", *flags]) == 130
    saved = started.copy()
    batch, = (tmp_path / ".checkpoints").iterdir()
    resume = ["batch", "--resume", batch.name, *flags]
    assert main([*resume, "--repeats", "4"]) == 2
    assert main([*resume, "--task", "A"]) == 2
    monkeypatch.setattr(checkpoint, "run_session", run)
    assert main(resume) == 0
    assert main(resume) == 0
    target = tmp_path / "offline" / batch.name
    counts = audit_run(target)
    assert (counts.sessions, counts.events, counts.by_mode) == (30, 30, {"M0": 15, "M1": 15})
    for name, keys in (("sessions.jsonl", {"sid"}), ("events.jsonl", {"sid", "step", "tool", "status"})):
        rows = [json.loads(line) for line in (target / "observer" / name).read_text().splitlines()]
        assert all(row.keys() == keys for row in rows)

    labels = target / "private" / "labels.csv"
    with labels.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert set(saved) <= {row["sid"] for row in rows}
    assert {row["repeat_id"] for row in rows} == {"1", "2", "3", "4", "5"}
    rows[0]["repeat_id"] = "6"
    with labels.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(AuditError, match="会话组合"):
        audit_run(target)
