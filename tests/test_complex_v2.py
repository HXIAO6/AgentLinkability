"""从注册表核对所有模拟记录、可选分支和旧版隔离。"""
import json
import pytest
from agentlinkability.complex_v2 import BOOKS, registry


def call(reg, name, **args):
    # 走实际工具白名单，防止测试绕过参数检查。
    return reg.execute(name, json.dumps(args))


@pytest.mark.parametrize("task", "EFGH")
def test_catalog(task):
    old, new = registry(task, "v1"), registry(task, "v2")
    assert len(old.specs) == 4 and set(old.specs) < set(new.specs)
    assert call(old, "catalog_lookup", ids=["R1"])["code"] == "UNKNOWN_TOOL"
    for ids in ([], ["R1", "R1"], [2], ["missing"]):
        assert call(new, "catalog_lookup", ids=ids)["status"] == "error"
    # 每个候选都要能从另一表获得同一事实，主表查询结果保持相同。
    seen = {}
    for name in old.specs:
        if not name.endswith("_search"):
            continue
        queries = [dict(from_city=a, to_city=c) for a, c in
                   [("南京", "杭州"), ("杭州", "南京")]] if name == "transport_search" else [{}]
        for query in queries:
            primary = call(old, name, **query)
            assert primary == call(new, name, **query)
            seen.update({x["id"]: x for x in primary["data"]})
    assert seen.keys() == BOOKS[task].keys()
    rows = call(new, "catalog_lookup", ids=list(seen))["data"]
    assert len(rows) == len(seen)
    for row in rows:
        for field in BOOKS[task][row["id"]]:
            assert row[field] == seen[row["id"]][field]


def test_batch():
    # 全部 18 篇摘要与原版逐篇结果一致，坏编号不能产生部分结果。
    reg = registry("G", "v2")
    ids = list(BOOKS["G"])
    assert call(reg, "paper_batch", ids=ids)["data"] == [
        call(reg, "paper_abstract", id=i)["data"] for i in ids]
    assert call(reg, "paper_batch", ids=["R1", "S1"])["status"] == "error"
    assert call(registry("H", "v2"), "paper_batch", ids=ids)["status"] == "error"
