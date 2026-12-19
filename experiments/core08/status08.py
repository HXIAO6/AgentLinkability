"""只取与会话同行的终态字段，单独保留运维效用标签。"""
from prepare import *
import project
from source import S
from collections import Counter
if __name__=="__main__":
    # 读取前保持原始文件行序。新列范围记录只写到此批次。
    project.store=lambda name,x:put("status_"+name,x)
    state=[]
    for i in range(3):
        t=project.project(S,i,["state"])
        assert len(t)==len(read(f"s{i}.json"))
        state.extend(t["state"].to_pylist())
    print(Counter(state))
    put("status.json",state)

