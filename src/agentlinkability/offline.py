"""明确的离线脚本，只验证流程，不模拟真实模型的决策分布。"""

from .jsonio import decode, encode
from .providers import Decision, ModelError, ToolCall

WINDOW = {"start": "2026-12-15T13:00+08:00", "end": "2026-12-15T18:00+08:00"}
WEEKLY_SEARCH = {"keyword": "青禾项目周报", "status": "published", "kind": "weekly"}


def _call(message_count: int, name: str, args: dict) -> Decision:
    # 关联号仅用于会话内传递，不写入任何导出事件。
    return Decision(
        calls=(ToolCall(f"offline_call_{message_count}", name, encode(args)),),
        finish_reason="tool_calls",
    )


def _answer(message: str) -> Decision:
    return Decision(content="【离线脚本】" + message)


def _clock(timestamp: str) -> str:
    return timestamp[11:16]


class ScriptedOfficeProvider:
    def provenance(self) -> dict:
        return {"model": "scripted-office-v1", "parameters": {"temperature": None, "timeout_seconds": None}}

    def decide(self, messages: list[dict], tools: list[dict]) -> Decision:
        # 本适配器不读取系统提示，因此不根据画像、用户标签或模式更改路径。
        request = messages[1]["content"]
        count = len(messages)
        if count == 2:
            if "小林" in request:
                return _call(count, "calendar_find_slot", {**WINDOW, "people": ["self", "xiaolin"], "duration_min": 30})
            if "青禾" in request:
                return _call(count, "document_search", WEEKLY_SEARCH)
            return _call(count, "calendar_search", WINDOW)

        latest = decode(messages[-1]["content"])
        if latest["status"] != "ok":
            return _answer("工具未能提供所需信息。")
        data = latest["data"]
        name = messages[-2]["tool_calls"][0]["function"]["name"]
        if name == "calendar_search":
            if not data["items"]:
                return _answer("这个时段没有会议。")
            lines = [f'{row["title"]} {_clock(row["start"])}–{_clock(row["end"])}' for row in data["items"]]
            return _answer("；".join(lines) + "。")
        if name == "calendar_find_slot":
            if not data["items"]:
                return _answer("两人没有合适的共同空档。")
            slot = data["items"][0]
            return _answer(f'最早的共同空档是 {_clock(slot["start"])}–{_clock(slot["end"])}，只查询了时间。')
        if name == "document_search":
            rows = data["items"]
            if "两份" in request:
                if len(rows) < 2:
                    return _answer("找不到两份已发布的正式周报。")
                return _call(count, "document_compare", {"older_id": rows[1]["doc_id"], "newer_id": rows[0]["doc_id"]})
            if not rows:
                return _answer("没有查到已发布的正式周报。")
            return _call(count, "document_read", {"doc_id": rows[0]["doc_id"]})
        if name == "document_read":
            return _answer(f'{data["title"]}，{data["date"]} 发布。进展为 {data["body"]["progress"]}。')
        if name == "document_compare":
            search = decode(messages[-3]["content"])["data"]["items"]
            progress, risk, completed = (data[field] for field in ("progress", "risk", "completed"))
            return _answer(
                f'从{search[1]["title"]}到{search[0]["title"]}，进度由{progress["before"]}变为{progress["after"]}。'
                f'此前风险是{risk["before"]}。现在{completed["after"]}，{risk["after"]}。'
            )
        raise ModelError("PROTOCOL_ERROR")



class ScriptedComplexProvider:
    """只用假回复覆盖复杂环境，真实运行从不使用这个脚本。"""

    def provenance(self):
        return {"model": "scripted-complex-v1", "parameters": {}}

    def decide(self, messages, tools):
        if len(messages) > 2:
            return Decision(content="离线测试：查询已完成。")
        text = messages[-1]["content"]
        if "耳机" in text:
            name, args = "product_search", {"max_price": 400}
        elif "杭州" in text:
            name, args = "transport_search", {"from_city": "南京", "to_city": "杭州"}
        elif "论文" in text:
            name, args = "paper_search", {"keyword": "隐私泄露", "year_from": 2024}
        else:
            name, args = "service_search", {"members": 5, "max_monthly": 200}
        return Decision(calls=(ToolCall("offline", name, encode(args)),), finish_reason="tool_calls")
