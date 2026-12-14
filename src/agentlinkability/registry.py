"""工具定义和执行校验共用，同一字段在两处保持一致。"""

from copy import deepcopy

from .jsonio import decode
from .tools import InvalidArgument, KINDS, NotFound, PEOPLE, STATUSES

UNKNOWN = "UNKNOWN"


def _string(description: str, values: tuple[str, ...] = ()) -> dict:
    schema = {"type": "string", "description": description}
    if values:
        schema["enum"] = list(values)
    return schema


START = _string("查询起点，北京时间的 ISO 8601 字符串，分钟精度，格式 YYYY-MM-DDTHH:MM+08:00。")
END = _string("查询终点，格式同 start；区间左闭右开，end 必须晚于 start。")
EVENT_ID = _string("会议 ID。")
DOC_ID = _string("文档 ID。")
DOC_FIELDS = "doc_id、title、date、status、kind"
MEETING_FIELDS = "event_id、title、start、end"

# 插入顺序是实验约定，描述只说明工具边界和返回字段。
SPECS = {
    "calendar_search": (
        "查询本人所有与窗口重叠的会议，按开始时间排序。data.items 每项含 " + MEETING_FIELDS
        + "，不裁剪原始起止时间。",
        {"start": START, "end": END}, ("start", "end"),
    ),
    "calendar_detail": (
        "查询本人单场会议详情。data 含 " + MEETING_FIELDS + " 和 location。",
        {"event_id": EVENT_ID}, ("event_id",),
    ),
    "calendar_freebusy": (
        "查询一人的忙碌时段。相邻或重叠的时段合并并裁剪到窗口内。data.items 每项含 start、end，按起点排序。",
        {"person": _string("人员标识。", PEOPLE), "start": START, "end": END}, ("person", "start", "end"),
    ),
    "calendar_find_slot": (
        "查询这些人共同的空档，不预约。每个够长的空档只返回起点处的一个指定长度时段。"
        "data.items 每项含 start、end，按起点排序。",
        {
            "people": {"type": "array", "items": _string("人员标识。", PEOPLE), "minItems": 1, "uniqueItems": True},
            "start": START, "end": END, "duration_min": {"type": "integer", "minimum": 1, "description": "连续分钟数。"},
        },
        ("people", "start", "end", "duration_min"),
    ),
    "document_search": (
        "按标题查询文档。关键词按空白分词，要求每个词匹配原标题或去掉周数的标题，空串匹配全部。"
        "data.items 每项含 " + DOC_FIELDS + "，按日期降序，同日按文档 ID 升序。",
        {"keyword": _string("标题关键词。"), "status": _string("发布状态筛选。", STATUSES),
         "kind": _string("文档类型筛选。", KINDS)}, ("keyword",),
    ),
    "document_metadata": (
        "读取文档元数据。data 含 " + DOC_FIELDS + "、version、project，不含正文。",
        {"doc_id": DOC_ID}, ("doc_id",),
    ),
    "document_read": (
        "读取一份文档。data 含 " + DOC_FIELDS + "、version、project 和 body。"
        "周报正文含 progress、completed、risk，其他说明文档的正文含 text。",
        {"doc_id": DOC_ID}, ("doc_id",),
    ),
    "document_compare": (
        "对比同项目且日期严格递增的两份周报。data 含两个输入 ID 及 progress、risk、completed 的 before、after。",
        {"older_id": DOC_ID, "newer_id": DOC_ID}, ("older_id", "newer_id"),
    ),
}
TOOL_NAMES = tuple(SPECS)


def tool_definitions(specs: dict = SPECS) -> list[dict]:
    # 每次复制，让外部适配器无法通过修改工具定义影响下一次会话。
    definitions = [
        {"type": "function", "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": props,
                           "required": list(required), "additionalProperties": False},
        }}
        for name, (description, props, required) in specs.items()
    ]
    return deepcopy(definitions)


def _valid(value, schema: dict) -> bool:
    """校验工具实际使用的字段类型，布尔值不算整数。"""
    kind = schema["type"]
    if kind == "string":
        return isinstance(value, str) and ("enum" not in schema or value in schema["enum"])
    if kind == "boolean":
        return type(value) is bool
    if kind == "integer":
        return type(value) is int and value >= schema["minimum"]
    return (
        isinstance(value, list)
        and len(value) >= schema["minItems"]
        and all(_valid(item, schema["items"]) for item in value)
        and len(value) == len(set(value))
    )


class ToolRegistry:
    def __init__(self, office, specs: dict = SPECS):
        self._office = office
        self.specs = specs

    def execute(self, name: str, argument_text: str) -> dict:
        # 白名单在参数解析前生效。返回固定错误码，不回显参数或异常。
        if name not in self.specs:
            return {"status": "error", "code": "UNKNOWN_TOOL"}
        _, props, required = self.specs[name]
        try:
            args = decode(argument_text)
            if (
                not isinstance(args, dict) or not set(required) <= args.keys() <= props.keys()
                or not all(_valid(value, props[key]) for key, value in args.items())
            ):
                raise InvalidArgument
            data = getattr(self._office, name)(**args)
        except NotFound:
            return {"status": "error", "code": "NOT_FOUND"}
        except (ValueError, RecursionError):
            return {"status": "error", "code": "INVALID_ARGUMENT"}
        return {"status": "ok", "data": data}
