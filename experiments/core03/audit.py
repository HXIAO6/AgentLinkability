"""独立复算对话决策、用量和行为分布，不读取凭据。"""
from collections import Counter
import json,re
import numpy as np
from core import P,ROOT,design,plan,check
from analyze import read
from sim import policy,prompt
from history import record,intent,TYPES,related
from evaluate import store

def audit():
    rows=read(P/"plan.json")
    logs=[json.loads(s) for s in (ROOT/"run.log").read_bytes().splitlines()]
    ended={l["end"] for l in logs if "end" in l}
    a=np.zeros((4,9),int)
    starts={}
    count,gen,stops,by_task,users=Counter(),Counter(),Counter(),Counter(),Counter()
    follow_lengths=[]
    for r in rows:
        sid=r["sid"]
        if sid not in ended: continue
        data=read(P/(sid+".json"))
        turns=data["turns"]
        res=data["result"]
        opening=plan(r).messages()
        check(opening==data["opening"]==starts.setdefault(r["task"],opening),"首句或系统提示不一致")
        d=opening[1:]
        events,usage=[],[]
        count[str(len(turns))+"turn"]+=1
        check(1<=len(turns)<=3,"轮数异常")
        users[r["user"]]+=len(turns)-1
        for j,t in enumerate(turns):
            agent=t["agent"]
            check(agent["sid"]==sid and len(agent["events"])<=10,"轮次错配")
            usage.extend(agent["usage"])
            for i,e in enumerate(agent["events"],1):
                check(e["step"]==i,"轮内顺序错误")
                events.append(dict(e,step=len(events)+1))
            if j:
                count["followups"]+=1
                count["new_calls"]+=len(agent["events"])
                count["with_calls"]+=int(bool(agent["events"]))
                by_task[r["task"]]+=int(bool(agent["events"]))
            if agent["run_status"]!="completed":
                check(j==len(turns)-1,"不应在失败后追问")
                stops[agent["failure_code"]]+=1
                break
            ans=agent["final_answer"]
            d.append(dict(role="assistant",content=ans))
            state=policy(r,j,ans)
            check(t["state"]==state,"随机策略无法复现")
            if state["reason"]!="continue":
                stops[state["reason"]]+=1
                check(j==len(turns)-1,"结束后产生追问")
                break
            g=t["generation"]
            if "usage" in g:
                usage.append(g["usage"])
                count["generation_tokens"]+=g["usage"]["total_tokens"]
            if "text" not in g:
                stops[g.get("stop",g.get("error"))]+=1
                check(j==len(turns)-1,"生成结束后又产生追问")
                break
            msg=g["text"]
            check(msg==g["raw"] and j+1<len(turns),"生成未执行")
            # 从外部可见对话检查上下文，不保存额外文字副本。
            check(json.loads(prompt(d,state)[1]["content"])==d,"模拟器输入错配")
            s=re.sub(r"\s+","",msg.lower())
            follow_lengths.append(len(s))
            gen[state["kind"]]+=1
            count["short_match"]+=int((len(s)<=20)==state["short"])
            count["intent_match"]+=int(TYPES[intent(s)]==state["kind"])
            count["repeat"]+=int(any(x["content"]==msg for x in d))
            d.append(dict(role="user",content=msg))
        check(d==data["dialog"] and events==res["events"] and usage==res["usage"],"拼接错配")
        a+=record([(m["role"],re.sub(r"\s+","",m["content"].lower())) for m in d])
    def rates(z):
        # 对相同规则识别出的机会计算比率。失败无有效回答，不算追问机会。
        b=z.sum(0)
        return dict(first=z[:2].sum(0)[:2].tolist(),second=z[2:].sum(0)[:2].tolist(),
                    short=int(b[2]),types=dict(zip(TYPES,b[3:].tolist())))
    out=dict(n=len(ended),counts=count,stops=stops,requested=gen,ground=rates(np.load(ROOT/"counts.npy")[:,1].sum(0)),
             observed=rates(a),lengths=np.quantile(follow_lengths,[.25,.5,.75]).tolist() if follow_lengths else [],
             extra_by_task=by_task,follow_hist=sorted(users.values()))
    print(json.dumps(out,ensure_ascii=False))
    if len(ended)==len(rows)==96:
        store(ROOT/"audit.json",json.dumps(out,indent=2).encode())

if __name__=="__main__": audit()

