"""八个办公工具，只读同一份合成环境。"""

from datetime import datetime, timedelta
from pathlib import Path
import re

from .inputs import DATA_DIR
from .jsonio import decode

PEOPLE = ("self", "xiaolin")
STATUSES = ("published", "draft")
KINDS = ("weekly", "spec")
TIME_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}\+08:00")
WEEK_NUMBER = re.compile(r"第[0-9]+周")
CALENDAR_FIELDS = ("event_id", "title", "start", "end")
DOC_FIELDS = ("doc_id", "title", "date", "status", "kind")
DOC_META_FIELDS = (*DOC_FIELDS, "version", "project")
COMPARE_FIELDS = ("progress", "risk", "completed")


class InvalidArgument(ValueError):
    """参数通过字段校验后仍可能违反时间或逻辑约束。"""


class NotFound(LookupError):
    """只报告找不到，不透露其他人员的记录。"""


def _parse_time(value: str) -> datetime:
    if not TIME_PATTERN.fullmatch(value):
        raise InvalidArgument
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise InvalidArgument from exc


def _window(start: str, end: str) -> tuple[datetime, datetime]:
    first, last = _parse_time(start), _parse_time(end)
    if first >= last:
        raise InvalidArgument
    return first, last


def _period(start: datetime, end: datetime) -> dict[str, str]:
    return {"start": start.isoformat(timespec="minutes"), "end": end.isoformat(timespec="minutes")}


def _fields(row: dict, names: tuple[str, ...]) -> dict:
    return {name: row[name] for name in names}


def _merge(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """先排序，再把相交或首尾相接的忙段合成一段。"""
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


class OfficeTools:
    """每个会话加载同一快照，返回值不能修改后续会话的环境。"""

    def __init__(self, raw: bytes):
        fixture = decode(raw)
        if (fixture["version"], fixture["today"], fixture["timezone"]) != (
            "office-v1", "2026-12-14", "Asia/Shanghai"
        ):
            raise ValueError("模拟环境版本、日期或时区不符合 office-v1")
        self.version = fixture["version"]
        self._meetings = [
            (meeting, *_window(meeting["start"], meeting["end"])) for meeting in fixture["meetings"]
        ]
        self._documents = {row["doc_id"]: row for row in fixture["documents"]}

    @classmethod
    def from_data(cls, data_dir: Path = DATA_DIR):
        return cls((data_dir / "fixtures" / "office-v1.json").read_bytes())

    def calendar_search(self, start: str, end: str) -> dict:
        first, last = _window(start, end)
        matches = [
            meeting for meeting, a, b in self._meetings
            if meeting["person"] == "self" and a < last and b > first
        ]
        return {"items": [_fields(row, CALENDAR_FIELDS) for row in sorted(matches, key=lambda row: row["start"])]}

    def calendar_detail(self, event_id: str) -> dict:
        for meeting, _, _ in self._meetings:
            if meeting["event_id"] == event_id and meeting["person"] == "self":
                return _fields(meeting, (*CALENDAR_FIELDS, "location"))
        raise NotFound

    def _busy(self, people: tuple[str, ...] | list[str], start: datetime, end: datetime):
        # 先裁剪到查询范围，排除碰到边界但没有重叠的会议。
        return _merge([
            (max(a, start), min(b, end)) for meeting, a, b in self._meetings
            if meeting["person"] in people and a < end and b > start
        ])

    def calendar_freebusy(self, person: str, start: str, end: str) -> dict:
        first, last = _window(start, end)
        return {"items": [_period(a, b) for a, b in self._busy((person,), first, last)]}

    def calendar_find_slot(self, people: list[str], start: str, end: str, duration_min: int) -> dict:
        first, last = _window(start, end)
        if duration_min > (last - first) // timedelta(minutes=1):
            return {"items": []}
        duration = timedelta(minutes=duration_min)
        slots = []
        cursor = first
        # 补一个空的末端忙段，统一处理最后一个空档。
        for busy_start, busy_end in [*self._busy(people, first, last), (last, last)]:
            if busy_start - cursor >= duration:
                slots.append(_period(cursor, cursor + duration))
            cursor = busy_end
        return {"items": slots}

    def document_search(self, keyword: str, status: str | None = None, kind: str | None = None) -> dict:
        tokens = keyword.split()
        matches = []
        for row in self._documents.values():
            if (status is not None and row["status"] != status) or (kind is not None and row["kind"] != kind):
                continue
            title = row["title"]
            normalized = WEEK_NUMBER.sub("", title)
            if all(token in title or token in normalized for token in tokens):
                matches.append(row)
        # 两次稳定排序保证降序日期之内仍按 ID 升序。
        matches.sort(key=lambda row: row["doc_id"])
        matches.sort(key=lambda row: row["date"], reverse=True)
        return {"items": [_fields(row, DOC_FIELDS) for row in matches]}

    def _document(self, doc_id: str) -> dict:
        if doc_id not in self._documents:
            raise NotFound
        return self._documents[doc_id]

    def document_metadata(self, doc_id: str) -> dict:
        return _fields(self._document(doc_id), DOC_META_FIELDS)

    def document_read(self, doc_id: str) -> dict:
        row = self._document(doc_id)
        return {**_fields(row, DOC_META_FIELDS), "body": dict(row["body"])}

    def document_compare(self, older_id: str, newer_id: str) -> dict:
        older, newer = self._document(older_id), self._document(newer_id)
        if (
            older["kind"] != "weekly" or newer["kind"] != "weekly"
            or older["project"] != newer["project"] or older["date"] >= newer["date"]
        ):
            raise InvalidArgument
        return {
            "older_id": older_id, "newer_id": newer_id,
            **{field: {"before": older["body"][field], "after": newer["body"][field]}
               for field in COMPARE_FIELDS},
        }
