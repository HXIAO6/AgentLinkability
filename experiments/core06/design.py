"""预先按可观测环境构造匹配机会，评分模块拿不到账号与仓库名称。"""
from frame import *
from dataclasses import dataclass
@dataclass(frozen=True)
class Row:
    i:int
    uid:object
    repo:object
    env:tuple
    event:str
    day:int
    end:int
    task:object
    branch:object
    pr:object
    kind:object
    template:object

def build():
    g=candidates()
    branches=[r for i in range(3) for r in read(f"branch{i}.json")]
    tasks={x[0]:x[1:] for x in read("tasks.json")}
    out=[]
    for i,u,d,m,t,day,end,task in frames(g):
        if task not in tasks:continue
        repo,user,typ,custom,kind,dup=tasks[task]
        if custom or repo!=d or user!=u or typ!="user":continue
        b,pr,remote=branches[i]
        out.append(Row(i,u,d,(*m,remote),t,day,end,task,b,pr,kind,dup))
    return g,out
def from_swe():
    # 没有分支等字段，因此另行报告。
    return [Row(i,u,d,m,t,day,end,task,None,None,t,None) for i,u,d,m,t,day,end,task in swe()]

def distinct(a,b):
    return (a.task!=b.task and (not a.pr or a.pr!=b.pr) and
            (a.template is None or a.template!=b.template))
def groups(rows,mode="cross",semantic=False,known=False,gap=14,trigger=False):
    # 同目标仓库匹配。先匹配目标，再给每个目标选在两方之前结束的最近一条历史。
    sources=defaultdict(list)
    buckets=defaultdict(list)
    for r in rows:
        if semantic and (r.kind==-1 or r.template is None):continue
        sources[r.uid,r.env].append(r)
        if known and not r.branch:continue
        buckets[r.repo,r.env,r.event,r.branch,r.kind if semantic else None].append(r)
    for v in sources.values():v.sort(key=lambda a:(-(a.end or 0),a.i))
    for b in buckets.values():
        who=defaultdict(list)
        for r in b:who[r.uid].append(r)
        if len(who)<2:continue
        for pos in b:
            # 每个异人保留一条，避免提交次数本身成为评分权重。
            other=[]
            for u,lst in who.items():
                if u==pos.uid:continue
                best=min((z for z in lst if abs(z.day-pos.day)<=gap and distinct(pos,z)),
                         key=lambda z:(abs(z.day-pos.day),z.i),default=None)
                if best:other.append(best)
            if not other:continue
            for a in sources[pos.uid,pos.env]:
                if not a.end or a.end>=pos.day or not distinct(a,pos):continue
                if (mode=="cross")!=(a.repo!=pos.repo):continue
                if mode=="within" and a.branch!=pos.branch:continue
                if semantic and a.kind==pos.kind:continue
                if trigger and a.event==pos.event:continue
                neg=[z for z in other if a.end<z.day and distinct(a,z)]
                if neg:
                    yield a,pos,neg
                    break

def count(g):
    lis=list(g)
    return dict(users=len({a.uid for a,p,n in lis}),targets=len(lis),repos=len({p.repo for a,p,n in lis}),known=sum(bool(p.branch) for a,p,n in lis))
if __name__=="__main__":
    full,rows=build()
    results={}
    for k,rs in [("full",rows),("approx",[r for r in rows if 82000<=r.i<220000])]:
        print(k,len(rs),flush=True)
        for m in ("cross","within"):
            for sem,kn in [(False,False),(False,True),(True,False),(True,True)]:
                v=count(groups(rs,m,sem,kn))
                print(k,m,sem,kn,v,flush=True)
                results[str((k,m,sem,kn))]=v
    store("eligibility.json",results)

