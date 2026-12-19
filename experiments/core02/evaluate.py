"""Core02 单一冻结评分。原始文字与工具参数不进入评分函数。"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from core import P, ROOT, design, plan, TASKS, Recorder, check, write
from analyze import features, area, null, PAIRS, as_lines, read
from check import rank


def store(path, data):
    # 首次写入，后续运行只比较，不覆盖已归档结果。
    if not path.exists():
        with path.open("xb") as f:
            f.write(data)
    check(path.read_bytes()==data,"文件变化")


def replay():
    for name,h in read(ROOT/"pins.json").items():
        check(sha256(Path(name).read_bytes()).hexdigest()==h,"快照异常")
    rows = read(P/"plan.json")
    ids = {r["sid"] for r in rows}
    check([{k:v for k,v in r.items() if k!="sid"} for r in rows]==design(),"设计变化")
    logs = list(map(json.loads,(ROOT/"run.log").read_bytes().splitlines()))
    check(len(ids)==96 and all(Counter(r[k] for r in logs if k in r)==Counter(ids)
                               for k in ("start","end")), "批次不完整")
    ends = {r["end"]:r for r in logs if "end" in r}
    usage, tasks = Counter(), {t:Counter() for t in TASKS}
    mapping, events = {}, {}
    for r in rows:
        sid, t = r["sid"],r["task"]
        data = read(P/(sid+".json"))
        res = data["result"]
        seq = res["events"]
        check(res["sid"]==sid and ends[sid]["status"]==res["run_status"] and
              len(seq)==len(data["tools"])<=10, "会话错配")
        reg = Recorder()
        for step,(entry,e) in enumerate(zip(data["tools"],seq),1):
            name = entry["name"]
            response = reg.execute(name,entry["arguments"])
            check(entry["result"]==response and e==dict(sid=sid,step=step,
                   tool=name if name in reg.specs else "UNKNOWN",status=response["status"]), "重放失败")
        for u in res["usage"]:
            usage.update(u)
        mapping[t,r["user"]] = sid
        events[sid] = seq
        tasks[t].update([res["run_status"]])
        tasks[t].update(calls=len(seq),errors=sum(e["status"]!="ok" for e in seq),
                        zero=int(not seq),single=int(len(seq)==1),cap=int(len(seq)==10),retries=res["model_retries"])
    check(usage["total_tokens"]==logs[-1]["tokens"] and len(mapping)==96, "数量不符")
    obs = ROOT/"observer"
    obs.mkdir(exist_ok=True)
    store(obs/"sessions.jsonl",as_lines(dict(sid=s) for s in sorted(ids)))
    store(obs/"events.jsonl",as_lines(e for s in sorted(ids) for e in events[s]))
    check({p.name for p in obs.iterdir()}=={"events.jsonl","sessions.jsonl"}, "观察区异常")
    # 重新从观察者文件提取，再由评测方按隐私映射排列。特征函数不接收任何标签。
    seqs = {s:[] for s in ids}
    for e in map(json.loads,(obs/"events.jsonl").read_bytes().splitlines()):
        seqs[e["sid"]].append(e)
    vectors = {s:features(v)[:7] for s,v in seqs.items()}
    x = np.array([[vectors[mapping[t,i]] for i in range(24)] for t in TASKS])
    return x,dict(tasks=tasks,usage=usage,seconds=logs[-1]["time"]-logs[0]["time"])


def estimate(x):
    # 层内置换保留任务结构和组别；同一次重采样用于六组任务。
    groups = np.arange(24)//12
    same = np.equal.outer(groups,groups)
    mask = same & ~np.eye(24,dtype=bool)
    rng = np.random.default_rng(301)
    perm = (rng.random((4999,4,2,12)).argsort(3)+np.arange(2)[None,None,:,None]*12).reshape(4999,4,24)
    w = np.random.default_rng(302).multinomial(12,np.full(12,1/12),size=(3000,2)).reshape(3000,24)
    scores, boot, random, observed = [], [], [], []
    for i,j in PAIRS:
        s = np.round(-abs(x[i,:,None]-x[j,None,:]).mean(-1),12)
        scores.append(s)
        value = float(area(s,mask,np.ones((1,24)))[0])
        observed.append(value)
        boot.append(area(s,mask,w))
        random.append(null(s,mask,perm[:,i],perm[:,j]))
        # 独立排序算法复核每个任务对及首次置换、首次带权抽样。
        check(abs(value-rank(s,same))<1e-12 and abs(boot[-1][0]-rank(s,same,w[0]))<1e-12
              and abs(random[-1][0]-rank(s[perm[0,i]][:,perm[0,j]],same))<1e-12,"统计复算失败")
    macro = float(np.mean(observed))
    draws = np.mean(boot,0)
    shuffled = np.mean(random,0)
    ci = np.quantile(draws,[.025,.975]).tolist()
    p = float((1+np.sum(shuffled>=macro-1e-12))/5000)
    result = dict(macro=macro,ci=ci,p=p,null_mean=float(shuffled.mean()),
                  positive=144,negative=int(mask.sum())*6,
                  pairs={TASKS[i]+TASKS[j]:v for (i,j),v in zip(PAIRS,observed)},
                  signal=bool(macro>.5 and p<.05 and ci[0]>.5))
    return result,dict(scores=scores,features=x,perm=perm,weights=w,boot=boot,null=random)


def main():
    x,info = replay()
    result,arrays = estimate(x)
    profiles = [r for r in design() if r["task"]=="E"]
    check(all(len({plan(r).messages()[1]["content"] for r in design() if r["task"]==t})==1 for t in TASKS),
          "当前请求不一致")
    dup = sum(a["summary"]==b["summary"] for a in profiles for b in profiles
              if a["group"]==b["group"] and a["user"]!=b["user"])
    result.update(info,distinct=len(set(p["summary"] for p in profiles)),same_input_negatives=dup*6)
    out = ROOT/"analysis"
    out.mkdir(exist_ok=True)
    path = out/"arrays.npz"
    if not path.exists():
        np.savez_compressed(path,**arrays)
    with np.load(path) as saved:
        for k,v in arrays.items():
            np.testing.assert_array_equal(saved[k],v)
    store(out/"report.json",json.dumps(result,indent=2).encode())
    print(json.dumps(result))


if __name__=="__main__":
    main()
