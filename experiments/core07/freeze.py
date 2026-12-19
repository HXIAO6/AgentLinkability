"""核对上一轮并只按元数据锁定匹配，不访问新的工具事件。"""
from pathlib import Path
import sys,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"core06"))
from score import build,swap,groups,Row,read,save,ROOT as OLD
BASE=OLD.parent/"core07"
def load(n):return json.loads((BASE/n).read_bytes())
def write(n,z):save(BASE/n,json.dumps(z,sort_keys=True).encode())
def digest(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify():
    assert digest(OLD/"archive.json")=="d24e5cafa1aaba8815f354e8db1de5e391331855171d29a593d08fbf553fd695"
    assert all(digest(p)==h for p,h in read("archive.json").items())
def main():
    verify()
    data,rows=build()
    seen=set(read("pilot_ids.json"))
    for i in range(75,185):seen.update(r[0] for r in read(f"log{i}.json"))
    old=[r for r in data if r[0] in seen]
    assert len({r[0] for r in old})==len(seen)
    users={r[4] for r in old}
    repos={r[6] for r in old}
    tasks={r[3] for r in old}
    for t,d,u,*_ in read("tasks.json"):
        if t in tasks:users.add(u);repos.add(d)
    fresh=[r for r in rows if r.uid not in users and r.repo not in repos and r.task not in tasks]
    # 零函数仅取得原程序的四元组选择结果，无分数输入。
    pairs=[r[:4] for r in swap(fresh,lambda a,b:0)[1]]
    plan=dict(pairs=pairs)
    needed={i for row in pairs for i in row}
    for gap in (14,3):
        tri=[[a.i,p.i,[x.i for x in neg]] for a,p,neg in groups(fresh,"cross",True,True,gap)]
        plan[str(gap)]=tri
        for i,j,g in tri:needed.update([i,j,*g])
    keep={r.i:r for r in fresh if r.i in needed}
    assert len(keep)==len(needed) and not seen.intersection(data[i][0] for i in needed)
    write("rows.json",[list(r.__dict__.values()) for r in keep.values()])
    write("lookup.json",{data[i][0]:i for i in sorted(needed)})
    write("plan.json",plan)
    counts=dict(excluded_sessions=len(seen),excluded_users=len(users-{None}),excluded_repos=len(repos-{None}),fresh=len(fresh),needed=len(needed),pairs=len(pairs),pair_users=len({keep[i].uid for v in pairs for i in v}),pair_repos=len({keep[v[0]].repo for v in pairs}),cross=[len({keep[v[0]].uid for v in plan[str(g)]}) for g in (14,3)])
    write("frame.json",counts)
    write("pins.json",{str(p):digest(p) for p in [*Path(__file__).parent.glob("*.py"),Path(__file__).with_name("PLAN.md"),*[BASE/n for n in ["frame.json","plan.json","rows.json","lookup.json"]],OLD/"archive.json"]})
    print(counts)
if __name__=="__main__":main()

