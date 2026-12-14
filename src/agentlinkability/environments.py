"""实验环境独立加载，办公版仍使用原输入、原工具和原提示。"""

from hashlib import sha256
from pathlib import Path

from .complex import ComplexTools, TASKS as COMPLEX_TASKS, VERSION
from .inputs import DATA_DIR, InputError, StudyInputs, StudyRequest, _read_table, load_inputs
from .registry import SPECS, ToolRegistry
from .tools import OfficeTools

OFFICE = "office-v1"
ENVIRONMENTS = (OFFICE, VERSION)
COMPLEX_PROMPT_VERSION = "complex-prompt-v1"
COMPLEX_PROMPT = (
    "你是中文助手。今天是2026年12月14日，使用北京时间。当前任务使用共享的只读模拟资料库，"
    "商品、服务、旅行安排和论文均为合成数据。旅行按一人、周末两天一夜规划，近三年指2024至2026年。"
    "可自行决定是否和如何使用工具。根据可获得的信息用中文回答，信息不足时明确说明。"
)
REQUEST_HASH = "aba3760550ad76227fa257474259ee881a922654642f0587779970ae6a10b83e"


def environment_inputs(environment: str, data_dir: Path = DATA_DIR) -> StudyInputs:
    if environment not in ENVIRONMENTS:
        raise InputError("未知实验环境")
    office = load_inputs(data_dir, frozen=True)
    if environment == OFFICE:
        return office
    path = data_dir.parent / "experiments" / "pilot_02b" / "requests.csv"
    raw = path.read_bytes()
    if sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != REQUEST_HASH:
        raise InputError("complex-v1 请求内容与冻结版本不符")
    # 沿用原用户的画像映射，复杂任务表只添加同一批用户的新请求。
    import csv
    import io

    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""))
    fields = ("request_id", "user_id", "task_id", "request_text")
    if tuple(reader.fieldnames or ()) != fields:
        raise InputError("复杂任务请求表列名不符")
    users = {req.user_id: req.profile_id for req in office.requests.values()}
    requests = {}
    seen = set()
    for row in reader:
        key, user, task, text = (row[field] for field in fields)
        if (set(row) != set(fields) or key in requests or user not in users or task not in COMPLEX_TASKS
            or not key or not text.strip() or (user, task) in seen):
            raise InputError("复杂任务的请求或用户映射不合法")
        requests[key] = StudyRequest(key, user, users[user], task, text)
        seen.add((user, task))
    if seen != {(user, task) for user in users for task in COMPLEX_TASKS}:
        raise InputError("复杂任务请求未覆盖全部用户和任务")
    return StudyInputs(office.profiles, requests, {
        "profiles.csv": office.hashes["profiles.csv"], "users.csv": office.hashes["users.csv"],
        "complex_requests.csv": sha256(raw).hexdigest(),
    }, COMPLEX_TASKS)


def environment_fixture(environment: str, data_dir: Path = DATA_DIR) -> bytes:
    if environment not in ENVIRONMENTS:
        raise InputError("未知实验环境")
    return (data_dir / "fixtures" / f"{environment}.json").read_bytes()


def environment_specs(environment: str) -> dict:
    return ComplexTools.specs if environment == VERSION else SPECS


def make_registry(environment: str, fixture: bytes) -> ToolRegistry:
    api = ComplexTools(fixture) if environment == VERSION else OfficeTools(fixture)
    return ToolRegistry(api, environment_specs(environment))
