"""单一设定的半合成同源验证。执行器只获得公共任务与当场对话。"""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from dataclasses import asdict
from pathlib import Path
from hashlib import sha256
from random import Random
from uuid import uuid4
import json
import shutil
import sys
import time
import numpy as np

# 复用已核验的网关配置与工具，禁止继承 Core01 的输出路径或旧批次标签。
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"core01"))
from collect import config, Recorder, run_session, OpenAICompatibleProvider, StudyRequest, StudyInputs
from collect import plan_one, write, check, TASKS

ROOT = Path("runs/controlled/core03")
P = ROOT/"private"
QUESTIONS = dict(
    E="想买一款日常通勤用的无线耳机，最多花400元。请确定一款主选，告诉我价格、单耳重量、保修期以及适合通勤的理由。",
    F="一人周末从南京出发去杭州两天一夜，预算1500元。安排往返交通、住宿和每天的主要行程，估算含门票、餐饮和市内交通的总费用。",
    G="请在模拟论文库选三篇2024至2026年关于智能体隐私泄露的合成论文。列出各篇标题、年份、研究问题和实际采用的方法，注明材料是模拟的。",
    H="我们是五人团队，每月总预算200元，需要文件共享和版本管理。请推荐一个云存储方案，说明全队月费、版本保留天数、一项使用限制和推荐理由。")
# 复用上一轮公共开场，不在系统消息写入个体信息。
from sim import people
from session import play
from types import SimpleNamespace

def design():
    rows=[dict(user=i,group=i//12,task=t,**p) for i,p in enumerate(people()) for t in TASKS]
    Random(42).shuffle(rows)
    return [dict(**r,seed=33000+k) for k,r in enumerate(rows)]

def plan(row):
    req=StudyRequest("internal","hidden","shared",row["task"],QUESTIONS[row["task"]])
    return plan_one(StudyInputs({"shared":""},{"internal":req},{},tuple(TASKS)), "internal","M0")

def collect(settings,r):
    # 逐场独占写入，保留每轮的生成判定、对话和执行结果。
    data=play(settings,r,Recorder(),plan(r).messages())
    write(P/(r["sid"]+".json"),data)
    return SimpleNamespace(**data["result"])

def execute():
    settings,meta = config()
    check(ROOT.resolve()==Path.cwd().resolve()/ROOT,"路径异常")
    rows = design()
    pins = ROOT/"pins.json"
    log = ROOT/"run.log"
    if not pins.exists():
        P.mkdir()
        snap = ROOT/"snapshot"
        snap.mkdir()
        for f in [*Path(__file__).parent.glob("*.py"),*Path(__file__).parent.glob("*.md"),
                  *Path("src/agentlinkability").glob("*.py"),Path("data/fixtures/complex-v1.json"),
                  Path("experiments/core01/collect.py"),Path("experiments/core01/analyze.py")]:
            shutil.copyfile(f,snap/f.name)
        write(P/"plan.json",[dict(**r,sid=uuid4().hex) for r in rows])
        write(ROOT/"env.json",dict(meta=meta,python=sys.version,numpy=np.__version__,base="f39008d",
             questions=QUESTIONS,cap=1800000))
        write(pins,{p.as_posix():sha256(p.read_bytes()).hexdigest() for p in [
             *snap.iterdir(),P/"plan.json",ROOT/"env.json",ROOT/"history.json",ROOT/"counts.npy"]})
    # 续跑前验证执行代码和冻结副本一致。
    for src in [*Path(__file__).parent.glob('*.py'),*Path('src/agentlinkability').glob('*.py'),Path('experiments/core01/collect.py')]:
        check(src.read_bytes()==(ROOT/'snapshot'/src.name).read_bytes(),'代码变化')
    for name,h in json.loads(pins.read_bytes()).items():
        check(sha256(Path(name).read_bytes()).hexdigest()==h,"输入变化")
    check(meta==json.loads((ROOT/"env.json").read_bytes())["meta"],"模型变化")
    saved = json.loads((P/"plan.json").read_bytes())
    check([{k:v for k,v in r.items() if k!="sid"} for r in saved]==rows,"计划变化")
    # 只允许续跑从未发出的会话。任何缺失结束标志的请求需人工查账。
    lines = list(map(json.loads,log.read_bytes().splitlines())) if log.exists() else []
    sent = [r["start"] for r in lines if "start" in r]
    ends = [r for r in lines if "end" in r]
    check(sent==[r["sid"] for r in saved[:len(sent)]] and len(sent)==len(set(sent))==len(ends)
          and set(sent)=={r["end"] for r in ends},"可能有在途请求")
    used = 0
    for end in ends:
        result = json.loads((P/(end["end"]+".json")).read_bytes())["result"]
        check(result["sid"]==end["end"] and result["failure_code"] in ("","CALL_LIMIT","MODEL_TIMEOUT","MODEL_CONNECTION","MODEL_LENGTH","DECISION_LIMIT"),"先查错误")
        used += sum(u["total_tokens"] for u in result["usage"])
    check(not ends or used==ends[-1]["tokens"],"用量不符")
    count = done = len(sent)
    check(count<96 and used<1800000,"批次已结束")
    pending = {}
    stop = False
    with log.open("a",encoding="utf8") as f, ThreadPoolExecutor(3) as pool:
        def note(**kw):
            print(json.dumps(dict(time=time.time(),**kw)),file=f,flush=True)
        while pending or (not stop and count<96):
            while count<96 and len(pending)<(1 if done==len(sent) else 3) and not stop:
                r = saved[count]
                note(start=r["sid"])
                pending[pool.submit(collect,settings,r)] = r
                count += 1
            for fut in wait(pending,return_when=FIRST_COMPLETED).done:
                r = pending.pop(fut)
                res = fut.result()
                used += sum((u or {}).get("total_tokens",0) for u in res.usage)
                done += 1
                stop |= used>=1800000 or (res.run_status=="failed" and res.failure_code not in ("MODEL_CONNECTION","MODEL_TIMEOUT")) or sum(1 for line in log.read_text().splitlines() if json.loads(line).get("status")=="failed")>=4 or any(not u or "total_tokens" not in u for u in res.usage)
                note(end=r["sid"],done=done,tokens=used,status=res.run_status,failure=res.failure_code,stop=stop)
    print("saved",done,used)


if __name__=="__main__":
    if sys.argv[1:]==["--live"]:
        execute()
    else:
        print(len(design()),config()[1]["model"])


