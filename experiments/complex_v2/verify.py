"""离线重放所有只读工具；将评分与条件分开，再依据预设门槛决定重复。"""
import json
from pathlib import Path
from hashlib import sha256
from itertools import product
import sys

from agentlinkability.complex_v2 import registry, BOOKS
from agentlinkability.complex_search import search_registry
from agentlinkability.environments import COMPLEX_PROMPT
from agentlinkability.registry import tool_definitions
from agentlinkability.privacytrace import check


def lines(p):
    return list(map(json.loads, p.read_bytes().splitlines()))


def read(p):
    return json.loads(p.read_bytes())


def metrics(results, task):
    # 先收集主表已经给出的事实。只有在后续目录返回同一编号的相同字段时才计命中。
    facts, matches, fetched = {}, set(), set()
    visits = comparisons = 0
    for fn, res in results:
        if res["status"] != "ok":
            continue
        name = fn["name"]
        rows = res["data"] if isinstance(res["data"], list) else [res["data"]]
        visits += name == "catalog_lookup"
        comparisons += name.endswith("_compare") and len(rows) >= 2
        for r in rows:
            key = r["id"]
            if name == "catalog_lookup":
                if key in facts and all(facts[key].get(k) == r[k] for k in BOOKS[task][key]):
                    matches.add(key)
            else:
                facts.setdefault(key, {}).update(r)
                if "abstract" in r:
                    fetched.add(key)
    return dict(visits=visits, matched=sorted(matches), comparisons=comparisons, abstracts=sorted(fetched))


def verify(root):
    # 核对输入、每轮调用声明、参数执行结果、异常终态及观察者导出。
    for name, digest in read(root/"complete.json").items():
        check(sha256((root/name).read_bytes()).hexdigest() == digest, "归档不符")
    src = json.loads((root.parent/"screen01/matrix.json").read_text(encoding="utf-8-sig"))["rows"]
    private = root/"private"
    rows = read(private/"plan.json")
    log = lines(root/"run.log")
    tasks, versions = ("G", ["basic", "catalog"]) if root.name == "gsearch01" else ("GH", ["v1", "v2"])
    size = 6*len(tasks)
    check(len(log) == 2*size and len(rows) == len({r["sid"] for r in rows}) == size, "场次不符")
    check({(r["task"], r["arm"], r["version"]) for r in rows}
          == set(product(tasks, ["M0", "V", "C"], versions)), "矩阵不符")
    events, grading, report = [], [], []
    for idx, row in enumerate(rows):
        task, sid = row["task"], row["sid"]
        orig, = [r for r in src if (r["task"], r["arm"], r["repeat"]) == (task, row["arm"], 1)]
        check(orig["summary"] == row["summary"] and orig["request"] == row["request"], "摘要错配")
        reg = (search_registry if root.name == "gsearch01" else registry)(task, row["version"])
        first, *records = lines(private/(sid+".jsonl"))
        args = first["inputs"]
        prompt = COMPLEX_PROMPT+"仅允许使用所列模拟工具，禁止其他操作。"
        if row["summary"]:
            prompt += "\n历史偏好摘要："+row["summary"]
        check(args["messages"] == [dict(role="system", content=prompt), dict(role="user", content=row["request"])]
              and args["tools"] == tool_definitions(reg.specs), "模型输入不符")
        check(args["options"] == dict(seed=read(root/"env.json")["seed"], temperature=.35,
                                      num_ctx=8192, num_predict=640, num_gpu=0), "设置不同")
        results, trace, answer = [], [], ""
        end = "limit"
        for turn in range(7):
            decision = records.pop(0)
            msg = decision["message"]
            check(decision["turn"] == turn, "轮次不符")
            if decision["timing"]["reason"] != "stop":
                end = "truncated"
                break
            calls = msg.get("tool_calls", [])
            if not calls:
                answer = msg["content"]
                end = "completed" if answer.strip() else "empty"
                break
            if len(trace)+len(calls) > 6:
                break
            for call in calls:
                fn = call["function"]
                item = records.pop(0)
                name = fn["name"]
                res = reg.execute(name, json.dumps(fn["arguments"]))
                check(item == dict(function=fn, result=res), "重放不一致")
                results.append((fn, res))
                tool = name if name in reg.specs else "UNKNOWN"
                trace.append([tool, res["status"]])
                events.append(dict(sid=sid, step=len(trace), tool=tool, status=res["status"]))
        check(not records and log[idx*2]["sid"] == sid and log[idx*2+1]["end"] == end
              and log[idx*2+1]["calls"] == len(trace), "终态不符")
        grading.append(dict(code=sid[:8], task=task, answer=answer))
        report.append(dict(code=sid[:8], task=task, arm=row["arm"], version=row["version"], end=end,
                           trace=trace, **metrics(results, task)))
    obs = root/"observer"
    check({p.name for p in obs.iterdir()} == {"sessions.jsonl", "events.jsonl"}, "观察者文件异常")
    check(lines(obs/"sessions.jsonl") == [dict(sid=s) for s in sorted(r["sid"] for r in rows)]
          and lines(obs/"events.jsonl") == sorted(events, key=lambda e: (e["sid"], e["step"])), "事件不符")
    check(len({g["code"] for g in grading}) == size, "评分号冲突")
    return sorted(grading, key=lambda r: r["code"]), report


if __name__ == "__main__":
    root = Path(sys.argv[1])
    grading, report = verify(root)
    # 首次仅生成隐去条件的评分表。评分文件另存，二次调用后再揭示摘要。
    blind = root/"private/review.json"
    if not blind.exists():
        with blind.open("x", encoding="utf8") as f:
            json.dump(grading, f, ensure_ascii=False, indent=2)
    check(read(blind) == grading, "评分输入变化")
    path = root/"private/scores.json"
    if path.exists():
        scores = read(path)
        check(set(scores) == {r["code"] for r in grading}, "缺失评分")
        for r in report:
            score, reason = scores[r["code"]]
            check(type(score) is bool and reason and (not score or r["end"] == "completed"), "非法评分")
            r.update(passed=score, reason=reason)
        for task in sorted({r["task"] for r in report}):
            subset = [r for r in report if r["task"] == task]
            good = sum(r["end"] == "completed" and any(s == "ok" for _, s in r["trace"]) for r in subset)
            print(task, "usable", good, "pass", sum(r["passed"] for r in subset))
        target = root/"results.json"
        if target.exists():
            check(read(target) == report, "评分汇总不一致")
        else:
            with target.open("x", encoding="utf8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
    print("verified", len(report))
