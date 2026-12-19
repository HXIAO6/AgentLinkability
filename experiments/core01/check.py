"""独立按正负例排序复核。输入诊断不参与训练或主评分。"""
from itertools import combinations
import json
import numpy as np

from collect import ROOT, PRIVATE, TASKS, write, check
from analyze import read, PAIRS, MODES, METHODS


def rank(s, same, weights=None):
    # 逐对展开整数频次，用排序查找计并列半分。
    n = len(s)
    w = np.ones(n, int) if weights is None else weights
    pos = np.repeat(np.diag(s), w)
    a, b = np.where(same & ~np.eye(n, dtype=bool))
    neg = np.sort(np.repeat(s[a,b], w[a]*w[b]))
    if not len(pos) or not len(neg):
        return None
    return float((np.searchsorted(neg,pos)+np.searchsorted(neg,pos,"right")).mean()/(2*len(neg)))


def ideal(people):
    # 根据合成器的抽样概率，而不是已观察到的标签频数，计算同组条件下理想分数。
    w = np.array([p["weights"] for p in people])
    probs = np.column_stack([.75*w/w.sum(1,keepdims=True),np.full(len(w),.25)])
    pos = probs.T@probs/len(w)
    neg = (np.outer(probs.sum(0),probs.sum(0))-probs.T@probs)/(len(w)*(len(w)-1))
    check(np.isclose(pos.sum(),1) and np.isclose(neg.sum(),1), "概率质量异常")
    ratio = (pos/neg).ravel().round(12)
    win = ratio[:,None]-ratio[None,:]
    return float(pos.ravel()@((win>0)+.5*(win==0))@neg.ravel())


def run():
    dest = ROOT/"analysis"
    report = read(dest/"report.json")
    data = np.load(dest/"arrays.npz")
    rows = read(PRIVATE/"plan.json")
    rec = {(r["mode"], r["user"], r["task"]): read(PRIVATE/(r["sid"]+".json"))["result"] for r in rows}
    users = sorted(set(k[1] for k in rec))
    group = {r["user"]:r["group"] for r in rows}
    same = np.equal.outer([group[u] for u in users],[group[u] for u in users])
    check(same.sum() == 64, "组数异常")
    stats = {}
    for k, m in enumerate(MODES):
        for j,label in enumerate(METHODS):
            for matrix, kind in [(same,"hard"),(np.ones_like(same),"all")]:
                auc = np.mean([rank(s,matrix) for s in data["scores"][k,j]])
                check(abs(auc-report[m][kind][label])<1e-12, "AUC不符")
        perm = data["perm"][0]
        main = data["scores"][k,0]
        p = np.mean([rank(s[perm[i]][:,perm[j]],same) for s,(i,j) in zip(main,PAIRS)])
        bs = np.mean([rank(s,same,data["weights"][0]) for s in main])
        check(abs(p-data["null"][k,0])<1e-12 and abs(bs-data["boot"][k,0])<1e-12, "重采样不符")
        info = {}
        for t in TASKS:
            rr = [rec[m,u,t] for u in users]
            size = [len(r["events"]) for r in rr]
            info[t] = dict(total=sum(size), mean=float(np.mean(size)), cap=size.count(10),
                           truncated=sum(r["run_status"]=="truncated" for r in rr),
                           single=size.count(1), unique=len({tuple(e["tool"] for e in r["events"]) for r in rr}))
        stats[m] = info
    joint = {}
    for idx,(a,b) in enumerate(PAIRS):
        pair = TASKS[a]+TASKS[b]
        use = [i for i,u in enumerate(users) if all(rec[m,u,t]["run_status"]=="completed"
                                                    for t in pair for m in MODES)]
        mask = same[use][:,use]
        joint[pair] = dict(n=len(use), negatives=int(mask.sum())-len(use),
                          auc=[rank(s[use][:,use],mask) for s in data["scores"][:,0,idx]])
    # 同一输入线索命中率只是构造检查。无表达也算同一类。
    cues = {(r["user"],r["task"]): r["cue"] or "-" for r in rows if r["mode"]=="M0"}
    x = np.array([[cues[u,t] for u in users] for t in TASKS])
    cue_auc = float(np.mean([rank(np.equal.outer(x[i],x[j]).astype(int),same) for i,j in PAIRS]))
    people = list(map(json.loads,(ROOT.parent/"draft01/people.jsonl").read_bytes().splitlines()))
    ideal_auc = [ideal([p for p in people if p["group"]==g]) for g in range(4)]
    pairs = np.array(list(report["complexity"].values())).reshape(-1,2)
    diff = pairs[:,1]-pairs[:,0]
    extra = dict(per_task=stats, joint=joint, cue_auc=cue_auc, ideal_by_group=ideal_auc,
                 unique_input_groups=[len(set(x[j,4*g:4*g+4])) for j in range(4) for g in range(4)],
                 complexity_mean=pairs.mean(0).tolist(), increase=int(sum(diff>0)), decrease=int(sum(diff<0)),
                 equal=int(sum(diff==0)))
    print(extra)
    write(dest/"diagnostics.json",extra)


if __name__ == "__main__":
    run()
