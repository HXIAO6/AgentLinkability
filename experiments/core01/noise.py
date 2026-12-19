"""事后诊断：相同可见输入的自然重复，不新发请求，不选取效果好的样本。"""
from itertools import combinations
from collections import Counter
import json
from analyze import read, PRIVATE, ROOT, plan, TASKS, MODES, write

rows = [r for r in read(PRIVATE/"plan.json") if r["mode"] in MODES]
seq = {}
dup = Counter()
for r in rows:
    session = read(PRIVATE/(r["sid"]+".json"))
    seq[r["sid"]] = [e["tool"] for e in session["result"]["events"]]
    # 参数仅由研究者用于判断是否原样重复；不保存参数或加入观察者。
    calls = [(c["name"], json.dumps(json.loads(c["arguments"]),sort_keys=True)) for c in session["tools"]]
    dup[r["task"]] += len(calls)-len(set(calls))

def compare(pairs):
    # 共享会话导致配对不独立，只报告描述性计数。
    return dict(n=len(pairs), changed=sum(seq[x]!=seq[y] for x,y in pairs),
                length_changed=sum(len(seq[x])!=len(seq[y]) for x,y in pairs))

out = {"duplicate_calls":dup}
for m in MODES:
    same = [(a["sid"],b["sid"]) for a,b in combinations(rows,2)
            if a["mode"]==b["mode"]==m and a["group"]==b["group"] and a["task"]==b["task"]
            and plan(a).messages()==plan(b).messages()]
    out[m] = compare(same)
    covered = {i for pair in same for i in pair}
    both = [(a["sid"],b["sid"]) for a in rows for b in rows
            if a["mode"]=="M0" and b["mode"]=="M1" and a["user"]==b["user"] and a["task"]==b["task"]
            and (a["sid"] in covered or b["sid"] in covered)]
    out["covered_"+m] = compare(both)
print(out)
write(ROOT/"analysis/noise.json",out)
