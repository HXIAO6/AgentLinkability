"""从本地归档离线复算，不初始化模型提供商，不覆盖原结果。"""
from pathlib import Path
import tempfile
from hashlib import sha256
import numpy as np
from analyze import ROOT, MODES, TASKS, features, scores, review, evaluate, read, check


def verify():
    # 归档摘要额外覆盖采集结束后保存的分析脚本和评分输出。
    index = ROOT/"archive.json"
    if index.exists():
        for name, digest in read(index).items():
            check(sha256((ROOT/name).read_bytes()).hexdigest()==digest, "归档变动")
    records, visible, usage, duration = review()
    users = sorted({u for m,u,t in records})
    saved = read(ROOT/"analysis/report.json")
    check(usage==saved["usage"] and duration==saved["seconds"], "汇总不符")
    arr = np.array([scores(np.array([[features(visible[records[m,u,t]["sid"]]) for u in users]
                                    for t in TASKS])) for m in MODES])
    with tempfile.TemporaryDirectory(dir=".tmp") as temp:
        again = evaluate(arr,Path(temp))
        for key,value in again.items():
            check(saved[key]==value,"统计不符")
        with np.load(Path(temp)/"arrays.npz") as new, np.load(ROOT/"analysis/arrays.npz") as old:
            for key in new.files:
                np.testing.assert_array_equal(new[key],old[key])
    print("PASS",len(records),sum(map(len,visible.values())),usage["total_tokens"])


if __name__=="__main__":
    verify()
