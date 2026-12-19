"""不改变任何分数，交接前独立核对出题规则、直接标识边界和样本复用。"""
from pool12 import *
from construct import validate
from names import known,prefixes
from extract import keys,vocab
from math import isclose
def main():
    rows={v[0]:v for v in load('rows.json')}
    traces={int(k):v for k,v in load('traces.json').items()}
    loss=set(map(int,load('loss.json')))
    assert set(traces).isdisjoint(loss) and set(traces)|loss==set(rows)
    seen=set()
    for i in range(505):
        for j,ids in load(f'where{i}.json')['groups']:
            seen.update(ids)
            assert set(map(int,load(f'labels{i}_{j}.json')['labels']))==set(ids)
    assert set(rows)-seen=={int(k) for k,v in load('loss.json').items() if v=='missing'}
    for seq in traces.values():validate(seq)
    ts=load('questions.json')
    scores=load('scores.json')
    assert len(scores)==len(ts)
    per=defaultdict(list);reuse=Counter();projects=Counter();history=set();targets=set()
    # 一条新任务只当一次正目标。不同账号候选可以复用，统计时整组处理。
    for (a,p,qs),(pos,neg,w) in zip(ts,scores):
        assert p not in targets and qs and len(qs)==len(neg)
        targets.add(p);history.add(a)
        x,y=rows[a],rows[p]
        assert x[1]==y[1] and x[10]!=y[10]
        assert len({rows[q][1] for q in qs})==len(qs)
        for q in qs:
            z=rows[q]
            assert x[1]!=z[1] and z[10]==y[10] and z[4]==y[4]
            assert abs(z[5]-y[5])<=30 and x[6]<min(y[5],z[5])
            for k in (2,3,8):assert x[k]==y[k]==z[k]
            for k in (7,11):assert len({x[k],y[k],z[k]})==3
            pr=[r[9] for r in (x,y,z) if r[9]]
            assert len(pr)==len(set(pr))
        assert isclose(w,sum(1 if pos>q else .5 if pos==q else 0 for q in neg)/len(neg))
        per[x[1]].append(w);reuse.update([a,p,*qs]);projects[x[2]]+=1
    assert isclose(sum(sum(g)/len(g) for g in per.values())/len(per),load('result.json')['rate'])
    # 公开总量和分布，不打印个体或工具值。记录精确的码表便于解释。
    save('dictionary.json',dict(tools=known,scopes=prefixes,keys=keys,vocab=vocab))
    report=dict(located=len(seen),history_sessions=len(history),distinct_targets=len(targets),reused_sessions=sum(n>1 for n in reuse.values()),max_reuse=max(reuse.values()),max_repo_targets=max(projects.values()),one_target_anchors=sum(len(g)==1 for g in per.values()),max_targets_per_anchor=max(map(len,per.values())),sessions_with_named_scope=sum(any(t>=1000 for t,a,b in traces[k]) for k in reuse),unknown_effort=sum(rows[k][3][1] is None for k in reuse),old_paper_overlap_sessions=len(set(reuse)&{v[0] for n,name in [(6,'eligible'),(7,'rows'),(8,'rows')] for v in json.loads((BASE.parent/f'core{n:02}/{name}.json').read_bytes())}))
    save('audit.json',report);print(report)
if __name__=='__main__':main()
