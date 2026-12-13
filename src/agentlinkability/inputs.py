"""从私有副本读取附录，并在任何模型调用前校验映射。"""

import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import io
from pathlib import Path

TASKS = ("A", "B", "C", "D")
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
INPUT_HEADERS = {
    "profiles": ("profile_id", "shared_summary"),
    "users": ("user_id", "profile_id", "verification", "detail", "efficiency", "comparison"),
    "mapping": ("request_id", "user_id", "task_id"),
    "requests": ("request_id", "task_id", "request_text"),
}


class InputError(ValueError):
    """输入不符合本批要求，错误说明只指出问题所在的表。"""


@dataclass(frozen=True)
class StudyRequest:
    """用于私有排程，只有 text 会成为模型用户消息。"""

    request_id: str
    user_id: str
    profile_id: str
    task_id: str
    text: str


@dataclass(frozen=True)
class StudyInputs:
    profiles: dict[str, str]
    requests: dict[str, StudyRequest]
    hashes: dict[str, str]


def _read_table(raw: bytes, name: str) -> dict[str, dict[str, str]]:
    """验证列与主键，保留原始请求中的所有字符。"""
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
        header = INPUT_HEADERS[name]
        if tuple(reader.fieldnames or ()) != header:
            raise InputError(f"{name}.csv 的表头不符合要求")
        result = {}
        for row in reader:
            if None in row or any(value is None or not value.strip() for value in row.values()):
                raise InputError(f"{name}.csv 存在空值或多余字段")
            key = row[header[0]]
            if key in result:
                raise InputError(f"{name}.csv 存在重复主键")
            result[key] = row
        return result
    except (UnicodeError, csv.Error) as exc:
        raise InputError(f"{name}.csv 无法按 UTF-8 CSV 读取") from exc


def _check_users(users: dict, profiles: dict) -> None:
    """偏好值只在读表时核对，不放入可排程请求。"""
    for user in users.values():
        if user["profile_id"] not in profiles:
            raise InputError("users.csv 引用了不存在的画像")
        for field in INPUT_HEADERS["users"][2:]:
            try:
                value = Decimal(user[field])
            except InvalidOperation as exc:
                raise InputError("users.csv 存在不合法的偏好数值") from exc
            if not value.is_finite() or not 0 <= value <= 1:
                raise InputError("users.csv 的偏好数值必须在 0 到 1 之间")
    counts = sorted(sum(user["profile_id"] == p for user in users.values()) for p in profiles)
    if counts != [1, 2]:
        raise InputError("本批要求两名用户共享一份画像，另一名使用第二份")


def load_inputs(data_dir: Path = DATA_DIR) -> StudyInputs:
    """检查各表能否一一对应，哈希由实际读入的文件字节计算。"""
    try:
        source = {name: (data_dir / "private" / f"{name}.csv").read_bytes() for name in INPUT_HEADERS}
    except OSError as exc:
        raise InputError("无法读取 data/private 下的附录 CSV") from exc
    profiles, users, mapping, requests = (
        _read_table(source[name], name) for name in INPUT_HEADERS
    )
    if (len(profiles), len(users), len(mapping), len(requests)) != (2, 3, 12, 12):
        raise InputError("需要 2 份画像、3 名用户、12 条映射和 12 条请求")
    _check_users(users, profiles)
    if mapping.keys() != requests.keys():
        raise InputError("映射表和请求表的请求编号不能一一对应")

    output = {}
    seen = set()
    for key, row in mapping.items():
        user_id, task_id = row["user_id"], row["task_id"]
        if user_id not in users or task_id not in TASKS or task_id != requests[key]["task_id"]:
            raise InputError("映射表存在孤立用户、非法任务或不一致的任务编号")
        pair = (user_id, task_id)
        if pair in seen:
            raise InputError("存在重复的用户与任务组合")
        seen.add(pair)
        output[key] = StudyRequest(
            key, user_id, users[user_id]["profile_id"], task_id, requests[key]["request_text"]
        )
    if seen != {(user, task) for user in users for task in TASKS}:
        raise InputError("每位用户必须恰好覆盖 A、B、C、D")
    hashes = {f"{name}.csv": sha256(raw).hexdigest() for name, raw in source.items()}
    return StudyInputs({key: row["shared_summary"] for key, row in profiles.items()}, output, hashes)
