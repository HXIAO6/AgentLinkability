"""不用主评分函数重算每个四元组、跨仓比较及簇统计。"""
from freeze import Row,BASE,load,write,OLD,read,build,groups,swap
from collections import defaultdict
from math import log,comb
from statistics import mean
from functools import lru_cache
from itertools import combinations

def independent():
    rows={v[0]:Row(*v) for v in load("rows.json")}
    plan=load("plan.json")
    seen=set(read("pilot_ids.json"))
    for i in range(75,185):seen.update(r[0] for r in read(f"log{i}.json"))
    data,eligible=build()
    old=[r for r in data if r[0] in seen]
    accounts={r[4] for r in old}
    repos={r[6] for r in old}
    tasks={r[3] for r in old}
    for t,d,u,*_ in read("tasks.json"):
        if t in tasks:accounts.add(u);repos.add(d)
    assert not accounts.intersection(x.uid for x in rows.values())
    assert not repos.intersection(x.repo for x in rows.values())
    assert not tasks.intersection(x.task for x in rows.values())
    assert not seen.intersection(load("lookup.json"))
    assert all(data[i][0]==sid for sid,i in load("lookup.json").items())
    fresh=[r for r in eligible if r.uid not in accounts and r.repo not in repos and r.task not in tasks]
    # 再运行一次精确的元数据选择，检查无人工替换。
    assert [r[:4] for r in swap(fresh,lambda i,j:0)[1]]==plan["pairs"]
    for g in (14,3):
        assert [[a.i,p.i,[r.i for r in n]] for a,p,n in groups(fresh,"cross",True,True,g)]==plan[str(g)]
    return rows

def check():
    rows=independent()
    seq=load("observer.json")
    out=load("summary.json")
    pairs=load("paired.json")
    @lru_cache(None)
    def vector(i):
        # 14种通用工具，附加相邻重复率、压缩次数与种类比例。
        s=seq[str(i)]
        n=len(s)
        assert all(0<=x<14 for x in s)
        return [s.count(k)/(n or 1) for k in range(14)]+[sum(a==b for a,b in zip(s,s[1:]))/max(1,n-1),min(1,log(1+n,101)),len(set(s))/14]
    def dist(i,j):
        return round(mean(abs(a-b) for a,b in zip(vector(i),vector(j))),12)
    keys=[]
    outcomes=[]
    for a,b,p,q,w in pairs["records"]:
        items=[rows[x] for x in [a,b,p,q]]
        u,v,y,z=items
        assert u.uid==y.uid!=v.uid==z.uid
        assert len({r.repo for r in items})==1 and len({r.branch for r in items})==1 and u.branch
        assert all(r.env==u.env and r.template is not None for r in items)
        assert u.kind==v.kind!=y.kind==z.kind and min(u.kind,y.kind)>=0
        assert u.event==v.event and y.event==z.event
        assert max(u.end,v.end)<min(y.day,z.day) and max(abs(u.day-v.day),abs(y.day-z.day))<=14
        for x,t in combinations(items,2):
            assert x.task!=t.task and x.template!=t.template and (not x.pr or x.pr!=t.pr)
        d=round(dist(a,q)+dist(b,p)-dist(a,p)-dist(b,q),12)
        assert w==(.5 if d==0 else int(d>0))
        keys.append({("repo",u.repo),("actor",u.uid),("actor",v.uid)})
        outcomes.append(w)
    # 通过图遍历重建联通分量，独立卷积复核单侧概率。
    remain=set(range(len(keys)))
    clusters=[]
    while remain:
        g={remain.pop()}
        while True:
            new={j for j in remain if any(keys[j]&keys[k] for k in g)}
            if not new:break
            g.update(new);remain-=new
        clusters.append(sorted(g))
    assert sorted(clusters)==sorted(pairs["clusters"])
    mass={0:1}
    for g in clusters:
        z=sum(outcomes[j]-.5 for j in g)
        new=defaultdict(float)
        for k,p in mass.items():
            new[k+z]+=p/2
            new[k-z]+=p/2
        mass=new
    exact=sum(p for k,p in mass.items() if k>=sum(outcomes)-len(outcomes)*.5)
    assert abs(exact-out["primary"]["p"])<(.01 if len(clusters)>18 else 1e-10)
    totals={}
    for tag in ("14","3","same_entry"):
        values=defaultdict(list)
        for i,j,neg,w in load("cross_"+tag+".json"):
            a,p=rows[i],rows[j]
            assert a.repo!=p.repo and a.uid==p.uid and a.kind!=p.kind
            s=[]
            for k in neg:
                r=rows[k]
                assert a.env==p.env==r.env and r.uid!=p.uid and p.repo==r.repo
                assert p.branch and p.branch==r.branch and p.kind==r.kind and p.event==r.event
                assert a.end<min(p.day,r.day) and abs(p.day-r.day)<=(3 if tag=="3" else 14)
                if tag=="same_entry":assert a.event==p.event
                s.append(.5 if dist(i,j)==dist(i,k) else int(dist(i,j)<dist(i,k)))
            assert abs(mean(s)-w)<1e-12
            values[a.uid].append(w)
        assert abs(mean(mean(x) for x in values.values())-out[tag]["win"])<1e-12
        totals[tag]=sum(map(len,values.values()))
    report=dict(overlap_users=0,overlap_repos=0,checked=len(keys),p_exact=exact,cross_targets=totals)
    write("audit.json",report)
    print(report)
if __name__=="__main__":check()

