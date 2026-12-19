"""记录缺失及复用情况，验证查询范围和编号去重，不改变名单或评分。"""
from freeze import load,write,Row
from frame import candidates
from collect import PARTS
from collections import Counter,defaultdict
from source import info,L

def main():
    meta=candidates()
    lookup=load("lookup.json")
    assert len(set(r[0] for r in meta))==len(meta)
    assert len(lookup)==len(set(lookup.values()))
    rows={r[0]:Row(*r) for r in load("rows.json")}
    seen=defaultdict(list)
    counts=Counter()
    for i in PARTS:
        z=load(f"part{i}.json")
        n=info(L,i)[1]
        assert all(0<=a<a+b<=n and len(h)==64 for a,b,h in z["ranges"])
        for k,v in z["events"].items():
            seen[int(k)].append((i,*v))
    missing=set(rows)-set(seen)
    assert missing=={int(k) for k,v in load("loss.json").items() if v=="missing"}
    obs=load("observer.json")
    for idx,fragments in seen.items():
        if str(idx) not in obs:continue
        unique={}
        cursor=0
        for i,a,b,bad,calls in fragments:
            assert not bad and a==cursor
            cursor=b+1
            for cid,tool in calls:
                assert unique.setdefault(cid,tool)==tool
        assert [t for t in unique.values() if t>=0]==obs[str(idx)]
        counts["split"]+=int(len(fragments)>1)
    raw=load("plan.json")["pairs"]
    valid=[v for v in raw if all(str(i) in obs for i in v)]
    assert valid==[x[:4] for x in load("paired.json")["records"]]
    uses=Counter(i for x in valid for i in x)
    result=dict(parts=len(PARTS),split=counts["split"],missing_users=len({rows[i].uid for i in missing}),
       missing_repos=len({rows[i].repo for i in missing}),missing_flag=sum(bool(meta[i][2]) for i in missing),
       missing_pairs=len(raw)-len(valid),sessions=len(uses),max_reuse=max(uses.values()),
       models=dict(Counter(rows[a].env[0] for a,b,p,q in valid)),unknown_effort=sum(rows[a].env[1] is None for a,b,p,q in valid))
    print(result)
    write("quality.json",result)
if __name__=="__main__":main()

