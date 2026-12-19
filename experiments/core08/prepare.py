"""只按元数据冻结未见同仓测试集，不读取新工具内容。"""
import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"core07"))
from freeze import build,groups,read,load,BASE as LAST,digest,save,OLD
BASE=LAST.parent/"core08"
def put(name,obj):
    save(BASE/name,json.dumps(obj,sort_keys=True).encode())
def get(name):return json.loads((BASE/name).read_bytes())
def prepare():
    data,rows=build()
    seen=set(read("pilot_ids.json"))
    for i in range(75,185):seen.update(r[0] for r in read(f"log{i}.json"))
    old=[r for r in data if r[0] in seen]
    users={r[4] for r in old}
    repos={r[6] for r in old}
    tasks={r[3] for r in old}
    for t,d,u,*_ in read("tasks.json"):
        if t in tasks:users.add(u);repos.add(d)
    for v in load("rows.json"):users.add(v[1]);repos.add(v[2])
    fresh=[r for r in rows if r.uid not in users and r.repo not in repos and r.task not in tasks]
    triple=[[a.i,p.i,[x.i for x in n]] for a,p,n in groups(fresh,"within",True,True)]
    need={k for i,j,n in triple for k in [i,j,*n]}
    assert not seen.intersection(data[i][0] for i in need)
    assert not set(load("lookup.json")).intersection(data[i][0] for i in need)
    put("triples.json",triple)
    put("rows.json",[list(r.__dict__.values()) for r in fresh if r.i in need])
    put("lookup.json",{data[i][0]:i for i in sorted(need)})
    put("pins.json",{str(p):digest(p) for p in [OLD/"archive.json",LAST/"archive.json",Path(__file__),Path(__file__).with_name("PLAN.md"),*[BASE/f for f in ["triples.json","lookup.json","rows.json"]]]})
    print(len(fresh),len(triple),len(need))
if __name__=="__main__":prepare()

