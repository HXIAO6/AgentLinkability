"""检索修订必须只改变检索，不改变主表、时间范围或候选顺序。"""
import json
from agentlinkability.complex_v2 import registry
from agentlinkability.complex_search import search_registry


def test_joined_tags():
    old = registry("G", "v2")
    basic, extra = [search_registry("G", name) for name in ("basic", "catalog")]
    assert {k:v for k,v in extra.specs.items() if k != "catalog_lookup"} == basic.specs
    for k in ("智能体隐私泄露", "智能体 隐私泄露", "智能体隐私 泄露"):
        args = json.dumps(dict(keyword=k, year_from=2024, year_to=2026))
        result = basic.execute("paper_search", args)
        assert result == extra.execute("paper_search", args)
        assert [r["id"] for r in result["data"]] == ["R1","R2","R3","R4","R5","R6","R8"]
        if " " not in k:
            assert not old.execute("paper_search", args)["data"]
    assert not basic.execute("paper_search", json.dumps(dict(keyword="空白题目")) )["data"]


def test_years():
    reg = search_registry("G", "catalog")
    # 年份条件不能被新增的标签匹配绕过。
    for start in range(2023, 2028):
        rows = reg.execute("paper_search", json.dumps(dict(keyword="智能体隐私", year_from=start, year_to=2027)))["data"]
        assert all(r["year"] >= start for r in rows)
    assert reg.execute("paper_search", '{"year_from":2026,"year_to":2024}')["status"] == "error"

