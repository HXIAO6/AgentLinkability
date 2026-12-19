"""从合并计数抽样，语言模型仅负责将本次意图放进当前对话。"""
import json,re
import numpy as np
from history import ROOT,ask,TYPES
from urllib.request import build_opener
from agentlinkability.providers import _NoRedirect,OpenAICompatibleProvider,ModelError

def people():
    # 两份历史合成一个来源，随机无放回，少量历史向总体回缩。所有人共享稀有意图概率。
    train=np.load(ROOT/"counts.npy")[:,0]
    pop=train.sum(0)
    pool=pop.sum(0)
    profiles=[]
    for pair in np.random.default_rng(330).permutation(len(train))[:48].reshape(24,2):
        block=train[pair].sum(0)
        b=block.sum(0)
        probs=(b[3:]+8*pool[3:]/pool[1])/(b[1]+8)
        probs[:2]=pool[3:5]/pool[1]
        probs[2:]*=(1-probs[:2].sum())/probs[2:].sum()
        follow=[]
        for t in [0,2]:
            x=block[t:t+2].sum(0)
            y=pop[t:t+2].sum(0)
            # 保留本轮总体征询差异，来源只提供平滑后的共同偏移。
            offset=(x[1]-x[0]*y[1]/y[0])/(x[0]+8)
            for z in pop[t:t+2]:
                follow.append(float(np.clip(z[1]/z[0]+offset,0,1)))
        profiles.append(dict(follow=follow,short=float((b[2]+8*pool[2]/pool[1])/(b[1]+8)),intent=probs.tolist()))
    return sorted(profiles,key=lambda p:p["short"])

def policy(r,j,answer):
    # 每场独立随机种子，不复用同一用户的抽样序列。第三轮右截尾。
    if j==2: return dict(reason="cap")
    rng=np.random.default_rng([r["seed"],j])
    q=ask(answer)
    p=r["follow"][2*j+int(q)]
    u=float(rng.random())
    state=dict(question=q,p=p,u=u)
    if u>=p: return dict(**state,reason="stop")
    return dict(**state,reason="continue",kind=str(rng.choice(TYPES,p=r["intent"])),short=bool(rng.random()<r["short"]))

def prompt(dialog,state):
    hint={"核实":"确认影响决定的说法是否可靠","比较":"弄清两个可选方向的实际差别",
          "表达":"想换个更好用的呈现方式","细节":"追问某个细节或原因",
          "调整":"补充一个与原目标相容的实际要求","其他":"自然接着聊一个没解决的实际问题，也可以直接回应对方"}[state["kind"]]
    length="尽量在20字内，可用省略句" if state["short"] else "用一两句交代缘由，约21到60字"
    # 生成端只看合成的可见对话，不接触工具轨迹或画像。
    return [dict(role="system",content="你扮演正在咨询的普通中文用户。根据给定聊天记录，仅写下一条自然口语消息，不加角色名或引号。"
           "若助手在等必要信息，优先回答它。否则"+hint+"。围绕已有具体内容，已解答的问题不再问，不重复，不换任务，不编造事实，不指定工具或操作步骤，不改变原预算和人数。没有合理下文就只输出[结束]。"+length),
           dict(role="user",content=json.dumps(dialog,ensure_ascii=False))]

class TextOnly:
    # 同一网关与解码设置，移除用户端没有权限使用的工具字段。
    def __init__(self):
        self.client=build_opener(_NoRedirect())
    def open(self,req,timeout):
        body=json.loads(req.data)
        del body["tools"],body["tool_choice"]
        req.data=json.dumps(body,ensure_ascii=False).encode()
        return self.client.open(req,timeout=timeout)

def realize(settings,dialog,state):
    messages=prompt(dialog,state)
    bot=OpenAICompatibleProvider(settings,TextOnly())
    for retry in range(2):
        try:
            d=bot.decide(messages,[])
            break
        except ModelError as e:
            if retry or not e.retryable: return dict(error=e.code,retries=retry)
    s=(d.content or "").strip()
    item=dict(raw=s,usage=d.usage,retries=retry)
    if d.finish_reason!="stop" or not s: return dict(**item,error="SIM_EMPTY")
    if "[结束]" in s: return dict(**item,stop="satisfied")
    if len(s)>120 or any(s==m["content"] for m in dialog) or re.search(r"工具调用|调用工具|[a-z]+_(search|detail|reviews|compare|abstract|citations)|^助手[：:]",s):
        return dict(**item,stop="invalid")
    return dict(**item,text=s)

