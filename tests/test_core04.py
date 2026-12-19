"""合成对话验证跨日隔离、无身份提示、真实会话接口和概率计算。"""
from pathlib import Path
import sys,json
import numpy as np
old=list(sys.path)
try:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/core04"))
    import dialogue
    from simulator import fit,Simulator,prompt
    from predict import evaluate
    from validate import oracle,mass
    from extract import label
finally:
    sys.path[:]=old

def row(day,d,t):
    return [day,d,1,0,t,0,0 if t>=2 else -1,1]

def test_isolation():
    # 同日不可互相预测，且下一日排除同领域；未来加入其他用户不能改变已做出的预测。
    g=[row(1,0,2),row(1,2,0),row(2,2,5)]
    a=evaluate([g],"main")[1]
    assert a==evaluate([g,[row(3,0,3)]],"main")[1]
    assert len(a[0])==1 and a[0][0][2]==1
    assert evaluate([[row(0,0,2),row(1,0,5)]],"main")[1]==[]

def test_intent():
    # 明确换题、纯改写、约束、核验、取舍和未知须独立留存。
    assert [label(s,"") for s in ["","换个话题","用表格","预算只有一千","确定吗","有备选吗","哦"]]==[0,1,6,2,4,3,7]

def test_oracle():
    # 没有个体差异时可分性严格为随机。等概率两类极端行为的异源碰撞率为一半。
    w=np.array([.5,.5])
    for p,auc in [([.45,.45],.5),([0.,1.],.75)]:
        a=mass(1,p)
        assert np.isclose(oracle(a,a,w),auc)

def test_play(monkeypatch):
    # 用本地替身贯穿三轮，确认发给生成端的内容没有来源、概率或种子。
    from agentlinkability.providers import Decision
    from types import SimpleNamespace
    model=fit([[row(0,1,2),row(1,2,3)]])
    for matrix in model["second"]:
        for counts in matrix:
            counts[0]=0
            counts[3]=1
    seen=[]
    def decide(self,messages,tools):
        seen.append(len(messages))
        return Decision(content="这是回复",finish_reason="stop")
    def realize(settings,dialog,state):
        x=str(prompt(dialog,state))
        assert "PRIVATE" not in x and "SECRET" not in x and "history" not in x
        return dict(text="还有呢",retries=0)
    monkeypatch.setattr(dialogue.OpenAICompatibleProvider,"decide",decide)
    monkeypatch.setattr(dialogue,"realize",realize)
    r=dict(task="E",seed=44,history=[1,1],sid="PRIVATE",user="SECRET")
    result=dialogue.play(None,r,SimpleNamespace(log=[],specs={}),
                         [dict(role="system",content="助手"),dict(role="user",content="推荐一款耳机")],model)
    assert seen==[2,4,6] and result["turns"][-1]["state"]["reason"]=="cap"

