"""只统计样本权重和复用程度。不分组计算攻击成绩，不更改实验。"""
from pool12 import *
def main():
    rows={v[0]:v for v in load("rows.json")}
    ts=load("questions.json")
    a=Counter(rows[i][1] for i,j,ns in ts)
    z=Counter();neg=Counter();repos=Counter();peers=defaultdict(set)
    for i,j,ns in ts:
        # 先均分到历史账号，再分给该账号每个目标，最后均分给不同账号候选。
        u=rows[i][1];w=1/len(a)/a[u]
        z[u]+=w;repos[rows[i][2]]+=w
        for k in ns:
            neg[rows[k][1]]+=w/len(ns);peers[rows[k][1]].add(u)
    stats=dict(max_anchor_weight=max(z.values()),max_repo_weight=max(repos.values()),max_negative_actor_weight=max(neg.values()),max_anchors_sharing_negative=max(map(len,peers.values())),total=sum(z.values()),two_or_more=sum(v>=2 for v in a.values()),five_or_more=sum(v>=5 for v in a.values()),ten_or_more=sum(v>=10 for v in a.values()))
    assert abs(stats['total']-1)<1e-10
    save("concentration.json",stats)
    print(stats)
if __name__=='__main__':main()
