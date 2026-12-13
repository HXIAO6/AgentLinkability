"""UTF-8 JSON 编解码，拒绝重复字段和非标准数字。"""

import json


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("JSON 存在重复字段")
    return result


def _invalid_number(_value: str) -> None:
    raise ValueError("JSON 存在非标准数字")


def decode(raw: str | bytes):
    return json.loads(raw, object_pairs_hook=_unique_fields, parse_constant=_invalid_number)


def encode(value) -> str:
    # 固定紧凑格式，导出与哈希均不依赖系统区域和空格设置。
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
