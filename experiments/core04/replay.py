"""离线从分片重建计数、时间预测与行为轨迹，核验存档。"""
from pathlib import Path
import json,hashlib,platform
import numpy as np
import pyarrow,requests
from fetch import ROOT
from extract import extract
from predict import evaluate
from validate import validate
def read(name):
    return json.loads((ROOT/name).read_bytes())

def main():
    rows=extract(range(5))
    assert rows==read("rows5.json")
    for mode in ("main","single","all"):
        stats,data=evaluate(rows,mode)
        assert stats==read("predict.json")[mode] and data==read(mode+".json")
    # 用直接逐来源求均值的办法复算主统计量，核对字段和权重。
    for k in [0,1]:
        delta=np.mean([np.mean([(v[3+k]-v[6+k])**2-(v[3+k]-v[9+k])**2 for v in g]) for g in read("main.json")])
        assert abs(delta-read("predict.json")["main"][["decision","continue"][k]]["gain"])<1e-12
    for key,value in validate(rows).items():
        # 任务数作为字典键写到 JSON 后变为字符串，统一序列化后比较。
        assert json.loads(json.dumps(value))==read(key+".json")
    print(platform.python_version(),np.__version__,pyarrow.__version__,requests.__version__,"verified")

if __name__=="__main__": main()


