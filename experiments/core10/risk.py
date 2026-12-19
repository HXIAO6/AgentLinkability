"""在固定日志上估计两种归属世界的可区分程度。只保存本地统计，禁止公开单例。"""
from fleet import ROOT,load,save,ALPHA,noise,np,combine,defaultdict,Counter,math
from functools import lru_cache
a=ALPHA
la=math.log(a)
lp=math.log1p(a)
lc=math.log(1-a)-lp
rng=np.random.default_rng(1011)

@lru_cache(None)
def upper(shifts):
    # 对称噪声下两世界等价。把各坐标似然比的整数指数卷积，正值判给原世界。
    probs=Counter({0:1.})
    for d in shifts:
        v={d:1/(1+a),-d:a**d/(1+a)}
        for z in range(1,d):v[d-2*z]=(1-a)*a**z/(1+a)
        q=Counter()
        for k,w in probs.items():
            for j,m in v.items():q[k+j]+=w*m
        probs=q
    assert abs(sum(probs.values())-1)<1e-10
    return sum(w for k,w in probs.items() if k>0)+.5*probs[0]

def logprob(y,x):
    # 每次输出整个受影响周序列。不可用标志将所有低于门槛的可能值合并。
    score=np.zeros(len(y))
    for j,(n,*counts) in enumerate(x):
        N=y[:,j,0]
        hidden=(n-49)*la-lp if n>=50 else math.log1p(-a**(50-n)/(1+a))
        score+=np.where(N<50,hidden,lc+la*abs(N-n))
        for k,t in enumerate(counts,1):
            z=y[:,j,k]
            # 上端点包含所有越界输出。分支内限制幂指数，避免无效分支溢出。
            right=np.where(N>=t,(N-t)*la-lp,np.log1p(-a**np.maximum(1,t-N+1)/(1+a)))
            p=np.where(z==0,t*la-lp,np.where(z==N,right,lc+la*abs(z-t)))
            score+=np.where(N<50,0,p)
    return score

def estimate(x,y):
    # 两侧各抽两万次，通过最大后验的均值估计最优正确率，避免平局随机化。
    samples=[]
    for world in (x,y):
        z=world+noise(rng,(20000,*world.shape))
        n=z[:,:,:1]
        z[:,:,1:]=np.clip(z[:,:,1:],0,np.maximum(0,n))
        z[z[:,:,0]<50]=-1
        samples.append(1/(1+np.exp(-abs(logprob(z,x)-logprob(z,y)))))
    return float(np.mean(samples)),float(np.sqrt(np.var(samples,axis=1).sum()/80000))

def main():
    # 若已有结果或账本就保留原件。新实验应在新的目录运行。
    if any((ROOT/k).exists() for k in ("risk.json","challenges.json")):
        raise FileExistsError("请切换到空白批次，禁止覆盖已有输出")
    rows={int(i):v for i,v in load(ROOT/"closed.json").items()}
    weeks=defaultdict(list)
    blocks=defaultdict(Counter)
    for i,(u,r,w,d,b,s) in rows.items():weeks[w].append((i,u,b))
    truth={}
    for w,g in weeks.items():
        truth[w]=combine([(u,b) for i,u,b in g])
        if 0<=w<40:
            masks=defaultdict(int)
            for i,u,b in g:masks[u]|=sum(bit<<j for j,bit in enumerate(b))
            for u,m in masks.items():
                blocks[w//4,u].update(weeks=1,shift=1+m.bit_count())
    members=defaultdict(list)
    for c in blocks.values():
        for k in (0,c["weeks"]):members[k].append(upper((1,)*c["shift"]))
    summary={"membership":{str(k):[len(v),float(np.mean(v)),max(v)] for k,v in members.items()}}
    pairs=load(ROOT.parent/"core07/paired.json")["records"]
    probes=defaultdict(list)
    for idx,(h,j,p,q,_) in enumerate(pairs):
        A,B=rows[h][0],rows[j][0]
        assert A!=B
        for i,u in [(p,A),(q,B)]:
            if i in rows:assert rows[i][0]==u
        for kind,change in [("swap",{p:B,q:A}),("one",{p:B}),("one",{q:A})]:
            if not change.keys()<=rows.keys():continue
            ws=sorted({rows[i][2] for i in change})
            x=np.array([truth[w] for w in ws])
            y=np.array([combine([(change.get(i,u),b) for i,u,b in weeks[w]]) for w in ws])
            shifts=tuple(sorted(int(v) for v in abs(x-y).ravel() if v))
            score,se=estimate(x,y) if shifts else (.5,0.)
            probes[kind].append(dict(case=idx,span=max(ws)-min(ws)+1,shifts=shifts,exact=1. if shifts else .5,
                                     bound=upper(shifts),final=score,se=se))
    for kind,g in probes.items():
        for label,v in [(kind,g),(kind+"_different",[p for p in g if p["shifts"]])]:
            summary[label]=dict(n=len(v),long=sum(p["span"]>4 for p in v),
                mcse=math.sqrt(sum(p["se"]**2 for p in v))/len(v) if v else None,
                **{k:float(np.mean([p[k] for p in v])) if v else None for k in ("exact","bound","final")})
    save("challenges.json",probes)
    save("risk.json",summary)
    print(summary)
if __name__=="__main__":main()
