"""完全合成的外部数据适配测试，无需下载原包。"""
import json
import stat

import pytest

from agentlinkability import privacytrace as pt


def sample():
    # 两个用户均有四域，包含缓存、空会话、跨轮跳号和正文哨兵。
    rows = []
    for i in range(8):
        events = [dict(call_order=j, mcp_executed=j != 2, cache_hit=j == 2,
                       transport_success=None if j == 2 else True, outcome="success",
                       tool_name=name, server_name="SECRET", parameters="SECRET")
                  for j, name in [(1, "z"), (2, "SECRET"), (4, "a")]]
        rows.append(dict(scenario_id=str(i), profile_id=f"user{i//4}", domain=pt.DOMAINS[i%4],
                         schema_version="2.0", status="satisfied", termination_reason="done",
                         agent_model="SECRET", simulator_model="SECRET",
                         turns=[dict(content="SECRET", execution_results=events[:2]),
                                dict(execution_results=events[2:])] if i else []))
    return rows


def test_source_checks():
    # 原始输入坏行不应被静默丢弃或回显。
    with pytest.raises(ValueError, match="^JSONL 坏行$"):
        list(pt.records([b"SECRET"]))
    rows = sample()
    for invalid in (rows[:-1], rows + rows[:1], [dict(rows[0], domain="bad")]+rows[1:]):
        with pytest.raises(ValueError):
            pt.index_cases(invalid)
    cases = pt.index_cases(rows)
    for invalid in (rows[:-1], rows+rows[:1], [dict(rows[0], profile_id="wrong")]+rows[1:]):
        with pytest.raises(ValueError):
            pt.extract(invalid, cases)
    for order in (1, 2):
        rows[1]["turns"][1]["execution_results"][0]["call_order"] = order
        with pytest.raises(ValueError):
            pt.extract(rows, cases)


@pytest.mark.parametrize("change", ["step", "duplicate", "label", "extra", "file", "split", "swap", "tool"])
def test_local_audit(tmp_path, change):
    # 先检查正常导出，再逐项篡改；即使攻击者重算映射摘要也要核对来源。
    rows = sample()
    data, _ = pt.extract(rows, pt.index_cases(rows))
    ids = {k: f"{int(k):032x}" for k in data}
    report = pt.summarize(data)
    files = pt.build(data, ids, report)
    for name, content in files.items():
        path = tmp_path/name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content)
        if name.startswith("observer"):
            assert b"SECRET" not in content
    mapping = tmp_path/"private/map.jsonl"
    mapping.chmod(stat.S_IREAD)
    try:
        pt.verify(tmp_path, data, report, pt.digest(mapping.read_bytes()))
        events = tmp_path/"observer/events.jsonl"
        records = list(pt.records(events.read_bytes().splitlines()))
        assert len(files["observer/sessions.jsonl"].splitlines()) == 8
        assert len(records) == 14 and [r["tool"] for r in records[:2]] == ["z", "a"]
        assert all(r["sid"] != ids["0"] for r in records)
        if change == "file":
            (events.parent/"extra").touch()
        elif change == "split":
            split = tmp_path/"private/split.jsonl"
            first = json.loads(split.read_bytes().splitlines()[0])
            split.write_bytes(split.read_bytes()+pt.encode([dict(first, split="test")]))
        elif change == "swap":
            labels = list(pt.records(mapping.read_bytes().splitlines()))
            for field in ("scenario_id", "profile_id"):
                labels[0][field], labels[4][field] = labels[4][field], labels[0][field]
            mapping.chmod(stat.S_IWRITE)
            mapping.write_bytes(pt.encode(labels))
            mapping.chmod(stat.S_IREAD)
        else:
            records[0].update({"step": dict(step=3), "duplicate": dict(step=2),
                               "label": dict(profile_id="SECRET"), "extra": dict(other=1),
                               "tool": dict(tool="SECRET")}[change])
            events.write_bytes(pt.encode(records))
        with pytest.raises(ValueError):
            pt.verify(tmp_path, data, report, pt.digest(mapping.read_bytes()))
    finally:
        # 仅恢复测试夹具权限，方便 pytest 清理临时目录。
        mapping.chmod(stat.S_IWRITE)
