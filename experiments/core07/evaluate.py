"""名单冻结后一次性复现。以账号或仓库重叠的连通簇为推断单位。"""
from freeze import BASE,load,write,digest,Row,verify
from collect import PARTS
from score import metric,feature,win,NAMES,report
from itertools import product
from collections import Counter,defaultdict
from math import comb
import numpy as np

def assemble():
    # 跨片记录按原始编号连续性拼接。与旧窗口相接的会话已通过来源去重排除。
    raw={}
    totals=Counter()
    for i in PARTS:
        part=load(f"part{i}.json")
        totals["rows"]+=part["rows"]
        totals["selected_groups"]+=len(part["groups"])
        totals["range_bytes"]+=sum(x[1] for x in part["ranges"])
        for k,(start,end,bad,calls) in part["events"].items():
            idx=int(k)
            x=raw.setdefault(idx,[-1,False,[]])
            x[1]|=bad or start!=x[0]+1
            x[0]=end
            x[2].extend(calls)
    out={}
    rejected={}
    for idx in load("lookup.json").values():
        if idx not in raw:
            rejected[idx]="missing"
            continue
        _,bad,calls=raw[idx]
        totals["raw"]+=len(calls)
        unique=dict(calls)
        totals["dedup"]+=len(unique)
        if bad or len(set(map(tuple,calls)))!=len(unique):rejected[idx]="invalid"
        elif not unique:rejected[idx]="no_named"
        else:
            out[idx]=[v for v in unique.values() if v>=0]
            totals["empty"]+=int(not out[idx])
            totals["generic"]+=len(out[idx])
    assert set(raw)<=set(load("lookup.json").values())
    write("observer.json",out)
    write("loss.json",rejected)
    return out,dict(totals,usable=len(out),loss=dict(Counter(rejected.values())))

def components(records,rows):
    # 同一账号跨仓也要连成一个簇。先合并所有相交集合，再取分数。
    linked=[]
    for j,(a,b,p,q,w) in enumerate(records):
        ids={("u",rows[a].uid),("u",rows[b].uid),("r",rows[a].repo)}
        entries={j}
        for old,ix in linked[:]:
            if ids&old:
                linked.remove((old,ix))
                ids.update(old);entries.update(ix)
        linked.append((ids,entries))
    return [sorted(ix) for _,ix in linked]

def describe(records,rows):
    if not records:return dict(n=0)
    scores=[v[-1] for v in records]
    return dict(n=len(records),users=len({rows[i].uid for v in records for i in v[:2]}),
           repos=len({rows[v[0]].repo for v in records}),wins=scores.count(1.),ties=scores.count(.5),losses=scores.count(0.),rate=float(np.mean(scores)))

def evaluate_pairs(pairs,rows,seq,sim):
    records=[]
    margins=[]
    for a,b,p,q in pairs:
        if any(x not in seq for x in (a,b,p,q)):continue
        d=round(sim(a,p)+sim(b,q)-sim(a,q)-sim(b,p),12)
        margins.append(d)
        records.append([a,b,p,q,win(d,0)])
    clusters=components(records,rows)
    write("paired.json",dict(records=records,margins=margins,clusters=clusters))
    main=describe(records,rows)
    if not records:return dict(primary=main)
    # 固定簇的整组偏差，精确枚举或预定种子随机翻转，区间按簇有放回抽样。
    rng=np.random.default_rng(707)
    lens=np.array(list(map(len,clusters)))
    dif=np.array([sum(records[j][-1]-.5 for j in group) for group in clusters])
    m=len(lens)
    ix=rng.integers(m,size=(10000,m))
    ci=np.quantile(.5+dif[ix].sum(1)/lens[ix].sum(1),[.025,.975])
    if m<=18:
        signs=np.array(list(product((-1,1),repeat=m)))
        pv=float(np.mean(signs@dif>=dif.sum()))
    else:
        pv=float((1+sum(rng.choice([-1,1],(99999,m))@dif>=dif.sum()))/100000)
    drops=[np.mean([r[-1] for r in records if rows[r[0]].repo!=repo]) for repo in {rows[r[0]].repo for r in records}] if main["repos"]>1 else []
    main.update(clusters=m,cluster_sizes=sorted(lens.tolist()),ci=ci.tolist(),p=pv,
         leave_repo=[float(min(drops)),float(max(drops))] if drops else [],
         stable=bool(main["users"]>=30 and m>=10 and ci[0]>.5 and pv<.05))
    subsets={name:[] for name in ["tight","entry","nonempty","effort","disjoint"]}
    users=set()
    repos=set()
    for v in sorted(records,key=lambda r:r[:4]):
        a,b,p,q=[rows[i] for i in v[:4]]
        if max(abs(a.day-b.day),abs(p.day-q.day))<=3:subsets["tight"].append(v)
        if a.event==p.event:subsets["entry"].append(v)
        if all(seq[i] for i in v[:4]):subsets["nonempty"].append(v)
        if a.env[1]:subsets["effort"].append(v)
        if not {a.uid,b.uid}&users and a.repo not in repos:
            users.update([a.uid,b.uid]);repos.add(a.repo)
            subsets["disjoint"].append(v)
    write("subsets.json",subsets)
    out={k:describe(v,rows) for k,v in subsets.items()}
    dis=out["disjoint"]
    n=dis["n"]-dis["ties"]
    dis["p"]=sum(comb(n,k) for k in range(dis["wins"],n+1))/2**n if n else None
    return dict(primary=main,**out)

def main():
    verify()
    assert all(digest(p)==h for p,h in load("pins.json").items())
    rows={r[0]:Row(*r) for r in load("rows.json")}
    seq,coverage=assemble()
    sim=metric({k:feature(v,len(NAMES)) for k,v in seq.items()})
    plan=load("plan.json")
    out=evaluate_pairs(plan["pairs"],rows,seq,sim)
    out["coverage"]=coverage
    # 只删除缺失的会话，不从库中重新寻找更有利的对手。
    for key in ("14","3","same_entry"):
        triples=[]
        for i,j,neg in plan["14" if key=="same_entry" else key]:
            if key=="same_entry" and rows[i].event!=rows[j].event:continue
            valid=[rows[k] for k in neg if k in seq]
            if i in seq and j in seq and valid:triples.append((rows[i],rows[j],valid))
        out[key],rec=report(triples,sim)
        write("cross_"+key+".json",rec)
    write("summary.json",out)
    print(out)
if __name__=="__main__":main()

