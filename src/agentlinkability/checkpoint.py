"""批次中断时保留已提交的会话，检查点始终位于私有目录。"""

from contextlib import closing, contextmanager
import csv
from dataclasses import asdict, fields
from hashlib import sha256
from pathlib import Path
import sqlite3
from uuid import uuid4

from .export import AuditCounts, _valid_sid, audit_run, batch_settings, write_batch
from .inputs import StudyInputs
from .jsonio import decode, encode
from .planner import PlannedRun, plan_batch
from .providers import Provider
from .registry import ToolRegistry
from .runner import Event, RunResult, run_session
from .tools import OfficeTools

SCHEMA_VERSION = 1
RESULT_FIELDS = {field.name for field in fields(RunResult)}


class CheckpointError(ValueError):
    """恢复条件不满足，或检查点无法安全读取。"""


class Checkpoint:
    def __init__(self, batch_id: str, db: sqlite3.Connection, fresh: bool, private: Path):
        self.batch_id = batch_id
        self.private = private
        self._db = db
        self.fresh = fresh

    def settings(self) -> dict:
        row = self._db.execute("SELECT config FROM batch WHERE id = 1").fetchone()
        try:
            config = decode(row[0]) if row is not None else None
            if not isinstance(config, dict) or config.get("schema") != SCHEMA_VERSION:
                raise ValueError
            settings = config["settings"]
            if settings["backend"] not in ("offline", "live") or type(settings["seed"]) is not int:
                raise ValueError
        except (KeyError, ValueError, TypeError, RecursionError) as exc:
            raise CheckpointError("检查点缺少受支持的批次配置") from exc
        return config

    def bind(self, config: dict) -> None:
        if self.fresh:
            with self._db:
                self._db.execute("INSERT INTO batch VALUES (1, ?)", (encode(config),))
            return
        saved = self.settings()
        if saved != config:
            diff = [key for key in config if saved.get(key) != config[key]]
            if "settings" in diff and isinstance(saved.get("settings"), dict):
                diff.remove("settings")
                diff.extend(key for key, value in config["settings"].items()
                            if saved["settings"].get(key) != value)
            suffix = "（" + "、".join(diff) + "）" if diff else ""
            raise CheckpointError("续跑配置与原批次不一致" + suffix)

    def results(self, size: int) -> list[tuple[str, RunResult | None]]:
        records = self._db.execute("SELECT position, sid, result FROM sessions ORDER BY position").fetchall()
        results = []
        for index, (position, sid, raw) in enumerate(records):
            # 按冻结排程顺序写库；未提交状态只能出现在最后一条。
            if position != index or position >= size or not _valid_sid(sid):
                raise CheckpointError("检查点的会话顺序或 sid 无效")
            if raw is None:
                if index != len(records) - 1:
                    raise CheckpointError("检查点中存在未提交的中间会话")
                results.append((sid, None))
                continue
            try:
                data = decode(raw)
                if not isinstance(data, dict) or data.keys() != RESULT_FIELDS:
                    raise ValueError
                events = [Event(**event) for event in data["events"]]
                if data["sid"] != sid or any(event.sid != sid for event in events):
                    raise ValueError
                results.append((sid, RunResult(**{**data, "events": events})))
            except (KeyError, ValueError, TypeError, RecursionError) as exc:
                raise CheckpointError("检查点的会话和事件无法对应") from exc
        return results

    def reserve(self, position: int) -> str:
        sid = uuid4().hex
        # 先持久化会话编号，再进入模型调用。数据库拒绝重复位置和 sid。
        with self._db:
            self._db.execute("INSERT INTO sessions VALUES (?, ?, NULL)", (position, sid))
        return sid

    def commit(self, position: int, result: RunResult) -> None:
        # 单会话结果在一个事务内提交，突然中断只会留下未提交占位。
        with self._db:
            cursor = self._db.execute(
                "UPDATE sessions SET result = ? WHERE position = ? AND sid = ? AND result IS NULL",
                (encode(asdict(result)), position, result.sid),
            )
            if cursor.rowcount != 1:
                raise CheckpointError("会话已提交或与预留位置不一致")


@contextmanager
def open_checkpoint(output_root: Path, resume_id: str | None):
    """同一个批次只允许一个进程运行，进程退出即释放 SQLite 锁。"""
    fresh = resume_id is None
    batch_id = uuid4().hex if fresh else resume_id
    if not _valid_sid(batch_id):
        raise CheckpointError("续跑需要有效的批次编号")
    private = output_root / ".checkpoints" / batch_id / "private"
    database = private / "sessions.sqlite3"
    if fresh:
        private.parent.mkdir(parents=True, exist_ok=False)
        private.mkdir()
    elif not database.is_file():
        raise CheckpointError("找不到批次检查点，请检查批次编号和 --output-root")

    try:
        # 使用独立的锁库，主库可在整个批次持锁期间逐条提交。
        with closing(sqlite3.connect(private / "run.lock.sqlite3", timeout=0)) as lock:
            try:
                lock.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                if getattr(exc, "sqlite_errorcode", None) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise CheckpointError("该批次已有进程在运行") from exc
                raise
            with closing(sqlite3.connect(database)) as db:
                db.execute("PRAGMA synchronous = FULL")
                if fresh:
                    db.executescript(
                        "CREATE TABLE batch (id INTEGER PRIMARY KEY CHECK(id = 1), config TEXT NOT NULL);"
                        "CREATE TABLE sessions (position INTEGER PRIMARY KEY, sid TEXT NOT NULL UNIQUE, result TEXT);"
                    )
                yield Checkpoint(batch_id, db, fresh, private)
    except sqlite3.Error as exc:
        raise CheckpointError("批次检查点文件无法安全读取或写入") from exc


def _source_hash() -> str:
    # 批次中途更换执行代码也可能改变行为，因此冻结 Python 源码指纹。
    paths = sorted(Path(__file__).parent.glob("*.py"))
    hashes = [(path.name, sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()) for path in paths]
    return sha256(encode(hashes).encode("utf-8")).hexdigest()


def _published_batch(
    target: Path, checkpoint: Checkpoint, settings: dict, plan: list[PlannedRun],
    saved: list[tuple[str, RunResult | None]],
) -> AuditCounts:
    """处理已发布后重试，核对文件确实来自同一批次，再返回原结果。"""
    counts = audit_run(target)
    manifest = decode((target / "private" / "manifest.json").read_bytes())
    with (target / "private" / "labels.csv").open(encoding="utf-8", newline="") as handle:
        labels = {row["sid"]: (row["request_id"], row["mode"], row.get("repeat_id"))
                  for row in csv.DictReader(handle)}
    expected = {
        sid: (item.request.request_id, item.mode, str(item.repeat_id) if item.repeat_id is not None else None)
        for item, (sid, _) in zip(plan, saved)
    }
    if (
        manifest.get("batch_id") != checkpoint.batch_id
        or any(manifest.get(key) != value for key, value in settings.items())
        or any(result is None for _, result in saved)
        or len(saved) != len(plan) or labels != expected
    ):
        raise CheckpointError("已发布批次与检查点不一致")
    return counts


def run_checkpointed_batch(
    checkpoint: Checkpoint, output_root: Path, backend: str, seed: int, inputs: StudyInputs,
    fixture: bytes, environment: str, provider: Provider, *, task: str | None = None, repeats: int = 1,
) -> tuple[Path, AuditCounts]:
    plan = plan_batch(inputs, seed, task=task, repeats=repeats)
    settings = batch_settings(backend, seed, inputs, fixture, environment, provider, task=task, repeats=repeats)
    # 检查点以排程位置区分重复，避免同一请求的五次会话互相覆盖。
    conditions = [[item.request.request_id, item.mode] for item in plan]
    if "repeats" in settings:
        for condition, item in zip(conditions, plan):
            condition.append(item.repeat_id)
    checkpoint.bind({
        "schema": SCHEMA_VERSION, "settings": settings, "source_sha256": _source_hash(),
        "plan": conditions,
    })
    saved = checkpoint.results(len(plan))
    print(f"批次编号：{checkpoint.batch_id}，已保存 {sum(result is not None for _, result in saved)}/{len(plan)} 会话",
          flush=True)
    target = output_root / backend / checkpoint.batch_id
    if target.exists():
        return target, _published_batch(target, checkpoint, settings, plan, saved)
    if backend == "live" and saved and saved[-1][1] is None:
        # 外部接口可能已经收到请求，自动重放可能重复计费或重复采样。
        raise CheckpointError("上次有真实会话未提交，无法确认外部请求是否已执行，已停止自动续跑")

    rows = []
    for position, item in enumerate(plan):
        sid, result = saved[position] if position < len(saved) else (checkpoint.reserve(position), None)
        if result is None:
            result = run_session(item, provider, ToolRegistry(OfficeTools(fixture)), sid=sid)
            checkpoint.commit(position, result)
        rows.append((item, result))
    return write_batch(output_root, backend, seed, inputs, fixture, environment, provider,
                       rows, batch_id=checkpoint.batch_id, staging_dir=checkpoint.private,
                       task=task, repeats=repeats)
