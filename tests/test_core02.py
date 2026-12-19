"""验证只用合成向量的统计逻辑，不读取任何真实历史或凭据。"""
import sys
from pathlib import Path
import numpy as np

# 加载独立实验脚本后恢复搜索路径，避免影响旧测试。
before = list(sys.path)
try:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/core02"))
    from evaluate import estimate
    from core import plan
finally:
    sys.path[:] = before


def test_no_identifier():
    # 显式放入私有哨兵，检查模型侧只保留偏好摘要和统一任务。
    r = dict(user="PRIVATE",summary="希望解释理由。",group=1,task="G",levels=["SECRET"])
    messages = plan(r).messages()
    assert "PRIVATE" not in str(messages) and "SECRET" not in str(messages)
    assert messages[1]==plan(dict(r,summary="偏爱分点。")).messages()[1]


def test_within_group():
    # 仅存在组差异时，同层异人应完全不可区分。
    x = np.zeros((4,24,7))
    x[:,12:,:] = 1
    report,_ = estimate(x)
    assert report["macro"]==.5 and report["p"]==1 and not report["signal"]
    # 稳定个体数值为极端合成对照，检查置换方向与正负计数。
    x[:,:,0] = np.arange(24)/24
    report,_ = estimate(x)
    assert report["macro"]==1 and report["signal"]
    assert report["positive"]==144 and report["negative"]==1584
