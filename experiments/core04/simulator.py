"""跨任务只共享从历史得到的继续概率，其他行为在当前情境重新抽取。"""
from pathlib import Path
import sys,json,re
import numpy as np
from fetch import ROOT

DOMAINS={"E":3,"F":2,"G":1,"H":4}
KINDS=["结束","换题","补充约束","取舍","核验","新事实","重述","开放"]
def fit(rows):
    # 首次响应联合统计长度与意图。再追轮没有下一句长度数据，不假设该长度与首追一致。
    first=np.zeros((8,2,8,2),int)
    second=np.zeros((8,8,8),int)
    histories=[]
    for g in rows:
        prior=[]
        saved=False
        for day,d,choice,q,t,s,f,unique in g:
            if not choice: continue
            first[d,q,t,s]+=1
            if f>=0: second[d,t,f]+=1
            h=[v[2] for v in prior if v[0]<day and v[1]!=d]
            if h and not saved:
                histories.append((len(h),sum(h)))
                saved=True
            prior.append((day,d,int(t>=2)))
    # 仅保留出现频次，删除来源对应关系。
    support,n=np.unique(histories,axis=0,return_counts=True)
    return dict(first=first.tolist(),second=second.tolist(),support=support.tolist(),weights=n.tolist())

def smooth(counts,parent):
    return (counts+8*parent)/(counts.sum()+8)

class Simulator:
    def __init__(self,model):
        self.first=np.array(model["first"])
        self.second=np.array(model["second"])
        self.support=np.array(model["support"])
        self.weights=np.array(model["weights"])/sum(model["weights"])
        self.cache={}
    def history(self,rng):
        # 只抽取历史机会、继续次数，不能把一个来源的文本、个人属性或固定选择带入会话。
        return self.support[rng.choice(len(self.weights),p=self.weights)].tolist()
    def distribution(self,d,q,previous=None):
        key=d,q,previous
        if key in self.cache: return self.cache[key]
        if previous is None:
            x=self.first
            base=x.sum((0,1))/x.sum()
            p=smooth(x[d,int(q)],smooth(x[d].sum(0),base))
        else:
            x=self.second
            base=x.sum((0,1))/x.sum()
            p=smooth(x[d,previous],smooth(x[:,previous].sum(0),base))
        self.cache[key]=p
        return p
    def probability(self,d,q,h):
        n,y=h
        assert 0<=y<=n
        return float((self.distribution(d,q)[2:].sum()*8+y)/(8+n))
    def step(self,d,q,h,rng,previous=None):
        p=self.distribution(d,q,previous)
        if previous is None:
            rate=self.probability(d,q,h)
            if rng.random()>=rate: return dict(reason="stop",p=rate)
            joint=p[2:].flatten()
            t,s=divmod(int(rng.choice(len(joint),p=joint/joint.sum())),2)
            return dict(reason="continue",p=rate,action=t+2,short=bool(s))
        t=int(rng.choice(len(p),p=p))
        if t<2: return dict(reason="stop",p=float(p[2:].sum()))
        return dict(reason="continue",p=float(p[2:].sum()),action=t,short=None)

def prompt(dialog,state):
    # 自然生成可拒绝不合理的动作。只传本次合成聊天和当前需求，不传概率或编号。
    hint={2:"有遗漏的现实限制时自然补充，不要改变原题明确条件。",3:"考虑当前选择还有什么取舍。",4:"对影响选择的说法有疑问时再确认。",5:"需要时问一项没说清的实际信息。",6:"按需要请求换个更易用的说法。",7:"按这段对话自然回应，不必再提出新要求。"}[state["action"]]
    length={True:"尽量不超过20字。",False:"可以交代缘由，用一两句说清楚。",None:""}[state["short"]]
    return [dict(role="system",content="扮演正在咨询的普通中文用户，仅写下一条口语消息，不加角色名。若对方提出澄清，按实际需要回应。"+hint+length+
            "不编造已有事实，不重复已经解答的问题，不指定工具，不改变任务。已经够用或不合情境就只输出[结束]。"),
            dict(role="user",content=json.dumps(dialog,ensure_ascii=False))]

def make_policy(model,task,history,seed):
    # 每场创建独立策略，历史只在首追时使用，后续依赖当场意图。场次种子须独立。
    sim=Simulator(model)
    previous=None
    def policy(r,j,answer):
        nonlocal previous
        if j==2: return dict(reason="cap")
        if j and previous is None: raise ValueError("缺失首追状态")
        q=bool(re.search(r"[?？]|请提供|能否补充|可以告诉我|如果你需要",answer[-100:]))
        state=sim.step(DOMAINS[task],q,history,np.random.default_rng([seed,j]),previous)
        previous=state.get("action")
        return state
    return policy

