"""仅访问本机 Ollama，无真实工具，逐会话存档。"""
from pathlib import Path
from hashlib import sha256
from itertools import product
import http.client
import json
import random
import secrets
import shutil
import subprocess
import sys
import time

from agentlinkability.complex_v2 import registry
from agentlinkability.complex_search import search_registry
from agentlinkability.environments import COMPLEX_PROMPT
from agentlinkability.registry import tool_definitions

BASE = Path("runs/controlled")
MODEL = "qwen3.5:4b"
DIGEST = "d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04"


def write(path, obj):
    # 新建文件，意外中断时保留已完成场次。
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, ensure_ascii=False)


def append(path, obj):
    with path.open("a", encoding="utf8") as f:
        print(json.dumps(obj, ensure_ascii=False), file=f)


def local():
    return http.client.HTTPConnection("127.0.0.1", 11434, timeout=150)


def chat(payload):
    # 只拼接公开答复和工具声明。仅保存耗时与用量，不记录推理。
    c = local()
    start = time.monotonic()
    msg = dict(role="assistant", content="")
    try:
        c.request("POST", "/api/chat", json.dumps(payload, ensure_ascii=False).encode(),
                  {"Content-Type": "application/json"})
        resp = c.getresponse()
        if resp.status != 200:
            raise RuntimeError(resp.status)
        first = None
        for line in resp:
            item = json.loads(line)
            if "error" in item:
                raise RuntimeError("模型异常")
            part = item.get("message", {})
            if part.get("content") or part.get("tool_calls"):
                first = first or time.monotonic()-start
            msg["content"] += part.get("content") or ""
            if part.get("tool_calls"):
                msg.setdefault("tool_calls", []).extend(part["tool_calls"])
            if item.get("done"):
                return msg, dict(first=first, seconds=time.monotonic()-start, reason=item.get("done_reason"),
                                 prompt=item.get("prompt_eval_count"), generated=item.get("eval_count"))
        raise RuntimeError("流中断")
    finally:
        c.close()


def session(root, row, seed):
    reg = (search_registry if root.name == "gsearch01" else registry)(row["task"], row["version"])
    messages = [dict(role="system", content=COMPLEX_PROMPT+"仅允许使用所列模拟工具，禁止其他操作。"+
                     (("\n历史偏好摘要："+row["summary"]) if row["summary"] else "")),
                dict(role="user", content=row["request"])]
    args = dict(model=MODEL, tools=tool_definitions(reg.specs), stream=True, think=False, messages=messages,
                options=dict(seed=seed, temperature=.35, num_ctx=8192, num_predict=640, num_gpu=0))
    path = root/"private"/(row["sid"]+".jsonl")
    append(path, dict(inputs=args))
    events = []
    end = "limit"
    for turn in range(7):
        msg, timing = chat(args)
        append(path, dict(turn=turn, message=msg, timing=timing))
        messages.append(msg)
        if timing["reason"] != "stop":
            end = "truncated"
            break
        calls = msg.get("tool_calls") or []
        if not calls:
            end = "completed" if msg["content"].strip() else "empty"
            break
        if len(events)+len(calls) > 6:
            break
        for call in calls:
            fn = call["function"]
            name = fn["name"]
            result = reg.execute(name, json.dumps(fn["arguments"]))
            append(path, dict(function=fn, result=result))
            events.append(dict(sid=row["sid"], step=len(events)+1,
                               tool=name if name in reg.specs else "UNKNOWN", status=result["status"]))
            messages.append(dict(role="tool", tool_name=name, content=json.dumps(result, ensure_ascii=False)))
    return end, events


def main(batch):
    # 只允许本轮两个独立目录，不读取任何付费凭据。
    seed = {"v2pilot01": 712, "v2pilot02": 713, "gsearch01": 712}[batch]
    raw = (BASE/"screen01/matrix.json").read_bytes()
    if sha256(raw).hexdigest() != "875e15b2bfe872fe136a3a27a08d890b60cf31a615bebf70c7cbe8376213fd0b":
        raise ValueError("请求集已变化")
    source = json.loads(raw.decode("utf-8-sig"))["rows"]
    diagnostic = batch == "gsearch01"
    rng = random.Random(319 if diagnostic else 318+seed-712)
    rows = []
    for task in ("G" if diagnostic else "GH"):
        block = []
        for arm, version in product(["M0", "V", "C"], ["basic", "catalog"] if diagnostic else ["v1", "v2"]):
            r, = [r for r in source if (r["task"], r["arm"], r["repeat"]) == (task, arm, 1)]
            block.append(dict(task=task, version=version, arm=arm, summary=r["summary"], request=r["request"],
                              sid=secrets.token_hex(16)))
        if len({r["request"] for r in block}) != 1:
            raise ValueError("请求不一致")
        rng.shuffle(block)
        rows.extend(block)
    root = BASE/batch
    root.mkdir()
    for name in ("private", "observer", "snapshot"):
        (root/name).mkdir()
    for file in [Path(__file__), Path(__file__).with_name("SEARCH.md"), Path(__file__).with_name("PLAN.md"), Path("data/fixtures/complex-v1.json"),
                 Path("experiments/pilot_02b/evaluation_rules.md"), Path("tests/test_complex_v2.py"),
                 *Path("src/agentlinkability").glob("*.py")]:
        shutil.copyfile(file, root/"snapshot"/file.name)
    write(root/"private/plan.json", rows)
    write(root/"env.json", dict(python=sys.version, command=sys.argv, seed=seed, digest=DIGEST,
                                head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()))
    events = []
    for i, row in enumerate(rows, 1):
        c = local()
        try:
            c.request("GET", "/api/tags")
            if not any(m["name"] == MODEL and m["digest"] == DIGEST for m in json.load(c.getresponse())["models"]):
                raise RuntimeError("本机模型版本不一致")
        finally:
            c.close()
        start = time.time()
        append(root/"run.log", dict(start=start, number=i, sid=row["sid"]))
        end, seq = session(root, row, seed)
        events.extend(seq)
        append(root/"run.log", dict(number=i, end=end, calls=len(seq), seconds=time.time()-start))
    # 随机编号排序，观察者区不携带条件、执行顺序和空会话标签。
    for sid in sorted(r["sid"] for r in rows):
        append(root/"observer/sessions.jsonl", dict(sid=sid))
    (root/"observer/events.jsonl").touch()
    for e in sorted(events, key=lambda x: (x["sid"], x["step"])):
        append(root/"observer/events.jsonl", e)
    write(root/"complete.json", {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
                                 for p in root.rglob("*") if p.is_file()})
    print(batch, len(rows), len(events))


if __name__ == "__main__":
    main(sys.argv[1])
