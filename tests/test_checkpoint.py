"""验证离线批次的落盘、恢复、发布和并发保护。"""

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

from agentlinkability import checkpoint
from agentlinkability.__main__ import main
from agentlinkability.export import audit_run
from agentlinkability.inputs import DATA_DIR
from agentlinkability.offline import ScriptedOfficeProvider
from agentlinkability.runner import RunResult


def _private(output: Path) -> Path:
    batch, = (output / ".checkpoints").iterdir()
    return batch / "private"


def _records(private: Path) -> list:
    with closing(sqlite3.connect(private / "sessions.sqlite3")) as db:
        return db.execute("SELECT position, sid, result FROM sessions ORDER BY position").fetchall()


def _resume(output: Path, batch_id: str, *extra: str) -> int:
    return main(["batch", "--output-root", str(output), "--resume", batch_id, *extra])


def test_hard_exit_resumes_only_uncommitted_sessions(tmp_path, monkeypatch):
    # 子进程直接退出，既不会清理 Python 上下文，也不能帮忙释放事务。
    child_script = """
# 模拟第三个会话刚开始时，进程被直接终止。
import os
import sys
from agentlinkability import checkpoint
from agentlinkability.__main__ import main
real = checkpoint.run_session
attempts = 0
def stop_on_third(*args, **kwargs):
    global attempts
    attempts += 1
    if attempts == 3:
        os._exit(73)
    return real(*args, **kwargs)
checkpoint.run_session = stop_on_third
raise SystemExit(main(sys.argv[1:]))
"""
    child = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", child_script, "batch", "--seed", "17", "--output-root", str(tmp_path)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=20,
    )
    assert child.returncode == 73, child.stderr
    private = _private(tmp_path)
    batch_id = private.parent.name
    assert batch_id in child.stdout
    before = _records(private)
    assert [result is not None for _, _, result in before] == [True, True, False]
    assert not (tmp_path / "offline").exists()
    assert not list(tmp_path.rglob("observer"))

    real = checkpoint.run_session
    started = []
    def recorded(plan, provider, registry, *, sid):
        started.append(sid)
        return real(plan, provider, registry, sid=sid)
    monkeypatch.setattr(checkpoint, "run_session", recorded)
    assert _resume(tmp_path, batch_id) == 0
    assert len(started) == 22 and started[0] == before[-1][1]
    assert not (set(started) & {sid for _, sid, _ in before[:2]})
    after = _records(private)
    assert after[:2] == before[:2] and len(after) == len({sid for _, sid, _ in after}) == 24

    target = tmp_path / "offline" / batch_id
    counts = audit_run(target)
    assert counts.sessions == 24 and counts.events == 36 and counts.by_mode == {"M0": 12, "M1": 12}
    assert not list((target / "observer").glob("*.sqlite3"))
    assert all(path.parent == private for path in tmp_path.rglob("*.sqlite3"))
    started.clear()
    assert _resume(tmp_path, batch_id) == 0 and not started
    assert list((tmp_path / "offline").iterdir()) == [target]


def test_recovery_after_all_sessions_committed_including_failures(tmp_path, monkeypatch, capsys):
    real_run = checkpoint.run_session
    real_publish = checkpoint.write_batch
    seen = []
    def inject_failure(plan, provider, registry, *, sid):
        # 失败也是已提交的终态，后续恢复不得另采一次。
        seen.append(sid)
        if len(seen) == 1:
            return RunResult(sid=sid, failure_code="MODEL_CONTENT_FILTER")
        return real_run(plan, provider, registry, sid=sid)

    def stop_before_publish(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(checkpoint, "run_session", inject_failure)
    monkeypatch.setattr(checkpoint, "write_batch", stop_before_publish)
    assert main(["batch", "--output-root", str(tmp_path)]) == 130
    private = _private(tmp_path)
    before = _records(private)
    assert len(before) == 24 and all(result is not None for _, _, result in before)
    assert not list(tmp_path.rglob("observer"))
    assert "批次已中断" in capsys.readouterr().err
    monkeypatch.setattr(checkpoint, "write_batch", real_publish)
    assert _resume(tmp_path, private.parent.name) == 0
    assert len(seen) == 24 and _records(private) == before
    labels = tmp_path / "offline" / private.parent.name / "private" / "labels.csv"
    assert "MODEL_CONTENT_FILTER" in labels.read_text(encoding="utf-8")


@pytest.mark.parametrize("changed,detail", [
    ("seed", "后端或种子"), ("backend", "后端或种子"), ("model", "model"),
    ("fixture", "environment_sha256"), ("source", "source_sha256"),
])
def test_resume_rejects_changed_config_before_running(tmp_path, monkeypatch, capsys, changed, detail):
    calls = []
    def stop(*args, **kwargs):
        calls.append(1)
        raise KeyboardInterrupt
    monkeypatch.setattr(checkpoint, "run_session", stop)
    assert main(["batch", "--seed", "17", "--output-root", str(tmp_path)]) == 130
    private = _private(tmp_path)
    before = _records(private)

    extra = []
    if changed == "seed":
        extra = ["--seed", "42"]
    elif changed == "backend":
        extra = ["--backend", "live"]
    elif changed == "model":
        class ChangedModel(ScriptedOfficeProvider):
            def provenance(self):
                return {**super().provenance(), "model": "changed"}
        monkeypatch.setattr("agentlinkability.__main__._provider", lambda backend: ChangedModel())
    elif changed == "fixture":
        # 用临时副本模拟字节改变，正式夹具不动。
        other_data = tmp_path / "reference"
        shutil.copytree(DATA_DIR / "fixtures", other_data / "fixtures")
        fixture = other_data / "fixtures" / "office-v1.json"
        fixture.write_bytes(fixture.read_bytes() + b" ")
        monkeypatch.setattr("agentlinkability.__main__.DATA_DIR", other_data)
    else:
        monkeypatch.setattr(checkpoint, "_source_hash", lambda: "changed")
    assert _resume(tmp_path, private.parent.name, *extra) == 2
    assert detail in capsys.readouterr().err
    assert len(calls) == 1 and _records(private) == before


def test_checkpoint_lock_blocks_a_second_runner(tmp_path, monkeypatch, capsys):
    def stop(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(checkpoint, "run_session", stop)
    assert main(["batch", "--output-root", str(tmp_path)]) == 130
    batch_id = _private(tmp_path).parent.name
    with checkpoint.open_checkpoint(tmp_path, batch_id):
        assert _resume(tmp_path, batch_id) == 2
    assert "已有进程在运行" in capsys.readouterr().err


def test_uncommitted_live_session_is_never_replayed(tmp_path, monkeypatch, capsys):
    calls = []
    # 用离线假适配器演练 live 的恢复分支，不建立网络连接。
    monkeypatch.setattr("agentlinkability.__main__._provider", lambda backend: ScriptedOfficeProvider())
    def stop(*args, **kwargs):
        calls.append(1)
        raise KeyboardInterrupt
    monkeypatch.setattr(checkpoint, "run_session", stop)
    assert main(["batch", "--backend", "live", "--output-root", str(tmp_path)]) == 130
    private = _private(tmp_path)
    assert _resume(tmp_path, private.parent.name) == 2
    assert "有真实会话未提交" in capsys.readouterr().err
    assert len(calls) == 1 and not list(tmp_path.rglob("observer"))
