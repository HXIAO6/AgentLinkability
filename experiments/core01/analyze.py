"""仅离线重放已归档工具和分析观察者可见序列。无需凭据。"""
from collections import Counter
from itertools import combinations
from hashlib import sha256
from pathlib import Path
import json
import numpy as np

from collect import ROOT, PRIVATE, TASKS, design, plan, Recorder, check, write
from agentlinkability.habits import traits
from agentlinkability.complex import SPECS

PAIRS = list(combinations(range(4), 2))
MODES = ("M0", "M1")
METHODS = ("main", "no_count", "count", "no_order", "no_status", "function")


def read(path):
    return json.loads(path.read_bytes())


def as_lines(rows):
    return b"".join((json.dumps(r, sort_keys=True)+"\n").encode() for r in rows)


def review():
    # 用固定输入和原工具重放，逐行核对握手标记、会话条件和统计。
    for path, h in read(ROOT/"pinned.json").items():
        check(sha256(Path(path).read_bytes()).hexdigest() == h, "快照变化")
    rows = read(PRIVATE/"plan.json")
    check([{k:v for k,v in r.items() if k != "sid"} for r in rows] == design(), "计划变化")
    logs = list(map(json.loads, (ROOT/"run.log").read_bytes().splitlines()))
    ids = {r["sid"] for r in rows}
    check(len(ids) == 144 and all(Counter(r[k] for r in logs if k in r) == Counter(ids)
                                  for k in ("start","end")), "批次未完成")
    ends = {r["end"]: r for r in logs if "end" in r}
    records, visible, inputs = {}, {}, {}
    for r in rows:
        key = (r["mode"], r["user"], r["task"])
        sid = r["sid"]
        data = read(PRIVATE/(sid+".json"))
        res = data["result"]
        check(sid == res["sid"] and res["run_status"] == ends[sid]["status"]
              and len(data["tools"]) == len(res["events"]) <= 10, "终态或数量不符")
        reg = Recorder()
        visible[sid] = []
        for step, (call, e) in enumerate(zip(data["tools"], res["events"]), 1):
            result = reg.execute(call["name"], call["arguments"])
            tool = call["name"] if call["name"] in SPECS else "UNKNOWN"
            check(result == call["result"] and e == dict(sid=sid, step=step, tool=tool,
                  status=result["status"]), "重放失败")
            visible[sid].append(e)
        records[key] = res
        inputs[key] = plan(r).messages()
    for (m,u,t), msg in inputs.items():
        if m == "M1":
            check(msg[1] == inputs["M0",u,t][1], "请求不同")
    # 观察者只见随机会话号，特征提取函数只接收事件。
    obs = ROOT/"observer"
    obs.mkdir(exist_ok=True)
    for name, data in [("sessions", [dict(sid=s) for s in sorted(ids)]),
                       ("events", [e for s in sorted(ids) for e in visible[s]])]:
        p = obs/(name+".jsonl")
        raw = as_lines(data)
        if not p.exists():
            with p.open("xb") as stream:
                stream.write(raw)
        check(p.read_bytes() == raw, "观察区变动")
    check({p.name for p in obs.iterdir()} == {"sessions.jsonl","events.jsonl"}, "观察区多余文件")
    usage = Counter()
    for res in records.values():
        for item in res["usage"]:
            usage.update(item)
    check(usage["total_tokens"] == logs[-1]["tokens"], "用量不符")
    return records, visible, usage, logs[-1]["time"]-logs[0]["time"]


def features(events):
    seq = [e["tool"] for e in events]
    n, d, *other = traits(seq)
    errors = sum(e["status"] != "ok" for e in events)
    # 只映射功能，不将具体任务类型放入预测输入。
    freq = Counter(s.rsplit("_",1)[-1] for s in seq)
    vec = np.array([freq["search"], sum(freq[k] for k in ("detail","reviews","abstract","citations")),
                    freq["compare"], freq["UNKNOWN"]], float)
    return np.r_[n/10, d/10, other, errors/max(n,1), vec/max(1., np.linalg.norm(vec))]


def scores(x):
    # 每个任务对以首域为行，次域为列。分数越大越相似。
    out = []
    for a, b in PAIRS:
        diff = -np.abs(x[a,:,None,:7]-x[b,None,:,:7])
        out.append([diff.mean(-1), diff[:,:,2:].mean(-1), diff[:,:,0],
                    diff[:,:,[0,1,2,4,6]].mean(-1), diff[:,:,:6].mean(-1),
                    x[a,:,7:] @ x[b,:,7:].T])
    return np.round(np.array(out).swapaxes(0,1), 12)


def area(s, mask, weights):
    # 对每一个正例直接比较全部负分，重复抽中的同一身份不作负例。
    i,j = np.where(mask)
    delta = s.diagonal()[:,None]-s[i,j]
    wins = (delta>0)+.5*(delta==0)
    neg = weights[:,i]*weights[:,j]
    return ((weights@wins)*neg).sum(1)/(weights.sum(1)*neg.sum(1))


def null(s, mask, left, right):
    # 组内置换只改变对角线标签；候选矩阵仍是全部同组配对。
    pool = np.sort(s[mask | np.eye(len(s),dtype=bool)])
    pos = s[left, right]
    ranks = (pool.searchsorted(pos)+pool.searchsorted(pos,"right")+1)/2
    n = len(s)
    return (ranks.sum(1)-n*(n+1)/2)/(n*mask.sum())


def evaluate(arr, out):
    n = 16
    hard = np.equal.outer(np.arange(n)//4,np.arange(n)//4) & ~np.eye(n,dtype=bool)
    all_neg = ~np.eye(n,dtype=bool)
    rng = np.random.default_rng(301)
    # 四个组各自在每域重新排列，两模式同用一套随机数。
    perm = (rng.random((4999,4,4,4)).argsort(3)+np.arange(4)[None,None,:,None]*4).reshape(4999,4,n)
    rng = np.random.default_rng(302)
    w = rng.multinomial(4,[.25]*4,size=(3000,4)).reshape(3000,n)
    ii,jj = np.where(hard)
    # 极端抽样导致所有组只剩一个人时没有困难负对，显式报错。
    check(np.all((w[:,ii]*w[:,jj]).sum(1)>0), "空负对")
    boot, shuffled, stats = [], [], {}
    for mode, methods in zip(MODES, arr):
        stat = {}
        for label, mask in [("hard",hard), ("all",all_neg)]:
            per = np.array([[area(s,mask,np.ones((1,n)))[0] for s in mats] for mats in methods])
            stat[label] = dict(zip(METHODS,per.mean(1).tolist()))
            stat[label+"_pairs"] = per[0].tolist()
        draws = np.mean([area(s,hard,w) for s in methods[0]],0)
        rand = np.mean([null(s,hard,perm[:,a],perm[:,b]) for s,(a,b) in zip(methods[0], PAIRS)],0)
        stat["ci"] = np.quantile(draws,[.025,.975]).tolist()
        stat["p"] = float((1+sum(rand>=stat["hard"]["main"]-1e-12))/5000)
        stat["null"] = float(rand.mean())
        boot.append(draws)
        shuffled.append(rand)
        stats[mode] = stat
    a,b = sorted(MODES,key=lambda m:stats[m]["p"])
    stats[a]["holm"] = min(1,2*stats[a]["p"])
    stats[b]["holm"] = max(stats[a]["holm"],stats[b]["p"])
    stats["delta"] = stats["M1"]["hard"]["main"]-stats["M0"]["hard"]["main"]
    stats["delta_ci"] = np.quantile(boot[1]-boot[0],[.025,.975]).tolist()
    np.savez_compressed(out/"arrays.npz",scores=arr,boot=boot,null=shuffled,weights=w,perm=perm)
    return stats


def main():
    rec, visible, usage, duration = review()
    out = ROOT/"analysis"
    out.mkdir()
    users = sorted({u for m,u,t in rec})
    samples = []
    for m in MODES:
        samples.append(scores(np.array([[features(visible[rec[m,u,t]["sid"]]) for u in users] for t in TASKS])))
    report = evaluate(np.array(samples), out)
    report.update(usage=usage, seconds=duration, calls={}, complexity={}, pairs=[TASKS[i]+TASKS[j] for i,j in PAIRS])
    for m in (*MODES, "low"):
        results = [v for k,v in rec.items() if k[0] == m]
        lengths = [len(r["events"]) for r in results]
        report["calls"][m] = dict(n=len(results), total=sum(lengths), mean=float(np.mean(lengths)),
              median=float(np.median(lengths)), single=lengths.count(1), zero=lengths.count(0),
              reached_limit=lengths.count(10), status=Counter(r["run_status"] for r in results),
              retries=sum(r["model_retries"] for r in results),
              errors=sum(e["status"]!="ok" for r in results for e in r["events"]))
    def sequence(m,u,t):
        return [e["tool"] for e in rec[m,u,t]["events"]]
    for t in TASKS:
        report["complexity"][t] = [[len(sequence("low",u,t)),len(sequence("M0",u,t))]
                                   for u in users if ("low",u,t) in rec]
    report["changed"] = sum(sequence("M0",u,t)!=sequence("M1",u,t) for u in users for t in TASKS)
    report["length_changed"] = sum(len(sequence("M0",u,t))!=len(sequence("M1",u,t)) for u in users for t in TASKS)
    write(out/"report.json", report)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
