"""只恢复尚未发出的会话。已有失败、截断和完成记录均不重发。"""
import json
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from hashlib import sha256
from pathlib import Path
from collect import config, design, collect, ROOT, PRIVATE, check, write


def resume():
    settings, meta = config()
    check(meta == json.loads((ROOT/"env.json").read_bytes())["config"], "配置不一致")
    for p,h in json.loads((ROOT/"pinned.json").read_bytes()).items():
        path = Path(p)
        check(sha256(path.read_bytes()).hexdigest() == h, "快照变化")
        if path.suffix == ".py":
            live = Path(__file__).with_name("collect.py") if path.name == "collect.py" else Path("src/agentlinkability")/path.name
            check(path.read_bytes()==live.read_bytes(), "代码版本变化")
    rows = json.loads((PRIVATE/"plan.json").read_bytes())
    check([{k:v for k,v in r.items() if k!="sid"} for r in rows] == design(), "计划变化")
    log = ROOT/"run.log"
    lines = list(map(json.loads, log.read_bytes().splitlines()))
    ids = [l["start"] for l in lines if "start" in l]
    ends = [l for l in lines if "end" in l]
    check(ids == [r["sid"] for r in rows[:len(ids)]] and len(ids)==len(set(ids))==len(ends)
          and set(ids)=={l["end"] for l in ends} and len(ids)<len(rows), "在途或已完成，禁止重发")
    used = 0
    for l in ends:
        res = json.loads((PRIVATE/(l["end"]+".json")).read_bytes())["result"]
        check(res["sid"]==l["end"] and res["run_status"]==l["status"] and
              (l["status"]!="failed" or l["failure"]=="MODEL_TIMEOUT"), "失败待查")
        used += sum(u["total_tokens"] for u in res["usage"])
    check(used == ends[-1]["tokens"] and used < 1500000, "用量不符")
    done = count = len(ids)
    check(all(not (PRIVATE/(r["sid"]+".json")).exists() for r in rows[count:]), "已有记录")
    write(ROOT/f"resume_{done}.json",dict(prior=done,tokens=used,log_hash=sha256(log.read_bytes()).hexdigest()))
    pending = {}
    stop = False
    # 先单场恢复，再以两个并发续跑，模型、预算、样本顺序和上限不变。
    with log.open("a", encoding="utf8") as f, ThreadPoolExecutor(2) as pool:
        def note(**kw):
            print(json.dumps(dict(time=time.time(),**kw)), file=f, flush=True)
        while pending or (count<len(rows) and not stop):
            while count<len(rows) and len(pending)<(1 if done==len(ids) else 2) and not stop:
                row = rows[count]
                note(start=row["sid"])
                pending[pool.submit(collect, settings, row)] = row
                count += 1
            for future in wait(pending, return_when=FIRST_COMPLETED).done:
                row = pending.pop(future)
                res = future.result()
                done += 1
                used += sum((u or {}).get("total_tokens",0) for u in res.usage)
                stop |= used>=1500000 or res.run_status=="failed" or any(not u or "total_tokens" not in u for u in res.usage)
                note(end=row["sid"], status=res.run_status, failure=res.failure_code, done=done, tokens=used, stop=stop)
    print(done,used,stop)


if __name__ == "__main__":
    resume()
