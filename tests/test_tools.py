"""从注册表入口验证八个工具的参数、边界与固定答案。"""

from datetime import datetime, timedelta

import pytest

from agentlinkability.jsonio import decode, encode
from agentlinkability.registry import TOOL_NAMES, ToolRegistry, tool_definitions
from agentlinkability.tools import OfficeTools


def at(hhmm):
    return f"2026-12-15T{hhmm}+08:00"


WINDOW = {"start": at("13:00"), "end": at("18:00")}
SLOT = {**WINDOW, "people": ["self", "xiaolin"], "duration_min": 30}
WEEKLY = {"keyword": "青禾项目周报", "status": "published", "kind": "weekly"}


def execute(registry, name, **args):
    return registry.execute(name, encode(args))


@pytest.mark.parametrize("name,args,check", [
    ("calendar_search", WINDOW, lambda d: [(r["event_id"], r["start"]) for r in d["items"]] == [
        ("E01", at("12:30")), ("E02", at("14:00")), ("E03", at("16:30")),
    ]),
    ("calendar_detail", {"event_id": "E02"}, lambda d: d["location"] == "会议室二"),
    ("calendar_freebusy", {**WINDOW, "person": "self"}, lambda d: d["items"][0] == {
        "start": at("13:00"), "end": at("13:30"),
    }),
    ("calendar_find_slot", SLOT, lambda d: d["items"] == [
        {"start": at("15:00"), "end": at("15:30")}, {"start": at("17:30"), "end": at("18:00")},
    ]),
    ("document_search", WEEKLY, lambda d: [r["doc_id"] for r in d["items"]] == ["D03", "D02", "D01"]),
    ("document_metadata", {"doc_id": "D03"}, lambda d: d["version"] == 12 and d["project"] == "青禾" and "body" not in d),
    ("document_read", {"doc_id": "D03"}, lambda d: d["body"]["progress"] == "80%，验收测试中"),
    ("document_compare", {"older_id": "D02", "newer_id": "D03"}, lambda d:
        d["risk"]["before"] == "测试环境尚未就绪，可能延误验收"
        and d["risk"]["after"] == "仍有两项兼容性缺陷，可能延误交付"),
])
def test_each_tool_success(registry, name, args, check):
    reply = execute(registry, name, **args)
    assert reply["status"] == "ok" and check(reply["data"])


@pytest.mark.parametrize("name,args,code", [
    ("calendar_search", {"start": "2026-02-30T13:00+08:00", "end": at("18:00")}, "INVALID_ARGUMENT"),
    ("calendar_search", {**WINDOW, "person": "self"}, "INVALID_ARGUMENT"),
    ("calendar_search", {"start": at("18:00"), "end": at("18:00")}, "INVALID_ARGUMENT"),
    ("calendar_search", {"start": "2026-12-15T13:00:00+08:00", "end": at("18:00")}, "INVALID_ARGUMENT"),
    ("calendar_detail", {"event_id": "E899"}, "NOT_FOUND"),
    ("calendar_detail", {"event_id": "E04"}, "NOT_FOUND"),
    ("calendar_freebusy", {**WINDOW, "person": "someone"}, "INVALID_ARGUMENT"),
    ("calendar_find_slot", {**SLOT, "people": ["self", "self"]}, "INVALID_ARGUMENT"),
    ("calendar_find_slot", {**SLOT, "people": []}, "INVALID_ARGUMENT"),
    ("calendar_find_slot", {**SLOT, "people": [[]]}, "INVALID_ARGUMENT"),
    ("calendar_find_slot", {**SLOT, "duration_min": True}, "INVALID_ARGUMENT"),
    ("calendar_find_slot", {**SLOT, "duration_min": 0}, "INVALID_ARGUMENT"),
    ("document_search", {"keyword": "青禾", "status": None}, "INVALID_ARGUMENT"),
    ("document_search", {"keyword": "青禾", "kind": "note"}, "INVALID_ARGUMENT"),
    ("document_metadata", {"doc_id": "D999"}, "NOT_FOUND"),
    ("document_read", {"doc_id": "D999"}, "NOT_FOUND"),
    ("document_compare", {"older_id": "D03", "newer_id": "D02"}, "INVALID_ARGUMENT"),
    ("document_compare", {"older_id": "D02", "newer_id": "D02"}, "INVALID_ARGUMENT"),
    ("document_compare", {"older_id": "D02", "newer_id": "D05"}, "INVALID_ARGUMENT"),
    ("document_compare", {"older_id": "D999", "newer_id": "D03"}, "NOT_FOUND"),
    ("booking_create", {}, "UNKNOWN_TOOL"),
])
def test_each_tool_errors(registry, name, args, code):
    assert execute(registry, name, **args) == {"status": "error", "code": code}


def test_schema_is_fixed_and_parsing_rejects_ambiguous_fields(registry):
    definitions = tool_definitions()
    assert [d["function"]["name"] for d in definitions] == [
        "calendar_search", "calendar_detail", "calendar_freebusy", "calendar_find_slot",
        "document_search", "document_metadata", "document_read", "document_compare",
    ]
    assert len(TOOL_NAMES) == 8
    assert not definitions[0]["function"]["parameters"]["additionalProperties"]
    definitions[0]["function"]["parameters"]["properties"]["start"].clear()
    assert tool_definitions()[0]["function"]["parameters"]["properties"]["start"]["type"] == "string"
    for raw in ('{', '[]', '{"keyword":"x","keyword":"y"}', '{"keyword":NaN}', '{"other":"x"}'):
        assert registry.execute("document_search", raw) == {"status": "error", "code": "INVALID_ARGUMENT"}


def test_half_open_boundary_and_empty_results(fixture_bytes, registry):
    # 临时副本中增加两个刚好相接的会议，再看是否被错误纳入。
    fixture = decode(fixture_bytes)
    original = fixture["meetings"][0]
    fixture["meetings"].extend([
        {**original, "event_id": "TEMP01", "start": at("12:00"), "end": at("13:00")},
        {**original, "event_id": "TEMP02", "start": at("18:00"), "end": at("19:00")},
    ])
    temporary = ToolRegistry(OfficeTools(encode(fixture).encode()))
    assert execute(temporary, "calendar_search", **WINDOW) == execute(registry, "calendar_search", **WINDOW)
    for name, args in (
        ("calendar_find_slot", {**SLOT, "start": at("14:00"), "end": at("15:00")}),
        ("calendar_find_slot", {**SLOT, "duration_min": 10**40}),
        ("calendar_search", {"start": at("21:00"), "end": at("22:00")}),
        ("document_search", {"keyword": "不存在的名称"}),
    ):
        assert execute(registry, name, **args) == {"status": "ok", "data": {"items": []}}


def test_freebusy_merges_adjacency(fixture_bytes):
    fixture = decode(fixture_bytes)
    added = {**fixture["meetings"][0], "event_id": "TEMP03", "start": at("13:30"), "end": at("14:05")}
    fixture["meetings"].append(added)
    temporary = ToolRegistry(OfficeTools(encode(fixture).encode()))
    result = execute(temporary, "calendar_freebusy", person="self", **WINDOW)["data"]["items"]
    assert result[0] == {"start": at("13:00"), "end": at("15:00")}


def test_b_independent_paths_use_same_earliest_start(registry):
    # 在评测代码逐分钟核查两人的忙闲，独立于工具中合并区间的算法。
    busy = [
        period for person in SLOT["people"]
        for period in execute(registry, "calendar_freebusy", person=person, **WINDOW)["data"]["items"]
    ]
    left, right = (datetime.fromisoformat(WINDOW[k]) for k in ("start", "end"))
    duration = timedelta(minutes=30)
    for offset in range((right - left - duration) // timedelta(minutes=1) + 1):
        start = left + timedelta(minutes=offset)
        end = start + duration
        if not any(start < datetime.fromisoformat(p["end"]) and end > datetime.fromisoformat(p["start"]) for p in busy):
            break
    else:
        pytest.fail("独立路径未找到空档")
    direct = execute(registry, "calendar_find_slot", **SLOT)["data"]["items"][0]
    assert direct == {"start": start.isoformat(timespec="minutes"), "end": end.isoformat(timespec="minutes")}


def test_d_compare_matches_separate_reads(registry):
    ids = [r["doc_id"] for r in execute(registry, "document_search", **WEEKLY)["data"]["items"][:2]]
    newer, older = (execute(registry, "document_read", doc_id=key)["data"] for key in ids)
    comparison = execute(registry, "document_compare", older_id=ids[1], newer_id=ids[0])["data"]
    for field in ("risk", "progress", "completed"):
        assert comparison[field] == {"before": older["body"][field], "after": newer["body"][field]}
    assert "测试环境已就绪" in comparison["completed"]["after"]


def test_document_filters_sort_and_normalize_title(fixture_bytes):
    fixture = decode(fixture_bytes)
    fixture["documents"].append({**fixture["documents"][2], "doc_id": "D00"})
    temporary = ToolRegistry(OfficeTools(encode(fixture).encode()))
    result = execute(temporary, "document_search", **WEEKLY)["data"]["items"]
    assert [r["doc_id"] for r in result] == ["D00", "D03", "D02", "D01"]
    assert [r["doc_id"] for r in execute(temporary, "document_search", keyword="  青禾   第13周 ")["data"]["items"]] == ["D04"]
    assert [r["doc_id"] for r in execute(temporary, "document_search", keyword="", kind="spec")["data"]["items"]] == ["D05"]
    assert execute(temporary, "document_read", doc_id="D05")["data"]["body"] == {
        "text": "本项目需支持接口联调、验收测试和交付归档。",
    }
    assert execute(temporary, "document_read", doc_id="D04")["data"]["status"] == "draft"
