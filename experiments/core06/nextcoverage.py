"""只核算未用账号是否足够支撑独立复现。不取新日志，不计分。"""
from design import *
if __name__=="__main__":
    data,rows=build()
    # 排除本轮轨迹窗口所有已出现账号与会话，即使之前未能入组也不纳入。
    seen=set()
    for i in range(75,185):
        seen.update(r[0] for r in read(f"log{i}.json"))
    accounts={r[4] for r in data if r[0] in seen}
    repos={r[6] for r in data if r[0] in seen}
    remaining=[r for r in rows if r.uid not in accounts]
    clean=[r for r in remaining if r.repo not in repos]
    out={}
    for name,sample in [("new_users",remaining),("new_users_repos",clean)]:
        out[name]=count(groups(sample,"cross",True,True))
        out[name+"_tight"]=count(groups(sample,"cross",True,True,3))
    print(out)
    store("nextcoverage.json",out)

