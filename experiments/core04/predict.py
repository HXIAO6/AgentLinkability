"""逐日预测，所有参照排除本来源和当日数据。"""
from collections import defaultdict,Counter
import numpy as np
from fetch import ROOT
import json,sys

def targets(v):
    # 明确决策追问、同题延续、短追问。短句只在延续条件下另算。
    t=v[4]
    return np.array([1,2<=t<=5,t>=2,v[5] and t>=2],float)

def evaluate(rows,mode):
    days=defaultdict(list)
    for i,g in enumerate(rows):
        for v in g:
            if mode!="all" and not v[2]: continue
            if mode=="single" and not v[7]: continue
            days[v[0]].append((i,v))
    sums=defaultdict(lambda: np.zeros(4))
    users=defaultdict(list)
    scores=defaultdict(list)
    for day,items in sorted(days.items()):
        for i,v in items:
            d,q=v[1],v[3]
            earlier=[z for z in users[i] if z[1]!=d]
            if not earlier: continue
            # 总体先按全域、领域和征询逐级回缩，所有计数只使用过去的其他来源。
            base=np.full(3,.5)
            for key in [(),(d,),(d,q)]:
                c=sums[key]-sums[(i,)+key+(-1,)]
                den=c[[0,0,2]]
                base=(c[1:]+base*(2 if not key else 8))/(den+(2 if not key else 8))
            h=np.sum([targets(z) for z in earlier],0)
            pred=(h[1:]+8*base)/(h[[0,0,2]]+8)
            scores[i].append([day,d,len(earlier),*targets(v)[1:],*base,*pred])
        # 整日一起写入，避免同日会话相互预测。
        for i,v in items:
            users[i].append(v)
            for key in [(),(v[1],),(v[1],v[3])]:
                sums[key]+=targets(v)
                sums[(i,)+key+(-1,)]+=targets(v)
    result=dict(sources=len(scores),rows=sum(map(len,days.values())),
                targets=sum(map(len,scores.values())))
    if not scores: return result,[]
    a=np.array([z for g in scores.values() for z in g])
    result.update(history=np.quantile(a[:,2],[.25,.5,.75]).tolist(),domains=np.bincount(a[:,1].astype(int),minlength=8).tolist())
    for k,name in enumerate(["decision","continue","short"]):
        stats=[]
        positives=0
        for g in scores.values():
            x=np.array(g)
            if k==2: x=x[x[:,4]==1]
            if not len(x): continue
            y,p,b=x[:,3+k],x[:,6+k],x[:,9+k]
            positives+=int(sum(y))
            stats.append([np.mean((y-p)**2),np.mean((y-b)**2)])
        if not stats: continue
        ref,own=np.array(stats).T
        delta=ref-own
        # 按来源重采样，不将同一人同一天的会话当成独立用户。
        draws=np.random.default_rng(404).choice(delta,(3000,len(delta))).mean(1)
        result[name]=dict(n=len(delta),positive=positives,base=ref.mean(),history=own.mean(),gain=delta.mean(),ci=np.quantile(draws,[.025,.975]).tolist())
    return result,list(scores.values())

if __name__=="__main__":
    rows=json.loads((ROOT/f"rows{sys.argv[1]}.json").read_bytes())
    out={}
    for mode in ("main","single","all"):
        out[mode],records=evaluate(rows,mode)
        path=ROOT/f"{mode}.json"
        # 中断后的已有结果只做复核。
        if path.exists(): assert json.loads(path.read_bytes())==records
        else:
            with path.open('x') as f: json.dump(records,f)
    with (ROOT/"predict.json").open("x") as f: json.dump(out,f,indent=2)
    print(json.dumps(out))


