"""只保留会话中真实出现的动作作为转移依据，未知情况留在开放类。"""
import re
from wild import convert
from rules import improved
from simulator import fit,Simulator,DOMAINS
from data import ROOT,read,store
import numpy as np

def realized(dialog,text):
    # 清理方式与离线提取对齐。生成端允许覆盖计划，实际换题不冒充具体意图。
    def clean(s):return re.sub(r"\s+","",s.lower())
    return improved(clean(text),clean(dialog[-2]["content"]+dialog[-1]["content"]))

def decision(model,r,j,answer,previous):
    if j>=2:return dict(reason="cap")
    if j and previous is None: raise ValueError("缺少上轮实际行为")
    if previous in (0,1):return dict(reason="stop",why="topic_boundary")
    # 仅第一轮按校准的历史延续率采样。分类后再追不接收身份或跨域意图偏好。
    q=bool(re.search(r"[?？]|请提供|能否补充|可以告诉我|如果你需要",answer[-100:]))
    rng=np.random.default_rng([r["seed"],j])
    return Simulator(model).step(DOMAINS[r["task"]],q,r["history"] if not j else [0,0],rng,previous)

def evaluate(sim,rows):
    observed=np.zeros(4)
    expected=np.zeros(4)
    n=0
    for g in rows:
        for day,d,c,q,t,s,f,u in g:
            if not c:continue
            n+=1
            observed+=[t>=2,2<=t<=5,f>=2,not 2<=t<=5 and 2<=f<=5]
            # 积分所有可能首追，不能用实际首追偷看再追结果。
            p=sim.distribution(d,q).sum(1)
            later=sum(p[k]*sim.distribution(d,False,k)[2:].sum() for k in range(2,8))
            delayed=sum(p[k]*sim.distribution(d,False,k)[2:6].sum() for k in (6,7))
            expected+=[p[2:].sum(),p[2:6].sum(),later,delayed]
    return dict(n=n,observed=observed.tolist(),expected=expected.tolist())

def train():
    rows=convert(read("labels.json"))
    model=fit(rows)
    store("model.json",model)
    # 来源间不绑定话术。按独立场次种子模拟动作，输出只用于核验状态机。
    sim=Simulator(model)
    rng=np.random.default_rng(505)
    samples=[]
    for i in range(240):
        h=sim.history(rng)
        for j in range(16):
            d=DOMAINS["EFGH"[j%4]]
            a=sim.step(d,False,h,rng)
            b=sim.step(d,False,[0,0],rng,a["action"]) if "action" in a else None
            samples.append([i,d,h,a,b])
    store("samples.json",samples)
    return max(v[0] for g in rows for v in g)

def external():
    from relabel import extract
    end=train()
    extra=convert(extract([5],alternate=True))
    start=min(v[0] for g in extra for v in g)
    rows=[[v for v in g if v[0]>end] for g in extra]
    store("later_rows.json",rows)
    result=dict(train_end=end,extra_start=start,**evaluate(Simulator(read("model.json")),rows))
    store("later.json",result)
    print(result)

if __name__=="__main__":external()

