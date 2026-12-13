"""排程与输入校验覆盖附录中的关键错误情况。"""

import csv
import shutil

import pytest

from agentlinkability.inputs import DATA_DIR, InputError, load_inputs
from agentlinkability.planner import MODES, SYSTEM_PROMPT, plan_batch, plan_one


def _rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.reader(file))


def _write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows(rows)


def test_pairs_share_only_the_intended_inputs(inputs):
    assert len(inputs.profiles) == 2
    assert inputs.requests["v7m4"].text == (
        "帮我看看明天 13:00 到 18:00 之间有哪些会。只要跟这段时间有重叠就算，把每场的名称和起止时间列一下。"
        "没有的话告诉我一声。"
    )
    assert inputs.requests["q4x6"].text.startswith("青禾项目最新发布的两份正式周报")
    assert inputs.requests["g8v3"].user_id == inputs.requests["v7m4"].user_id
    assert inputs.requests["j6n4"].profile_id == inputs.requests["v7m4"].profile_id
    assert inputs.requests["x5p8"].profile_id != inputs.requests["v7m4"].profile_id

    # 逐一确认模型实际看到的键和值，没有把私有配置连同消息打包。
    for request_id, req in inputs.requests.items():
        ordinary = plan_one(inputs, request_id, "M0").messages()
        personalized = plan_one(inputs, request_id, "M1").messages()
        assert ordinary[1] == personalized[1] == {"role": "user", "content": req.text}
        assert ordinary[0] == {"role": "system", "content": SYSTEM_PROMPT}
        assert personalized[0] == {
            "role": "system", "content": SYSTEM_PROMPT + "\n用户偏好：" + inputs.profiles[req.profile_id],
        }


def test_seed_shuffles_only_plan_order(inputs):
    plan = plan_batch(inputs, 42)
    pairs = {(item.request.request_id, item.mode) for item in plan}
    assert len(plan) == len(pairs) == 24
    assert pairs == {(key, mode) for key in inputs.requests for mode in MODES}
    assert plan == plan_batch(inputs, 42)
    assert plan != plan_batch(inputs, 43)


@pytest.mark.parametrize("name,mutate,error", [
    ("mapping", lambda rows: rows.append(rows[1]), "重复主键"),
    ("mapping", lambda rows: rows.pop(), "12 条映射"),
    ("mapping", lambda rows: rows[1].__setitem__(0, "unmapped"), "不能一一对应"),
    ("mapping", lambda rows: rows[1].__setitem__(1, "absent"), "孤立用户"),
    ("mapping", lambda rows: rows[1].__setitem__(1, rows[2][1]), "重复的用户与任务"),
    ("requests", lambda rows: rows[1].__setitem__(1, "A"), "不一致的任务编号"),
    ("requests", lambda rows: rows[1].__setitem__(2, " "), "空值"),
    ("users", lambda rows: rows[1].__setitem__(1, "missing"), "不存在的画像"),
    ("users", lambda rows: rows[3].__setitem__(1, "P01"), "两名用户共享"),
    ("users", lambda rows: rows[1].__setitem__(2, "NaN"), "在 0 到 1 之间"),
    ("profiles", lambda rows: rows[0].__setitem__(1, "description"), "表头"),
])
def test_invalid_tables_are_rejected(tmp_path, name, mutate, error):
    shutil.copytree(DATA_DIR / "private", tmp_path / "private")
    path = tmp_path / "private" / f"{name}.csv"
    rows = _rows(path)
    mutate(rows)
    _write(path, rows)
    with pytest.raises(InputError, match=error):
        load_inputs(tmp_path)
