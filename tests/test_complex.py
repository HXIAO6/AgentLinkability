"""覆盖 16 个复杂环境工具及新旧环境的隔离。"""

import csv
import json
from pathlib import Path

import pytest

from agentlinkability.__main__ import main
from agentlinkability.environments import VERSION, environment_fixture, environment_inputs, make_registry
from agentlinkability.export import AuditError, audit_run
from agentlinkability.planner import plan_batch


@pytest.fixture
def registry():
    return make_registry(VERSION, environment_fixture(VERSION))


@pytest.mark.parametrize("tool,args,key", [
    ("product_search", {"max_price": 400}, "price"),
    ("product_detail", {"id": "P1"}, "warranty_months"),
    ("product_reviews", {"id": "P1"}, "review"),
    ("product_compare", {"ids": ["P2", "P1"]}, "weight_g"),
    ("transport_search", {"from_city": "南京", "to_city": "杭州"}, "departure"),
    ("hotel_search", {"max_price": 300}, "check_in"),
    ("attraction_search", {}, "opens"),
    ("attraction_detail", {"id": "A1"}, "note"),
    ("paper_search", {"keyword": "智能体 隐私泄露", "year_from": 2024}, "synthetic"),
    ("paper_abstract", {"id": "R1"}, "abstract"),
    ("paper_detail", {"id": "R1"}, "method"),
    ("paper_citations", {"id": "R1"}, "citations"),
    ("service_search", {"members": 5, "max_monthly": 200, "versions": True}, "team_monthly"),
    ("service_detail", {"id": "S1"}, "retention_days"),
    ("service_compare", {"ids": ["S2", "S1"]}, "permissions"),
    ("service_reviews", {"id": "S1"}, "review"),
])
def test_each_complex_tool_validates_arguments(registry, tool, args, key):
    result = registry.execute(tool, json.dumps(args))
    assert result["status"] == "ok"
    data = result["data"]
    assert key in (data[0] if isinstance(data, list) else data)
    assert registry.execute(tool, json.dumps({**args, "extra": True}))["code"] == "INVALID_ARGUMENT"


def test_complex_search_and_comparison_edges(registry):
    # 预算边界、按席计费、合成标识及回程是任务中的关键约束。
    def data(name, **args):
        return registry.execute(name, json.dumps(args))["data"]

    assert all(r["price"] <= 400 for r in data("product_search", max_price=400))
    assert {r["id"] for r in data("product_search", max_price=400)} == {f"P{i}" for i in range(1, 11)} - {"P7"}
    assert [r["id"] for r in data("product_compare", ids=["P2", "P1"])] == ["P2", "P1"]
    assert all(r["to_city"] == "南京" for r in data("transport_search", from_city="杭州", to_city="南京"))
    papers = data("paper_search", keyword="智能体 隐私泄露", year_from=2024, year_to=2026)
    assert len(papers) == 7 and all(r["synthetic"] and 2024 <= r["year"] <= 2026 for r in papers)
    plans = data("service_search", members=5, max_monthly=200, sharing=True, versions=True)
    assert {r["id"] for r in plans} == {"S1", "S2", "S3", "S4", "S8"}
    assert next(r for r in plans if r["id"] == "S2")["team_monthly"] == 130
    assert registry.execute("service_search", '{"versions":1}')["code"] == "INVALID_ARGUMENT"
    assert registry.execute("product_detail", '{"id":"missing"}')["code"] == "NOT_FOUND"
    assert registry.execute("calendar_search", "{}")["code"] == "UNKNOWN_TOOL"


def test_complex_batch_and_resume(tmp_path):
    # 已完成批次续跑原样返回，公开轨迹包含且只包含复杂环境工具。
    flags = ["--output-root", str(tmp_path)]
    assert main(["batch", "--environment", VERSION, *flags]) == 0
    run, = (tmp_path / "offline").iterdir()
    assert main(["batch", "--resume", run.name, *flags]) == 0
    assert main(["batch", "--resume", run.name, "--environment", "office-v1", *flags]) == 2
    assert audit_run(run).by_mode == {"M0": 12, "M1": 12}
    manifest = json.loads((run / "private/manifest.json").read_text(encoding="utf-8"))
    assert manifest["environment"] == VERSION
    event = run / "observer/events.jsonl"
    rows = event.read_text(encoding="utf-8").splitlines()
    altered = json.loads(rows[0])
    altered["tool"] = "calendar_search"
    event.write_text("\n".join([json.dumps(altered), *rows[1:]]) + "\n", encoding="utf-8")
    with pytest.raises(AuditError, match="事件工具或状态"):
        audit_run(run)


def test_complex_prompts_same_request_across_modes():
    base = environment_inputs("office-v1")
    inputs = environment_inputs(VERSION)
    assert inputs.profiles == base.profiles
    plan = plan_batch(inputs, 42)
    assert len(plan) == 24
    for request in inputs.requests.values():
        m0, m1 = sorted((r for r in plan if r.request == request), key=lambda r: r.mode)
        assert m0.messages()[1] == m1.messages()[1]
        assert m1.system_prompt == m0.system_prompt + "\n用户偏好：" + base.profiles[request.profile_id]
