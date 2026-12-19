"""独立复算每个主匹配，检查少数账号、仓库和设置缺失的影响。"""
from source import *
from collections import Counter,defaultdict
from design import Row
from logs import NAMES
from statistics import mean
from math import log
from functools import lru_cache

def main():
    rows={x[0]:Row(*x) for x in read("eligible.json")}
    seq=read("observer.json")
    assert {str(i) for i in rows}==set(seq)
    @lru_cache(None)
    def vector(i):
        x=seq[str(i)]
        n=len(x)
        return [x.count(k)/(n or 1) for k in range(len(NAMES))]+[
            sum(x[j-1]==x[j] for j in range(1,n))/max(n-1,1),min(1,log(n+1,101)),len(set(x))/len(NAMES)]
    def dist(i,j):
        return round(mean(abs(a-b) for a,b in zip(vector(i),vector(j))),12)
    def check(a,p,z,within=False):
        assert a.uid==p.uid!=z.uid and p.repo==z.repo and (a.repo==p.repo)==within
        assert a.env==p.env==z.env and p.branch and p.branch==z.branch
        assert p.event==z.event and p.kind==z.kind!=a.kind and min(a.kind,p.kind)>=0
        assert a.end<min(p.day,z.day) and abs(p.day-z.day)<=14
        assert None not in (a.template,p.template,z.template)
        assert len({a.task,p.task,z.task})==len({a.template,p.template,z.template})==3
        pr=[r.pr for r in [a,p,z] if r.pr]
        assert len(pr)==len(set(pr))
        if within:assert a.branch==p.branch
    summary=read("summary.json")
    results={}
    for key in ("main","within","tight","manual","effort"):
        indexed=defaultdict(list)
        outcomes=[]
        for i,j,others,w in read(key+".json"):
            a,p=rows[i],rows[j]
            assert len(others)==len({rows[k].uid for k in others})
            wins=[]
            for k in others:
                z=rows[k]
                check(a,p,z,key=="within")
                if key=="tight":assert abs(z.day-p.day)<=3
                if key=="effort":assert p.env[1]
                d,b=dist(i,j),dist(i,k)
                wins.append(.5 if d==b else int(d<b))
            assert abs(mean(wins)-w)<1e-10
            indexed[a.uid].append(w)
            outcomes.append((a.uid,p.repo,w,i,j))
        if not indexed:continue
        assert abs(mean(mean(l) for l in indexed.values())-summary[key]["win"])<1e-10
        # 逐一移除一个目标仓库，并重新给剩余账号等权。
        drop=[]
        for d in set(x[1] for x in outcomes):
            z=defaultdict(list)
            for u,r,w,i,j in outcomes:
                if r!=d:z[u].append(w)
            if z:drop.append(mean(mean(l) for l in z.values()))
        results[key]=dict(leave_repo=[min(drop),max(drop)] if drop else [],largest_repo=max(Counter(x[1] for x in outcomes).values()),
            unique_anchors=len(set(x[3] for x in outcomes)),effort_known=sum(bool(rows[x[4]].env[1]) for x in outcomes),
            anchor_branch_known=sum(bool(rows[x[3]].branch) for x in outcomes),
            environments=len(set(tuple(rows[x[4]].env) for x in outcomes)))
    for i,j,k,l,w in read("swap.json"):
        a,b,p,q=(rows[t] for t in (i,j,k,l))
        check(a,p,q,True);check(b,q,p,True)
        assert a.kind==b.kind and a.event==b.event and abs(a.day-b.day)<=14
        diff=round(dist(i,l)+dist(j,k)-dist(i,k)-dist(j,l),12)
        assert w==(.5 if not diff else int(diff>0))
    store("audit.json",results)
    print(results)
if __name__=="__main__":main()

