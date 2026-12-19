"""使用虚构样例核对新增行为、模拟器边界和跨仓库匹配。"""
import sys
from pathlib import Path
before=list(sys.path)
try:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/core05"))
    from rules import improved
    from behavior import decision,realized
    from playback import play
    # 标准库也含 trace 模块，用独立文件名加载以避开同名缓存。
    import runpy
    measure=runpy.run_path(str(Path(__file__).resolve().parents[1]/"experiments/core05/trace.py"))["measure"]
finally:
    sys.path[:]=before

def test_hidden_cues():
    # 不把明确换题和单纯要求排版改判为决策行为。
    assert [improved(t,"") for t in ["太贵了","再推荐一家","怎么证明","门票呢","换个话题，评分呢","用表格列出"]]==[2,3,4,5,1,6]

def test_observation():
    assert realized([{"content":"去杭州"},{"content":"住这里"}],"有早餐吗")==5
    assert decision({}, {},1,"",1)["reason"]=="stop"
    assert decision({}, {},2,"",None)["reason"]=="cap"

def test_matched():
    # 同日、同仓库和不同模型的候选不可混入严格正例。
    def sample(user,repo,day,t,name):
        return dict(models=["claude-opus-4-6"],agents=["Claude Code"],bad=False,day=day,
                    prompts=[[0,t,None]],tools=[[1,name]],u=user,d=repo)
    a=[sample(1,1,1,"test","read"),sample(1,2,2,"debug","read"),sample(2,3,2,"debug","edit"),
       sample(1,1,2,"debug","read"),sample(1,2,1,"debug","read")]
    a.append(dict(a[1],models=["other"]))
    r,_=measure(a)
    assert r["True"]["pairs"]==1 and r["True"]["win"]==1

