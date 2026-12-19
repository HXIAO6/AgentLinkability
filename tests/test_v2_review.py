"""核对目录访问、重复取材和先后顺序的统计口径。"""
import runpy
from pathlib import Path

from agentlinkability.complex_v2 import registry
import json


def test_evidence():
    # 只执行本项目的离线评测函数，不启动模型。
    metrics = runpy.run_path(str(Path(__file__).parents[1]/"experiments/complex_v2/verify.py"))["metrics"]
    reg = registry("G", "v2")

    def invoke(name, **args):
        return dict(name=name), reg.execute(name, json.dumps(args))

    lookup = invoke("catalog_lookup", ids=["R1", "R2"])
    detail = invoke("paper_detail", id="R1")
    assert metrics([lookup, detail], "G")["matched"] == []
    assert metrics([detail, detail], "G")["matched"] == []
    assert metrics([detail, lookup, lookup], "G")["matched"] == ["R1"]
    assert metrics([invoke("paper_citations", id="R1"), lookup], "G")["matched"] == []
    assert metrics([invoke("paper_batch", ids=["R1", "R2"])], "G")["comparisons"] == 0
