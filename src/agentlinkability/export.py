"""按白名单写观察者产物，并在发布整批之前审计。"""

from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import platform
import tempfile
from uuid import UUID, uuid4

from . import __version__
from .inputs import TASKS, StudyInputs
from .jsonio import decode, encode
from .planner import MODES, PROMPT_VERSION, SYSTEM_PROMPT, PlannedRun
from .providers import Provider
from .registry import TOOL_NAMES, UNKNOWN, tool_definitions
from .review import summarize
from .runner import FAILED_CODES, MAX_CALLS, MAX_DECISIONS, TRUNCATED_CODES, RunResult

LABEL_FIELDS = (
    "sid", "request_id", "user_id", "task_id", "mode", "run_status", "call_count",
    "model_retries", "failure_code",
)
REVIEW_FIELDS = {"sid", "final_answer", "answer_grade", "preference_review"}
OBSERVER_FILES = {"sessions.jsonl", "events.jsonl"}


class AuditError(ValueError):
    """审计失败只指出规则，不输出违规记录中的原始值。"""


@dataclass(frozen=True)
class AuditCounts:
    sessions: int
    events: int
    zero_calls: int
    by_mode: dict[str, int]


def _require(condition: bool, why: str) -> None:
    if not condition:
        raise AuditError(why)


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [decode(line) for line in handle]


def _row_fields(rows: list, keys: set[str]) -> bool:
    return all(isinstance(row, dict) and row.keys() == keys for row in rows)


def _valid_sid(value) -> bool:
    try:
        return isinstance(value, str) and len(value) == 32 and UUID(hex=value, version=4).hex == value
    except ValueError:
        return False


def _from_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        _require(tuple(reader.fieldnames or ()) == LABEL_FIELDS, "标签表列不正确")
        rows = list(reader)
    _require(all(row.keys() == set(LABEL_FIELDS) and all(v is not None for v in row.values())
                 for row in rows), "标签表行缺字段或多字段")
    return rows


def _inspect_observer(run_dir: Path) -> tuple[list[str], dict[str, list[int]]]:
    observer = run_dir / "observer"
    # Windows 的目录联接也可能绕开 observer 和 private 的物理隔离。
    junction = getattr(observer, "is_junction", lambda: False)
    _require(observer.is_dir() and not observer.is_symlink() and not junction(), "observer 目录无效")
    files = list(observer.iterdir())
    _require({path.name for path in files} == OBSERVER_FILES
             and all(path.is_file() and not path.is_symlink() for path in files),
             "observer 包含非白名单文件")
    sessions = _rows(observer / "sessions.jsonl")
    events = _rows(observer / "events.jsonl")
    _require(_row_fields(sessions, {"sid"}), "会话表字段不符合白名单")
    _require(_row_fields(events, {"sid", "step", "tool", "status"}), "事件表字段不符合白名单")
    sids = [row["sid"] for row in sessions]
    _require(all(_valid_sid(sid) for sid in sids) and sorted(set(sids)) == sids, "会话编号无效、重复或未排序")
    steps = {sid: [] for sid in sids}
    order = []
    for row in events:
        sid, step = row["sid"], row["step"]
        _require(isinstance(sid, str) and sid in steps and type(step) is int, "事件无法关联到会话或步号非法")
        _require(row["tool"] in (*TOOL_NAMES, UNKNOWN) and row["status"] in ("ok", "error"), "事件工具或状态非法")
        _require(row["tool"] != UNKNOWN or row["status"] == "error", "UNKNOWN 必须是错误事件")
        steps[sid].append(step)
        order.append((sid, step))
    _require(order == sorted(order), "事件没有按 sid、step 排序")
    _require(all(seq == list(range(1, len(seq) + 1)) and len(seq) <= MAX_CALLS
                 for seq in steps.values()), "调用步号不连续或超出上限")
    return sids, steps


def _inspect_labels(labels: list[dict], steps: dict[str, list[int]]) -> Counter:
    sids = [row["sid"] for row in labels]
    _require(len(set(sids)) == len(sids) and set(sids) == steps.keys(), "私有标签和观察者会话不一致")
    _require(len(labels) in (1, 24), "批次必须是一次单跑或 24 会话")
    mode_counts: Counter = Counter()
    per_mode = defaultdict(set)
    request_bindings = {}
    for row in labels:
        sid, mode, task = row["sid"], row["mode"], row["task_id"]
        status, failure_code = row["run_status"], row["failure_code"]
        _require(row["request_id"] != "" and row["user_id"] != "" and mode in MODES and task in TASKS,
                 "标签的请求、用户、模式或任务不合法")
        _require(row["call_count"] == str(len(steps[sid])), "事件数量与私有表不一致")
        _require(row["model_retries"] in {str(i) for i in range(MAX_DECISIONS + 1)}, "模型重试计数非法")
        valid_codes = {"completed": {""}, "failed": FAILED_CODES, "truncated": TRUNCATED_CODES}
        _require(status in valid_codes and failure_code in valid_codes[status], "会话状态和失败码不匹配")
        if failure_code == "CALL_LIMIT":
            _require(len(steps[sid]) == MAX_CALLS, "额度截断的调用数不正确")
        pair = (row["user_id"], task)
        _require(pair not in per_mode[mode], "同一模式下用户任务组合重复")
        binding = request_bindings.setdefault(row["request_id"], pair)
        _require(binding == pair, "同一请求被绑定至不同用户任务")
        per_mode[mode].add(pair)
        mode_counts[mode] += 1
    if len(labels) == 24:
        pairs = per_mode["M0"]
        users = {user for user, _ in pairs}
        _require(mode_counts == {"M0": 12, "M1": 12} and len(users) == 3
                 and pairs == per_mode["M1"] == {(u, task) for u in users for task in TASKS}
                 and len(request_bindings) == 12, "双组未各自覆盖全部 12 个相同请求")
        # 两组同一用户任务必须共用一个请求编号。
        pairs_to_requests = defaultdict(set)
        for request, pair in request_bindings.items():
            pairs_to_requests[pair].add(request)
        _require(all(len(keys) == 1 for keys in pairs_to_requests.values()), "双组没有复用相同请求编号")
    return mode_counts


def audit_run(run_dir: Path) -> AuditCounts:
    """验证公开文件、步号、调用数和私有配对，无需调用模型。"""
    try:
        sids, steps = _inspect_observer(run_dir)
        private = run_dir / "private"
        labels = _from_csv(private / "labels.csv")
        mode_counts = _inspect_labels(labels, steps)
        reviews = _rows(private / "review.jsonl")
        _require(_row_fields(reviews, REVIEW_FIELDS), "评分表字段不正确")
        _require(all(isinstance(r["sid"], str) and r["answer_grade"] in ("pending", "pass", "fail")
                     and isinstance(r["preference_review"], str) for r in reviews), "评分字段值不正确")
        _require(len(reviews) == len(sids) and {r["sid"] for r in reviews} == set(sids), "评分表会话不完整")
        statuses = {row["sid"]: row["run_status"] for row in labels}
        for row in reviews:
            answer = row["final_answer"]
            is_valid_answer = isinstance(answer, str) and answer.strip()
            _require(bool(is_valid_answer) if statuses[row["sid"]] == "completed" else answer is None,
                     "最终答复与会话状态不匹配")
        manifest = decode((private / "manifest.json").read_bytes())
        counts = {mode: mode_counts[mode] for mode in MODES}
        _require(isinstance(manifest, dict) and manifest.get("planned_counts") == counts
                 and manifest.get("backend") in ("offline", "live")
                 and manifest.get("simulated") is (manifest.get("backend") == "offline"),
                 "清单计划数量或后端标记与产物不一致")
        seed = manifest.get("seed")
        _require((len(sids) == 1 and seed is None) or (len(sids) == 24 and type(seed) is int),
                 "批次规模和种子类型不匹配")
        _require((private / "summary.md").is_file(), "缺少私有汇总")
        return AuditCounts(len(sids), sum(map(len, steps.values())), sum(not seq for seq in steps.values()), counts)
    except AuditError:
        raise
    except (OSError, ValueError, TypeError, csv.Error, RecursionError) as exc:
        raise AuditError("产物缺失、不可读或格式无效") from exc


def _write_jsonl(path: Path, rows) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(encode(row) + "\n")


def _sum_usage(rows: list[tuple[PlannedRun, RunResult]]) -> dict | None:
    responses = [usage for _, run in rows for usage in run.usage]
    reported = [usage for usage in responses if usage is not None]
    if not reported:
        return None
    fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    return {
        "responses": len(responses), "responses_with_usage": len(reported),
        **{key: sum(usage[key] for usage in reported if key in usage)
           if any(key in usage for usage in reported) else None for key in fields},
    }


def write_batch(
    output_root: Path, backend: str, seed: int | None, inputs: StudyInputs,
    fixture: bytes, environment: str, provider: Provider, rows: list[tuple[PlannedRun, RunResult]],
) -> tuple[Path, AuditCounts]:
    """先在同一磁盘的暂存目录写入并审计，再发布为独立批次。"""
    batch_id = uuid4().hex
    backend_dir = output_root / backend
    backend_dir.mkdir(parents=True, exist_ok=True)
    target = backend_dir / batch_id
    planned = {mode: sum(plan.mode == mode for plan, _ in rows) for mode in MODES}
    manifest = {
        "batch_id": batch_id, "backend": backend, "simulated": backend == "offline", "seed": seed,
        "environment": environment, "environment_sha256": sha256(fixture).hexdigest(),
        "input_sha256": inputs.hashes, "tool_definitions_sha256": sha256(encode(tool_definitions()).encode()).hexdigest(),
        "prompt_version": PROMPT_VERSION, "system_prompt_sha256": sha256(SYSTEM_PROMPT.encode()).hexdigest(),
        "software": {"agentlinkability": __version__, "python": platform.python_version()},
        "planned_counts": planned, "max_tool_attempts": MAX_CALLS, "max_model_decisions": MAX_DECISIONS,
        "usage": _sum_usage(rows), **provider.provenance(),
    }
    with tempfile.TemporaryDirectory(prefix=".partial-", dir=backend_dir) as temp:
        stage = Path(temp)
        observer, private = stage / "observer", stage / "private"
        observer.mkdir()
        private.mkdir()
        ordered = sorted(rows, key=lambda pair: pair[1].sid)
        _write_jsonl(observer / "sessions.jsonl", ({"sid": run.sid} for _, run in ordered))
        _write_jsonl(observer / "events.jsonl", (
            {"sid": event.sid, "step": event.step, "tool": event.tool, "status": event.status}
            for _, run in ordered for event in run.events
        ))
        with (private / "labels.csv").open("x", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(LABEL_FIELDS)
            for plan, run in ordered:
                req = plan.request
                writer.writerow((run.sid, req.request_id, req.user_id, req.task_id, plan.mode,
                                 run.run_status, len(run.events), run.model_retries, run.failure_code))
        _write_jsonl(private / "review.jsonl", (
            {"sid": run.sid, "final_answer": run.final_answer, "answer_grade": "pending",
             "preference_review": "pending"}
            for _, run in ordered
        ))
        (private / "manifest.json").write_text(encode(manifest) + "\n", encoding="utf-8")
        (private / "summary.md").write_text(summarize(rows, planned, backend), encoding="utf-8")
        counts = audit_run(stage)
        if target.exists():
            raise AuditError("批次目录已存在，无法发布")
        stage.rename(target)
    return target, counts
