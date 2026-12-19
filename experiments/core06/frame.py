"""只看匹配资格，不看调用或结果。两个来源分别处理。"""
from source import *
from collections import Counter,defaultdict
def candidates():
    return [r for i in range(3) for r in read(f"s{i}.json")]
def frames(data):
    out=[]
    for i,r in enumerate(data):
        sid,idx,ok,task,u,typ,d,m,e,t,day,end,bad=r
        if idx!=0 or not ok or typ!="user" or bad or not all([d,task,u,m,t,day]):continue
        out.append((i,u,d,(m,e),t,day,end,task))
    return out
def swe():
    data=read("../core05/sessions.json")
    return [(i,r["u"],r["d"],(r["agents"][0],r["models"][0]),r["prompts"][0][1],r["day"],r["day"],i)
            for i,r in enumerate(data) if not r["bad"] and r["day"] and r["prompts"] and r["prompts"][0][1] not in (None,"other","unknown","") and len(r["agents"])==len(r["models"])==1 and r["agents"][0]!="unknown" and r["models"][0]!="<synthetic>"]
def match(rows,mode="cross",intent=False,days=14):
    # 正负目标同仓、同模型设置、同触发类别。锚点必须在两者开始日前完成。
    by=defaultdict(list)
    pool=defaultdict(list)
    for r in rows:
        i,u,d,m,t,day,end,task=r
        by[u,m].append(r)
        pool[d,m,t].append(r)
    for g in pool.values():
        if len({r[1] for r in g})<2:continue
        group=defaultdict(list)
        for r in g:group[r[1]].append(r)
        for i,u,d,m,t,day,end,task in g:
            # 每个异人只取最接近目标日的一场。
            neg=[min(lst,key=lambda v:(abs(v[5]-day),v[0])) for who,lst in group.items() if who!=u]
            neg=[v for v in neg if abs(v[5]-day)<=days and v[7]!=task]
            if not neg:continue
            for a in by[u,m]:
                if not a[6] or a[6]>=day or a[7]==task or (intent and a[4]==t):continue
                if (a[2]!=d)!=(mode=="cross"):continue
                others=[v[0] for v in neg if a[6]<v[5] and v[7]!=a[7]]
                if others:yield a[0],i,others,u,d
def coverage(rows,mode,intent):
    # 输出各仓库共用程度和单一账号可用机会。
    authors=set()
    repos=set()
    count=0
    used=set()
    for a,i,b,u,d in match(rows,mode,intent):
        count+=1
        authors.add(u);repos.add(d);used.update([a,i,*b])
    return [len(authors),len(repos),count,len(used)]
if __name__=="__main__":
    s=swe()
    a=candidates()
    g=frames(a)
    print(len(a),len(g),len(set(r[1] for r in g)),len(set(r[2] for r in g)),len(s),flush=True)
    for m in ["cross","within"]:
        for name,rows,flag in [("swe",s,True),("agent",g,False),("event",g,True)]:
            print(m,name,coverage(rows,m,flag),flush=True)

