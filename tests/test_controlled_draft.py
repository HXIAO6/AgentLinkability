"""受控请求仅作输入测试，全部离线。"""
import pytest
from agentlinkability import controlled_draft as d


def test_balanced():
    # 共享画像下至少有三位同组异人，同题中性条件对所有人一致。
    p, rows = d.generate(31415)
    assert (p, rows) == d.generate(31415)
    assert d.audit(p, rows)["requests"] == 128
    groups = {u["user"]: u["group"] for u in p}
    for task in d.BASE:
        subset = [r for r in rows if r["task"] == task]
        assert len({d.render(r, groups[r["user"]], "C0")["request"] for r in subset}) == 1
        for r in subset:
            assert set(d.render(r, groups[r["user"]], "M1")) == {"request", "summary"}


def test_reject():
    # 注入身份和调换题目都必须被拦下。
    p, rows = d.generate(31415)
    for bad in (rows[:-1], rows + rows[:1], [dict(rows[0], request="D01")]+rows[1:],
                [dict(rows[0], task="G")]+rows[1:]):
        with pytest.raises(ValueError):
            d.audit(p, bad)
