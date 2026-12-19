"""来源分开回放，估计有限任务次数对行为可分性的限制。"""
from simulator import Simulator,fit,DOMAINS
from fetch import ROOT
from itertools import combinations
from math import comb
import numpy as np
import json

def verify(z):
    out={}
    # 每来源只取首次机会，检验历史比例与目标残差的关系是否超出随机重排。
    for k in (0,1):
        p=z[:,6+k]
        x=np.rint(z[:,9+k]*(8+z[:,2])-8*p)/z[:,2]
        y=z[:,3+k]-p
        x=x-x.mean()
        y=y-y.mean()
        observed=x@y
        rng=np.random.default_rng(404)
        out[str(k)]=[observed/np.linalg.norm(x)/np.linalg.norm(y),
            (1+sum(x@rng.permutation(y)>=observed-1e-12 for _ in range(4999)))/5000]
    return out

def mass(n,p):
    # 每个来源的同域重复数，独立抽样。各行是成功次数的精确分布。
    return np.array([[comb(n,k)*x**k*(1-x)**(n-k) for k in range(n+1)] for x in p])

def oracle(a,b,w):
    # 同源共享一个潜变量，异源独立抽取。似然比排序是这个有限模型内的最优值。
    same=(a.T*w)@b
    diff=np.outer(w@a,w@b)
    assert np.allclose([same.sum(),diff.sum()],1)
    idx=(same/diff).ravel().argsort()
    neg=diff.ravel()[idx]
    return float(same.ravel()[idx]@(neg.cumsum()-.5*neg))

def validate(rows):
    cut=len(rows)*4//5
    model=fit(rows[:cut])
    sim=Simulator(model)
    rng=np.random.default_rng(404)
    actual=np.zeros(4)
    expected=np.zeros(4)
    n=0
    for g in rows[cut:]:
        prior=[]
        for day,d,c,q,t,s,f,u in g:
            if not c: continue
            h=[v[2] for v in prior if v[0]<day and v[1]!=d]
            prior.append((day,d,int(t>=2)))
            actual+=[t>=2,2<=t<=5,t>=2 and s,f>=2]
            # 在同一真实上下文条件下只回放动作，不偷看当前用户回答。
            p=sim.distribution(d,q)
            r=sim.probability(d,q,[len(h),sum(h)])
            cond=p[2:]/p[2:].sum()
            next_rate=sum(cond[k-2].sum()*sim.distribution(d,False,k)[2:].sum() for k in range(2,8))
            expected+=r*np.array([1,cond[:4].sum(),cond[:,1].sum(),next_rate])
            n+=1
    # 实际路径采样核对首追和次追的状态机，不用任何在线模型。
    trace=[]
    for i in range(240):
        h=sim.history(rng)
        for j in range(16):
            t="EFGH"[j%4]
            d=DOMAINS[t]
            a=sim.step(d,False,h,rng)
            b=sim.step(d,False,h,rng,a["action"]) if "action" in a else None
            trace.append([i,t,h,a,b])
    w=sim.weights
    probs=np.array([[sim.probability(d,False,h) for h in sim.support] for d in DOMAINS.values()])
    mu=probs.mean(0)
    between=np.sqrt(w@((mu-w@mu)**2))
    budget={}
    for per in [1,2,4,8,16,32]:
        matrices=[mass(per,p) for p in probs]
        scores=[oracle(a,b,w) for a,b in combinations(matrices,2)]
        budget[4*per]=dict(noise=np.sqrt(w@(probs*(1-probs)).mean(0)/(4*per)),oracle=np.mean(scores))
    z=np.array([g[0] for g in json.loads((ROOT/"main.json").read_bytes())])
    out=dict(first_only=verify(z),train_histories=sum(model["weights"]),support=len(w),held=n,
             observed=actual.tolist(),expected=expected.tolist(),between=between,budget=budget)
    return dict(model=model,trace=trace,validation=out)

if __name__=="__main__":
    result=validate(json.loads((ROOT/"rows5.json").read_bytes()))
    for key,data in result.items():
        p=ROOT/(key+".json")
        content=json.dumps(data,indent=None if key=="trace" else 2).encode()
        if not p.exists():
            with p.open("xb") as f: f.write(content)
        assert p.read_bytes()==content
    print(json.dumps(result["validation"]))

