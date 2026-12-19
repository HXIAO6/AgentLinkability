"""每个测试会话的日志先按已核验的Core07规则拼接，再按冻结名单取样。"""
from prepare import get as load,put as write
from fetch08 import PARTS
from collections import Counter
def assemble():
    # 跨片记录按原始编号连续性拼接。与旧窗口相接的会话已通过来源去重排除。
    raw={}
    totals=Counter()
    for i in PARTS:
        part=load(f"part{i}.json")
        totals["rows"]+=part["rows"]
        totals["selected_groups"]+=len(part["groups"])
        totals["range_bytes"]+=sum(x[1] for x in part["ranges"])
        for k,(start,end,bad,calls) in part["events"].items():
            idx=int(k)
            x=raw.setdefault(idx,[-1,False,[]])
            x[1]|=bad or start!=x[0]+1
            x[0]=end
            x[2].extend(calls)
    out={}
    rejected={}
    for idx in load("lookup.json").values():
        if idx not in raw:
            rejected[idx]="missing"
            continue
        _,bad,calls=raw[idx]
        totals["raw"]+=len(calls)
        unique=dict(calls)
        totals["dedup"]+=len(unique)
        if bad or len(set(map(tuple,calls)))!=len(unique):rejected[idx]="invalid"
        elif not unique:rejected[idx]="no_named"
        else:
            out[idx]=[v for v in unique.values() if v>=0]
            totals["empty"]+=int(not out[idx])
            totals["generic"]+=len(out[idx])
    assert set(raw)<=set(load("lookup.json").values())
    write("observer.json",out)
    write("loss.json",rejected)
    return out,dict(totals,usable=len(out),loss=dict(Counter(rejected.values())))


