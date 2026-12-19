"""事后诊断。固定已选配对，只检查空序列、时间窗和任务入口，不替代主统计。"""
from score import *

def main():
    rows={r[0]:Row(*r) for r in read("eligible.json")}
    seq={int(k):v for k,v in read("observer.json").items()}
    records={k:read(k+".json") for k in ("main","tight")}
    shared={rows[i].uid for i,j,g,w in records["tight"]}
    def check(k,allow):
        by=defaultdict(list)
        for i,j,g,w in records[k]:
            if allow(i,j,g):by[rows[i].uid].append(w)
        return dict(accounts=len(by),targets=sum(map(len,by.values())),win=float(np.mean([np.mean(v) for v in by.values()])) if by else None)
    out={"nonempty":check("main",lambda i,j,g:all(seq[t] for t in [i,j,*g])),
         "common14":check("main",lambda i,j,g:rows[i].uid in shared),
         "common3":check("tight",lambda i,j,g:True),
         "same_entry":check("main",lambda i,j,g:rows[i].event==rows[j].event),
         "fully_observed_branch":check("main",lambda i,j,g:bool(rows[i].branch)),
         "swap_wins":int(sum(r[-1] for r in read("swap.json")))}
    # 统计不共用账号的双向案例可达的贪心下限。排序仅按行号，忽略输赢。
    used=set()
    repos=set()
    for a,b,p,q,_ in sorted(read("swap.json"),key=lambda v:v[:4]):
        pair={rows[a].uid,rows[b].uid}
        if not (pair&used):
            used.update(pair)
            repos.add(rows[a].repo)
    out["disjoint_pairs"]=len(used)//2
    out["disjoint_repos"]=len(repos)
    print(out)
    store("sensitivity.json",out)
if __name__=="__main__":main()

