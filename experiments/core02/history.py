"""只在本机提取历史表达代理，不落盘任何可逆映射或对话。"""
import json
import re
from collections import defaultdict
from hashlib import sha256
import numpy as np
import pyarrow.parquet as pq
from source import ROOT, PIN, valid

NAMES = ["length","follow","numeric","verify","compare","detail","brief","format"]
PATTERNS = [r"\d",r"核实|验证|依据|证据|来源|参考文献|出处|准确|可靠|可信|确认|检查|引用",
            r"比较|对比|优缺点|区别|差异|不同方案|备选|优劣|哪个好|哪种|分别",
            r"详细|具体|解释|阐述|深入|分析|说明|举例|步骤|为什么|展开|举个例",
            r"简短|简洁|简明|精简|简要|一句话|只要|只需|直接给|不要解释|简述",
            r"表格|列表|分点|条目|格式|分条|大纲|markdown|列出"]


def mid(x):
    # 处理大量相同的零频率值。
    s = np.sort(x)
    return s.searchsorted(x)+s.searchsorted(x,"right")


def main():
    p = next(f for f in [ROOT/"source/verified.parquet",ROOT/"source/wild.parquet"] if valid(f))
    f = pq.ParquetFile(p)
    groups = defaultdict(dict)
    count = 0
    for batch in f.iter_batches(500,columns=["language","toxic","redacted","conversation","timestamp","header","hashed_ip"]):
        for r in batch.to_pylist():
            if r["language"]!="Chinese" or r["toxic"] or r["redacted"] or not r["timestamp"]:
                continue
            hd = r["header"] or {}
            key = (r["hashed_ip"],hd.get("user-agent"),hd.get("accept-language"))
            messages = [v["content"] for v in r["conversation"] if v["role"]=="user" and v["content"]]
            if not all(key) or not messages:
                continue
            text = re.sub(r"\s+","",messages[0].lower())
            if not text:
                continue
            count += 1
            features = [len(text),int(len(messages)>1),*[int(bool(re.search(pat,text))) for pat in PATTERNS]]
            digest = sha256(text.encode()).digest()
            entry = (r["timestamp"],features)
            if digest not in groups[key] or entry < groups[key][digest]:
                groups[key][digest] = entry
    halves = []
    for g in groups.values():
        if len(g)>=10:
            x = np.array([z for _,z in sorted(g.values())])
            halves.append([part.mean(0) for part in np.array_split(x,2)])
    if len(halves)<16:
        raise ValueError("历史不足")
    a = np.array(halves)
    np.random.default_rng(1202).shuffle(a)
    stats = dict(rows=f.metadata.num_rows, eligible=count, groups=len(groups), histories=len(a),
                 unique=sum(len(g) for g in groups.values() if len(g)>=10), sha=PIN, fields={})
    for i,name in enumerate(NAMES):
        u,v = a[:,:,i].T
        corr = float(np.corrcoef(mid(u),mid(v))[0,1]) if u.std()*v.std() else None
        stats["fields"][name] = dict(mean=float(u.mean()), rho=corr,
                    quartiles=np.quantile(u,[.25,.5,.75]).tolist(), nonzero=int(sum(u>0)))
    with (ROOT/"history.json").open("x",encoding="utf8") as out:
        json.dump(stats,out,indent=2)
    with (ROOT/"halves.npy").open("xb") as out:
        np.save(out,a)
    print(stats)


if __name__=="__main__":
    main()
