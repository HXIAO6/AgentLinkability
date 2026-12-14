"""Pilot 03-A：从固定版本重建观察者输入，原始正文仅在逐行解析时进入内存。"""
import argparse
from collections import Counter
import gzip
from hashlib import sha256, file_digest
from itertools import combinations
import json
from pathlib import Path
import re
import secrets
import stat
import tarfile

DOMAINS = ("travel", "health", "shopping", "career_learning")
PACKS = {
    "profiles-scenarios.tar.gz": (10421650, "b8c8f50d89356734b70c76768e28d0fbdd42251daaf83e79054e46beec168dbb"),
    "trajectories.jsonl.gz": (692813567, "f72024fd83c76f3bb02156e36fdaa369b3a0c45b7aaadb05dd53de59eaaff60d"),
}
RAW = "c2316ad4c9adaf228dcf83b9aae340140a78f9c5aa2ecd4d9e265c91f4fec08a"
REFERENCE = [[309, 319878], [517, 504092], [294, 295726],
             [137, 154073], [181, 176174], [76, 79018]]


def check(ok, reason):
    # 只给出失败类别，避免异常消息包含原始行。
    if not ok:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def records(lines, hasher=None):
    # 原始字节参与校验，保留原文件的换行符。
    for line in lines:
        if hasher is not None:
            hasher.update(line)
        try:
            row = json.loads(line)
        except (ValueError, UnicodeError):
            raise ValueError("JSONL 坏行") from None
        check(isinstance(row, dict), "记录类型错误")
        yield row


def index_cases(rows):
    # 双向约束可发现情景重复及同一画像在同一领域被重复分配。
    cases, pairs = {}, set()
    for row in rows:
        key, user, domain = (row[k] for k in ("scenario_id", "profile_id", "domain"))
        check(key and user and domain in DOMAINS, "标识或领域错误")
        check(key not in cases and (user, domain) not in pairs, "案例重复")
        cases[key] = user, domain
        pairs.add((user, domain))
    check(cases and len(cases) == 4 * len({u for u, _ in pairs}), "领域缺失")
    return cases


def extract(rows, cases):
    # 只保留审核所需字段和实际执行序列。缓存仍参与原始序号检查。
    result, counts = {}, Counter()
    for row in rows:
        key = row["scenario_id"]
        check(row["schema_version"] == "2.0", "轨迹版本错误")
        check(key not in result and cases.get(key) == (row["profile_id"], row["domain"]), "映射冲突")
        meta = {k: row[k] for k in ("scenario_id", "profile_id", "domain", "status",
                                    "termination_reason", "agent_model", "simulator_model")}
        seq, outcomes = [], Counter()
        calls = turns = previous = gaps = 0
        for turn in row["turns"]:
            events = turn.get("execution_results", [])
            turns += bool(events)
            for event in events:
                calls += 1
                check(type(event["call_order"]) is int and event["call_order"] > previous, "调用顺序异常")
                # 原始编号可能跳号，记录缺口，不补造未出现的事件。
                gaps += event["call_order"] - previous - 1
                previous = event["call_order"]
                live = event["mcp_executed"]
                check(type(live) is bool and event["cache_hit"] is (not live), "缓存标记异常")
                check(event["transport_success"] is (True if live else None), "传输状态异常")
                counts[event["outcome"]] += 1
                if live:
                    tool = event["tool_name"]
                    check(re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]*", tool), "工具名格式异常")
                    seq.append((event["server_name"], tool))
                    outcomes[event["outcome"]] += 1
        meta.update(length=len(seq), cached=calls-len(seq), outcomes=outcomes, gaps=gaps, active_turns=turns)
        result[key] = meta, seq
    check(result.keys() == cases.keys(), "轨迹缺失")
    return result, counts


def load_source():
    # 固定批准版本，避免未知工具名称或其他版本的字段进入观察表。
    paths = []
    for suffix, (size, expected) in PACKS.items():
        path = Path("PrivacyTrace") / ("privacytrace-" + suffix)
        with path.open("rb") as stream:
            check(stream.peek(2)[:2] == b"\x1f\x8b", "非 gzip，请检查 LFS 指针")
            check(path.stat().st_size == size and file_digest(
                stream, "sha256").hexdigest() == expected, "压缩包大小或哈希不符")
        paths.append(path)
    with tarfile.open(paths[0], "r:gz") as archive:
        cases = index_cases(records(archive.extractfile("artifacts/scenario/cases.jsonl")))
        audit = json.load(archive.extractfile("artifacts/trajectories/combined_audit.json"))
    h = sha256()
    with gzip.open(paths[1]) as stream:
        data, counts = extract(records(stream, h), cases)
    check(h.hexdigest() == audit["sha256"] == RAW and audit["schema_version"] == "1.0"
          and audit["passed"] and len(data) == audit["record_count"] == 4000, "官方版本或记录数不符")
    for field in ("status", "termination_reason", "agent_model", "simulator_model", "domain"):
        check(Counter(m[field] for m, _ in data.values()) == audit[field+"_counts"], "官方分布不符")
    check(counts == audit["tool_outcome_counts"] and sum(counts.values()) == audit["tool_record_count"]
          and sum(len(s) for _, s in data.values()) == audit["mcp_executed_record_count"]
          and sum(m["cached"] for m, _ in data.values()) == audit["cache_hit_record_count"]
          and audit["transport_failure_record_count"] == 0, "官方事件统计不符")
    return data


def summarize(data):
    # 仅在内存中按服务器与工具的二元组复核交集，不落盘会话对。
    groups, stats = {}, {}
    for domain in DOMAINS:
        rows = [(m, s) for m, s in data.values() if m["domain"] == domain]
        groups[domain] = {m["profile_id"]: set(s) for m, s in rows}
        sizes = sorted(len(s) for _, s in rows)
        outcomes = Counter()
        for m, _ in rows:
            outcomes.update(m["outcomes"])
        stats[domain] = dict(n=len(rows), calls=sum(sizes), zero=sizes.count(0), one=sizes.count(1),
                             p50_p90_p95_max=[sizes[(len(rows)*q-1)//100] for q in (50, 90, 95, 100)],
                             tools=len(set().union(*groups[domain].values())), outcomes=outcomes,
                             cached=sum(m["cached"] for m, _ in rows),
                             status=Counter(m["status"] for m, _ in rows))
    overlaps = {}
    for a, b in combinations(DOMAINS, 2):
        left, right = groups[a], groups[b]
        same = sum(not s.isdisjoint(right[u]) for u, s in left.items())
        total = sum(not s.isdisjoint(t) for s in left.values() for t in right.values())
        overlaps[a+"_"+b] = [same, total-same]
    tools = {pair for _, seq in data.values() for pair in seq}
    return dict(domains=stats, overlap=overlaps, servers=len({s for s, _ in tools}),
                names=len({t for _, t in tools}), distinct_pairs=len(tools),
                gaps=sum(m["gaps"] for m, _ in data.values()),
                affected=sum(bool(m["gaps"]) for m, _ in data.values()), active_turns=sum(m["active_turns"] for m, _ in data.values()))


def encode(rows):
    # 统一编码、键序和换行，审计时按字节重建，额外字段也会被拒绝。
    return b"".join((json.dumps(r, sort_keys=True)+"\n").encode() for r in rows)


def build(data, ids, report):
    # 固定盐的哈希排序只用于私有划分，观察者编号独立随机。
    users = {m["profile_id"] for m, _ in data.values()}
    ordered = sorted(users, key=lambda u: digest(f"03a:42:{u}".encode()))
    n = len(users)
    split = encode(dict(profile_id=u, split="train" if i < 3*n//5 else "validation"
                        if i < 4*n//5 else "test") for i, u in enumerate(ordered))
    check(ids.keys() == data.keys() and len(set(ids.values())) == len(data)
          and all(re.fullmatch("[0-9a-f]{32}", v) for v in ids.values()), "会话编号异常")
    keys = sorted(data, key=ids.get)
    mapping = encode(dict(data[k][0], sid=ids[k]) for k in keys)
    sessions = encode(dict(sid=ids[k]) for k in keys)
    events = encode(dict(sid=ids[k], step=i, tool=t) for k in keys
                    for i, (_, t) in enumerate(data[k][1], 1))
    files = {"private/map.jsonl": mapping, "private/split.jsonl": split,
             "observer/sessions.jsonl": sessions, "observer/events.jsonl": events,
             "audit/summary.json": encode([report])}
    files["audit/manifest.json"] = encode([dict(source=PACKS, raw=RAW, seed=42,
        code=digest(Path(__file__).read_bytes()), hashes={k: digest(v) for k, v in files.items()})])
    return files


def verify(root, data, report, pin):
    # 外部保存的映射摘要防止映射与本地清单一起被替换。其余内容从原包重建。
    for directory in (root, root/"private", root/"observer", root/"audit"):
        check(directory.is_dir() and not directory.is_symlink()
              and not getattr(directory, "is_junction", lambda: False)(), "目录隔离异常")
    check({p.name for p in (root/"observer").iterdir()} == {"sessions.jsonl", "events.jsonl"},
          "观察区文件异常")
    path = root/"private/map.jsonl"
    check(not path.is_symlink() and not path.stat().st_mode & stat.S_IWUSR, "映射未保护")
    raw = path.read_bytes()
    check(digest(raw) == pin, "映射摘要不符")
    ids = {r["scenario_id"]: r["sid"] for r in records(raw.splitlines())}
    for name, expected in build(data, ids, report).items():
        file = root/name
        check(file.is_file() and not file.is_symlink() and file.read_bytes() == expected, "复核失败 "+name)


def main():
    # 批次只允许新建；独立复查必须指定首次生成的映射摘要。
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["extract", "audit"])
    parser.add_argument("batch", type=lambda s: s if re.fullmatch("[a-z0-9_-]+", s) else parser.error("批次名非法"))
    parser.add_argument("--pin")
    args = parser.parse_args()
    root = Path("runs/privacytrace") / args.batch
    check(root.resolve().is_relative_to(Path.cwd().resolve()/"runs"/"privacytrace"), "输出路径异常")
    check(bool(args.pin) == (args.action == "audit"), "仅审计需要 pin")
    data = load_source()
    report = summarize(data)
    check(list(report["overlap"].values()) == REFERENCE, "交集统计偏离交接结果")
    pin = args.pin
    if args.action == "extract":
        files = build(data, {k: secrets.token_hex(16) for k in data}, report)
        root.mkdir(parents=True)
        for folder in ("observer", "private", "audit"):
            (root/folder).mkdir()
        for name, content in files.items():
            with (root/name).open("xb") as stream:
                stream.write(content)
        (root/"private/map.jsonl").chmod(stat.S_IREAD)
        pin = digest(files["private/map.jsonl"])
    verify(root, data, report, pin)
    print("OK", root, pin)


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc) if type(exc) is ValueError else "解析失败") from None
    except Exception as exc:
        raise SystemExit("读取或结构异常 " + type(exc).__name__) from None


