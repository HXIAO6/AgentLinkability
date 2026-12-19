"""独立分解标注覆盖，核验匹配权重，并回放旧合成发言识别实际动作。"""
from crosscheck import cross,improved,label,re
from behavior import realized
from data import ROOT,read,store
from collections import Counter,defaultdict
import numpy as np,json

def breakdown():
    z=Counter()
    for v in cross("test").values():
        rows=v["messages"]
        for u,a,b in zip(rows,rows[1:],rows[2:]):
            if (u["role"],a["role"],b["role"])!=("usr","sys","usr"):continue
            dom={d for t,d,k,x in u["dialog_act"] if t!="General"}
            actions=[(t,k) for t,d,k,x in b["dialog_act"] if d in dom and t!="General"]
            if not actions:continue
            # 区分明确补条件、信息请求、选择。多标签计数不可相加。
            s,ctx=[re.sub(r"\s+","",v.lower()) for v in (b["content"],u["content"]+a["content"])]
            for kind in ("Request","Inform","Select"):
                if not any(t==kind and (kind=="Select" or k not in ("名称","none","源领域")) for t,k in actions):continue
                z[kind]+=1
                for name,fn in [("old",label),("new",improved)]:
                    z[name+kind]+=int(2<=fn(s,ctx)<=5)
    return z

def replay():
    # 上轮实际生成的合成消息仍在本机，仅汇总首追动作与计划是否一致。
    path=ROOT.parent/"core03/private"
    aliases={"调整":2,"比较":3,"核实":4,"细节":5,"表达":6,"其他":7}
    c=Counter()
    for r in json.loads((path/"plan.json").read_bytes()):
        data=json.loads((path/(r["sid"]+".json")).read_bytes())
        if len(data["turns"])<2:continue
        t=data["turns"][0]
        k=realized(data["dialog"][:2],t["generation"]["text"])
        c["n"]+=1
        c["diff"]+=int(aliases[t["state"]["kind"]]!=k)
        c["boundary"]+=int(k<2)
    return c

def matched():
    # 对每一严格正例直接检查同作者、不同仓库、不同日和不同首意图。独立按异人分组复算分数。
    from trace import feature
    data=[r for r in read("sessions.json") if r["models"]==["claude-opus-4-6"] and r["agents"]==["Claude Code"] and not r["bad"] and r["day"] and r["prompts"] and r["prompts"][0][1] not in (None,"other","unknown","")]
    x=np.array([feature([t for _,t in r["tools"]]) for r in data])
    scores=defaultdict(list)
    cache={}
    for strict,i,j,n,win in read("matched.json"):
        if not strict:continue
        a,b=data[i],data[j]
        goal=b["prompts"][0][1]
        assert a["u"]==b["u"] and a["d"]!=b["d"] and a["day"]<b["day"] and a["prompts"][0][1]!=goal
        if (i,goal) not in cache:
            groups=defaultdict(list)
            for k,r in enumerate(data):
                if r["day"]>a["day"] and r["d"]!=a["d"] and r["u"]!=a["u"] and r["prompts"][0][1]==goal:
                    groups[r["u"]].append(round(float(abs(x[i]-x[k]).mean()),12))
            w=np.array([1/len(v)/len(groups) for v in groups.values() for _ in v])
            cache[i,goal]=np.array([s for v in groups.values() for s in v]),w,len(groups)
        dist,w,count=cache[i,goal]
        pos=round(float(abs(x[i]-x[j]).mean()),12)
        assert n==count and abs(w@((dist>pos)+.5*(dist==pos))-win)<1e-10
        scores[a["u"]].append(win)
    means=[np.mean(v) for v in scores.values()]
    assert abs(np.mean(means)-read("trace.json")["True"]["win"])<1e-12
    return dict(positive_counts=sorted(map(len,scores.values())),above=int(sum(v>.5 for v in means)))
if __name__=="__main__":
    out=dict(tags=breakdown(),replay=replay(),strict=matched())
    print(out)
    store("checks.json",out)

