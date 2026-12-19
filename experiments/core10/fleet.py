"""使用既有日志做批量告警重放。所有逐期及身份相关结果仅在本机研究目录保存。"""
from pathlib import Path
from collections import defaultdict,Counter
from datetime import date
import hashlib,sys,time,json,math
import numpy as np
sys.path[:0]=[str(Path("experiments")/s) for s in ("paper09","core08")]
from minimize import release
from release import post,combine,provision,publish

ROOT=Path("runs/controlled/core10")
START=date(2025,12,1).toordinal()
ALPHA=7/8
def load(path):return json.loads(path.read_bytes())
def save(name,x):
    b=json.dumps(x,sort_keys=True,ensure_ascii=False).encode()
    p=ROOT/name
    if not p.exists():
        with p.open("xb") as f:f.write(b)
    assert p.read_bytes()==b
def inputs():
    # 只从既有本地映射中取得账号代理、仓库键、日与实际观察到的工具序列。
    base=ROOT.parent
    states=load(base/"core08/status.json")
    rows={}
    missing=Counter()
    provenance={}
    for n,table in [("core06","eligible"),("core07","rows")]:
        f=base/n
        obs=load(f/"observer.json")
        for v in load(f/(table+".json")):
            i,u,r,env,event,day,end,*_=v
            if str(i) not in obs:missing["no_trace"]+=1;continue
            if not end:missing["no_end"]+=1;continue
            assert i not in rows
            rows[i]=[u,r,(end-START)//7,(end-START)%7,release(obs[str(i)])[-3:],states[i]]
        for p in [f/(table+".json"),f/"observer.json"]:provenance[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    for p in [base/"core08/status.json",base/"core07/paired.json",Path("experiments/core10/PLAN.md"),Path("experiments/paper09/release.py"),Path("experiments/core08/minimize.py")]:
        provenance[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    save("input_hashes.json",provenance)
    save("closed.json",rows)
    return rows,missing
def noise(rng,shape):
    # 两个独立几何变量之差。实验种子只用于本地模拟，真实账本取操作系统随机源。
    return rng.geometric(1-ALPHA,size=shape)-rng.geometric(1-ALPHA,size=shape)
def publish_rate(n):
    # 对真实人数为 n 的单批次精确求门槛通过概率，避免罕见事件蒙特卡洛误差。
    a=ALPHA
    return a**(50-n)/(1+a) if n<=50 else 1-a**(n-49)/(1+a)
def simulate(truth):
    rng=np.random.default_rng(1010)
    counts=np.array(truth)
    q=counts[None,:,:]+noise(rng,(10000,len(truth),4))
    avail=q[:,:,0]>=50
    y=np.clip(q[:,:,1:],0,np.maximum(q[:,:,:1],0))/np.maximum(q[:,:,:1],1)
    assert all(np.array_equal(post(list(v)), np.r_[v[0],np.clip(v[1:],0,v[0])] if v[0]>=50 else [-1]*4) for v in q[0])
    rates=counts[:,1:]/counts[:,:1]
    delta=abs(y-rates)
    changes=np.where(np.arange(len(truth))%4!=0)[0]
    yes=(rates[changes]-rates[changes-1])>=.05
    pred=((y[:,changes]-y[:,changes-1])>=.05)&(avail[:,changes]&avail[:,changes-1])[:,:,None]
    # 同一四期内按相邻两周判断，缺报期不触发，真上升则按漏报计。
    tp=(pred&yes).sum((0,1))
    actual=yes.sum(0)
    den=pred.sum((0,1))
    summary=dict(weeks=len(truth),minN=int(counts[:,0].min()),medianN=float(np.median(counts[:,0])),maxN=int(counts[:,0].max()),
        avail=float(avail.mean()),exact_avail=float(np.mean([publish_rate(int(n)) for n in counts[:,0]])),
        mae=delta[avail].mean(0).tolist(),p95=np.quantile(delta[avail],.95,axis=0).tolist(),
        good=((delta<=.05)&avail[:,:,None]).mean((0,1)).tolist(),overall=float(delta[avail].mean()),
        good_all=float(((delta<=.05).all(2)&avail).mean()),positive=actual.tolist(),
        tp=tp.tolist(),predicted=den.tolist(),precision=float(tp.sum()/den.sum()) if den.sum() else None,
        recall=float(tp.sum()/(10000*actual.sum())) if actual.sum() else None,
        mae_interval=np.quantile(np.where(avail[:,:,None],delta,0).sum((1,2))/(3*avail.sum(1)),[.025,.975]).tolist())
    np.savez_compressed(ROOT/"simulation.npz",noisy=q,truth=counts,available=avail,changes=changes,positive=yes)
    return summary
def main():
    # 若已有结果或账本就保留原件。新实验应在新的目录运行。
    if any((ROOT/k).exists() for k in ("utility.json","simulation.npz","block0.sqlite")):
        raise FileExistsError("请切换到空白批次，禁止覆盖已有输出")
    started=time.perf_counter()
    rows,missing=inputs()
    windows=[[] for i in range(40)]
    projects=defaultdict(list)
    waits=[]
    incidents=Counter()
    for u,r,w,d,b,s in rows.values():
        if not 0<=w<40:continue
        windows[w].append((u,b))
        projects[w,r].append((u,b))
        waits.append(6-d)
        incidents[s]+=1
        if any(b):incidents["flag_"+s]+=1
    truth=[combine(records) for records in windows]
    assert min(t[0] for t in truth)>0
    local=[combine(g)[0] for g in projects.values()]
    save("project_sizes.json",dict(Counter(local)))
    summary=dict(closed=len(rows),missing=dict(missing),sessions=len(waits),accounts=len({u for g in windows for u,b in g}),
        projects=len({r for w,r in projects}),active_repo_weeks=len(local),max_project=max(local),
        repo_avail=float(np.mean([publish_rate(n) for n in local])),lag=np.quantile(waits,[0,.5,.95,1]).tolist(),
        states=dict(incidents),prepare_seconds=time.perf_counter()-started)
    # 各四期块互为离线模拟。只保存账本与内部评估数值，禁止向外提供多次输出。
    timing=[]
    for k in range(10):
        ledger=ROOT/f"block{k}.sqlite"
        if not ledger.exists():provision(ledger)
        for p in range(1,5):
            records=windows[4*k+p-1]
            start=time.perf_counter()
            result=publish(ledger,p,records)
            timing.append((time.perf_counter()-start)*1000)
            assert result==publish(ledger,p,[])
    summary["ms"]=np.quantile(timing,[.5,.95]).tolist()
    summary.update(simulate(truth))
    save("utility.json",summary)
    print(summary)
if __name__=="__main__":main()

