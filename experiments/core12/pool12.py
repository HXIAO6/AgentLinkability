"""从全量元数据构造跨任务候选池，保留合格备选历史以应对工具返回缺失。"""
from reader import *
from design import build,distinct
def save(name,obj):
    p=BASE/name
    b=json.dumps(obj,ensure_ascii=False,sort_keys=True).encode()
    if not p.exists():p.write_bytes(b)
    assert p.read_bytes()==b
def load(name):return json.loads((BASE/name).read_bytes())
def main():
    data,rows=build()
    # 同一账号的历史与目标必须跨类。同一项目、分支、环境的不同账号给出负例。
    hist=defaultdict(list);buckets=defaultdict(list)
    for v in rows:
        if not v.branch or v.kind<0 or v.template is None or not v.end:continue
        if any(x in str(v.event).lower() for x in ['bot','workflow','auto','api_call']):continue
        block=(v.repo,v.branch,v.env)
        hist[block,v.uid].append(v)
        buckets[block,v.kind,v.event].append(v)
    needed=set();owners=set();targets=set()
    for (block,kind,event),g in buckets.items():
        if len({v.uid for v in g})<2:continue
        for p in g:
            neg=[q for q in g if q.uid!=p.uid and abs(p.day-q.day)<=30 and distinct(p,q)]
            if not neg:continue
            hs=[a for a in hist[block,p.uid] if a.kind!=kind and a.end<p.day and distinct(a,p) and any(a.end<q.day and distinct(a,q) for q in neg)]
            if not hs:continue
            owners.add(p.uid);targets.add(p.i)
            needed.update(v.i for v in [p,*neg,*hs])
    keep=[v for v in rows if v.i in needed]
    save('rows.json',[list(v.__dict__.values()) for v in keep])
    save('lookup.json',{data[v.i][0]:v.i for v in keep})
    print(len(rows),len(owners),len(targets),len(keep),len({v.repo for v in keep}),flush=True)
if __name__=='__main__':main()
