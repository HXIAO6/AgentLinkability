"""只用合成数据检查习惯分析，不接触正式批次。"""
import numpy as np
from agentlinkability import habits as h


def test_cues():
    # 检查词界及大小写，避免词内误命中。
    assert h.cues("VERIFY options in detail, briefly") == [1, 1, 1, 1]
    assert h.cues("shortage of optional materials") == [0, 0, 0, 0]


def test_train_rank():
    # 并列取中点，新极值不能改变拟合分布。
    train = np.array([[[1], [2], [2], [3]]])
    q = np.array([[[0], [2], [4]]])
    np.testing.assert_allclose(h.percentile(train, q).ravel(), [0, .5, 1])


def test_stability():
    # 四域一致时完全相关；反转一个域后，三正三负相抵。
    x = np.tile(np.arange(10)[None, :, None], (4, 1, 1))
    np.testing.assert_allclose(h.correlations(x), 1)
    x[0] = x[0, ::-1]
    assert abs(h.correlations(x).mean()) < 1e-12


def test_design():
    # 检查对称性和零调用处理。
    a, b = np.array([.1, .2]), np.array([.4, .7])
    np.testing.assert_allclose(h.design(a, b), h.design(b, a))
    assert h.traits([]) == [0]*6
