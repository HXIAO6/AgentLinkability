"""小样例直接枚举，独立检查实际实验中使用的快速算法。"""
import numpy as np
import pytest

from agentlinkability import pilot03b as b


def test_edit():
    # 逐格动态规划作为位算法的参照，包括超过一个机器字的序列。
    for x in ("", "abca", "xyz"*25):
        for y in ("", "ca", "xxx", "zyx"*26):
            costs = list(range(len(y)+1))
            for i, a in enumerate(x):
                row = [i+1]
                for j, c in enumerate(y):
                    row.append(min(row[-1]+1, costs[j+1]+1, costs[j]+(a != c)))
                costs = row
            assert b.distance(b.describe(x)[-1], len(x), y) == costs[-1]
            assert b.features(b.describe(x), b.describe(y)) == pytest.approx(
                b.features(b.describe(y), b.describe(x)))


def test_weights():
    # 同一身份出现两次仍不得进入异源对，另有一人未抽中。
    s = np.array([[1, 2, 0], [1, 2, 0], [0, 1, 3]])
    w = np.array([[2, 1, 0]])
    assert b.auc(s, w)[0] == pytest.approx((.25*2+.75)/3)
    assert b.auc(np.ones((3, 3)))[0] == .5
    assert b.auc(np.eye(3))[0] == 1


def test_relabel():
    # 独立重排两端后，对照直接重构矩阵。
    s = np.array([[1, 2, 0], [1, 2, 0], [0, 1, 3]])
    a, c = np.array([[1, 0, 2]]), np.array([[0, 2, 1]])
    assert b.permutation(s, a, c)[0] == pytest.approx(b.auc(s[a[0]][:, c[0]])[0])


def test_fit():
    # 常数列不能产生非有限值；正负类数量不同仍然等权。
    x = np.array([[0, 1], [0, 1], [1, 1]])
    _, _, beta = b.fit(x, np.array([False, False, True]))
    assert beta[1] > 0 and beta[2] == 0
    assert b.features(b.describe([]), b.describe([])) == [0]*8+[2]
