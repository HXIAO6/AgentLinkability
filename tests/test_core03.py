"""只用虚构输入检查多轮策略和权限边界。"""
import sys
from pathlib import Path
import json
from urllib.request import Request

before=list(sys.path)
try:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/core03"))
    from sim import policy,prompt,TextOnly
    from history import record
finally:
    sys.path[:]=before

def test_decision():
    # 同场可复现，助手征询改变概率，用户私有字段不可出现在提示。
    row=dict(user="PRIVATE",seed=19,follow=[0,1,0,1],short=1,intent=[0,0,0,0,0,1])
    assert policy(row,0,"已找到。")["reason"]=="stop"
    state=policy(row,0,"选哪一个？")
    assert state==policy(row,0,"选哪一个？") and state["short"]
    assert policy(row,2,"还有吗？")==dict(reason="cap")
    assert "PRIVATE" not in str(prompt([],state))

def test_segments():
    # 显式换题不能当作延续；缺失的助手回复也不算机会。
    chat=[("user","选耳机"),("assistant","多少预算？"),("user","400元"),
          ("assistant","推荐甲"),("user","换个话题")]
    assert record(chat)[:,:3].tolist()==[[0,0,0],[1,1,1],[1,0,0],[0,0,0]]
    assert not record(chat[:1]).any()

def test_text_only():
    # 替身接收请求以确认模拟用户端完全没有工具定义，无需联网。
    class Dummy:
        def open(self,req,timeout):
            return json.loads(req.data)
    x=TextOnly()
    x.client=Dummy()
    req=Request("https://example.invalid",data=b'{"tools":[1],"tool_choice":"auto","messages":[]}')
    assert x.open(req,3)=={"messages":[]}

