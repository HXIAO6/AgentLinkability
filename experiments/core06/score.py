"""同环境轨迹盲评分。匹配逻辑与相似度输入严格分开。"""
from design import *
from logs import NAMES
import numpy as np
from itertools import combinations
from functools import lru_cache

def stitch():
    # 文件边缘可能切断会话。连续分片按入口编号拼接，丢弃首尾，重复调用只留首次。
    counts=Counter()
    seq={}
    pending=None
    def flush(r):
        sid,first,last,bad,calls,n=r
        counts["sessions"]+=1
        counts["raw"]+=n
        uniq=dict(calls)
        counts["unique"]+=len(uniq)
        if first or bad or len(uniq)!=len(set(map(tuple,calls))):
            counts["invalid"]+=1
        elif not uniq:counts["no_named"]+=1
        else:
            assert sid not in seq
            seq[sid]=[v for v in uniq.values() if v>=0]
            counts["empty"]+=int(not seq[sid])
            counts["generic"]+=len(seq[sid])
    first_seen=True
    for i in range(75,185):
        rows=read(f"log{i}.json")
        for r in rows:
            if pending and pending[0]==r[0]:
                pending[3]|=r[3] or pending[2]+1!=r[1]
                pending[2]=r[2]
                pending[4].extend(r[4])
                pending[5]+=r[5]
            else:
                if pending:
                    if not first_seen:flush(pending)
                    first_seen=False
                pending=r
    return seq,dict(counts)

def feature(seq,size):
    # 模型、账号、仓库、日期、分支和任务均不接入此处。
    n=len(seq)
    freq=Counter(seq)
    repeat=sum(a==b for a,b in zip(seq,seq[1:]))/max(1,n-1)
    return np.array([*[freq[k]/max(1,n) for k in range(size)],repeat,min(1,np.log1p(n)/np.log(101)),len(freq)/size])

def metric(x):
    @lru_cache(maxsize=500000)
    def score(i,j):
        return -round(float(np.abs(x[i]-x[j]).mean()),12)
    return score
def win(x,y):return float(x>y)+.5*float(x==y)
def report(matches,sim):
    records=[]
    z=defaultdict(list)
    for a,p,neg in matches:
        pos=sim(a.i,p.i)
        w=np.mean([win(pos,sim(a.i,r.i)) for r in neg])
        z[a.uid].append((p.repo,w))
        records.append([a.i,p.i,[r.i for r in neg],float(w)])
    if not z:return dict(users=0),[]
    vals=np.array([np.mean([v for d,v in l]) for l in z.values()])
    rng=np.random.default_rng(606)
    # 每个锚账号权重相同。按目标仓库聚合相对随机猜测的偏差。
    cluster=Counter()
    for l in z.values():
        for d,v in l:cluster[d]+=(v-.5)/len(l)
    c=np.array(list(cluster.values()))
    ci=np.quantile(rng.choice(vals,(3000,len(vals))).mean(1),[.025,.975])
    draws=rng.choice([-1,1],size=(9999,len(c)))@c
    return dict(users=len(z),repos=len(c),targets=len(records),triples=sum(len(r[2]) for r in records),
           win=float(vals.mean()),ci=ci.tolist(),above=int(sum(vals>.5)),p=float((1+sum(draws>=c.sum()-1e-12))/10000),
           median=float(np.median(vals)),largest=max(map(len,z.values()))),records

def swap(rows,sim):
    # 两账号在共同仓库里都需有历史，且历史的任务类别和触发入口也一一匹配。
    blocks=defaultdict(list)
    for r in rows:
        if r.kind!=-1 and r.template is not None and r.branch:blocks[r.repo,r.env,r.branch].append(r)
    ans={}
    for block in blocks.values():
        buckets=defaultdict(list)
        hist=defaultdict(list)
        for r in block:
            buckets[r.kind,r.event].append(r)
            if r.end:hist[r.uid].append(r)
        if len(hist)<2:continue
        for group in buckets.values():
            if len(set(r.uid for r in group))<2:continue
            for p,q in combinations(group,2):
                if p.uid==q.uid or abs(p.day-q.day)>14 or not distinct(p,q):continue
                key=tuple(sorted([p.uid,q.uid]))
                cutoff=min(p.day,q.day)
                def eligible(v):
                    return v.end<cutoff and v.kind!=p.kind and distinct(v,p) and distinct(v,q)
                hs=defaultdict(list)
                for b in hist[q.uid]:
                    if eligible(b):hs[b.kind,b.event].append(b)
                for a in hist[p.uid]:
                    if not eligible(a):continue
                    for b in hs[a.kind,a.event]:
                        if abs(a.day-b.day)>14 or not distinct(a,b):continue
                        order=(abs(p.day-q.day)+abs(a.day-b.day),2*cutoff-a.end-b.end,a.i,b.i,p.i,q.i)
                        if key not in ans or order<ans[key]:ans[key]=order
    res=[]
    for *_,a,b,p,q in ans.values():
        d=round(sim(a,p)+sim(b,q)-sim(a,q)-sim(b,p),12)
        res.append([a,b,p,q,win(d,0)])
    return dict(pairs=len(res),users=len({v for pair in ans for v in pair}),win=float(np.mean([x[-1] for x in res])) if res else None),res

def main():
    a,rows=build()
    seq,counts=stitch()
    indices={r[0]:i for i,r in enumerate(a)}
    obs={indices[sid]:v for sid,v in seq.items() if sid in indices}
    counts["joined"]=len(obs)
    rows=[r for r in rows if r.i in obs]
    del a,seq,indices
    store("observer.json",{str(r.i):obs[r.i] for r in rows})
    store("eligible.json",[list(r.__dict__.values()) for r in rows])
    sim=metric({r.i:feature(obs[r.i],len(NAMES)) for r in rows})
    out=dict(logs=counts,eligible=len(rows),authors=len({r.uid for r in rows}))
    for name,frame,mode,days in [("main",rows,"cross",14),("within",rows,"within",14),
            ("tight",rows,"cross",3),("effort",[r for r in rows if r.env[1]],"cross",14),
            ("manual",[r for r in rows if not any(s in r.event for s in ("auto","workflow","api_call","bot"))],"cross",14)]:
        out[name],records=report(groups(frame,mode,True,True,days),sim)
        store(name+".json",records)
    out["swap"],pairs=swap(rows,sim)
    store("swap.json",pairs)
    vocab="read write edit notebookedit bash grep glob webfetch websearch task todowrite askuserquestion exitplanmode enterplanmode other".split()
    sw=read("../core05/sessions.json")
    score=metric({i:feature([vocab.index(t) for _,t in r["tools"]],len(vocab)) for i,r in enumerate(sw)})
    for m in ["cross","within"]:
        out["swe_"+m],records=report(groups(from_swe(),m,trigger=True),score)
        store("swe_"+m+".json",records)
    store("summary.json",out)
    print(json.dumps(out))
if __name__=="__main__":main()

