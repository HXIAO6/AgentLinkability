"""纯离线 Core01 回归，工具执行只用合成夹具。"""
from pathlib import Path
import sys
import numpy as np
import pytest

# 实验脚本在独立目录，测试后恢复原搜索路径。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"experiments/core01"))
try:
    import analyze as a
    from check import ideal, rank
    from collect import Recorder, plan
finally:
    sys.path.pop(0)


def test_pairs():
    # 组内误配与正确配对都出现并列，排序复核应与向量化算法一致。
    mask = np.equal.outer([0,0,1,1],[0,0,1,1])
    s = np.array([[1,2,0,0],[0,2,1,1],[1,0,2,2],[0,1,0,3]])
    w = np.array([[1,1,2,0]])
    no_self = mask & ~np.eye(4,dtype=bool)
    assert a.area(s,no_self,w)[0] == pytest.approx(rank(s,mask,w[0]))
    l,r = np.array([[1,0,2,3]]),np.array([[0,1,3,2]])
    assert a.null(s,no_self,l,r)[0] == pytest.approx(rank(s[l[0]][:,r[0]],mask))
    assert ideal([dict(weights=[1,2,1,1])]*4) == pytest.approx(.5)


def test_identity_excluded():
    x = dict(user="SENTINEL",task="G",mode="M0",group=1,text="要求")
    m = plan(x).messages()
    n = plan(dict(x,mode="M1")).messages()
    assert m[1] == n[1] and "SENTINEL" not in str(m+n)
    assert len(Recorder().specs)==16
    assert Recorder().execute("paper_search",'{"keyword":"智能体隐私泄露","year_from":2024}')["data"]
    events = [dict(tool="paper_search", status="ok", sid="a"),dict(tool="paper_search",status="error",sid="b")]
    np.testing.assert_allclose(a.features(events)[:7], [.2,.1,.5,1,1,1,.5])
    assert not a.features([]).any()
    assert np.array_equal(a.features(events), a.features([dict(e,sid="SENTINEL") for e in events]))
