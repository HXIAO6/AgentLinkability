"""独立读取冻结结果。只打印汇总，不导出会话键，不拟合或调参。"""
from pathlib import Path
from collections import Counter
from itertools import combinations
from math import log1p
import json,numpy as np
root=Path('runs/controlled')
def read(k,name):
    return json.loads((root/f'core{k:02}'/(name+'.json')).read_bytes())
rows={k:{v[0]:v for v in read(k,'eligible' if k==6 else 'rows')} for k in (6,7,8)}
for i,j in combinations(rows,2):
    # 在已保存的开发池、复现候选池和验证候选池中核对。
    overlap=[len({v[c] for v in rows[i].values()} & {v[c] for v in rows[j].values()}) for c in (0,1,2)]
    print(i,j,'会话、账号、仓库重合',overlap)
    assert not any(overlap)
def check(history,target):
    # 只用元数据检查条件。未记录的推理配置不能当作确实一致。
    allrows=history+target
    assert len({(r[2],str(r[3]),r[8]) for r in allrows})==1 and allrows[0][8]
    assert max(r[6] for r in history)<min(r[5] for r in target)
    assert history[0][10]!=target[0][10]
    for g in (history,target):
        assert len({(r[10],r[4]) for r in g})==1 and g[0][10]!=-1
        assert max(r[5] for r in g)-min(r[5] for r in g)<=14
    for x,y in combinations(allrows,2):
        assert x[7]!=y[7] and not(x[9] and x[9]==y[9]) and x[11]!=y[11]
def feature(seq):
    # 重新实现17个纯工具统计，避免引入账号等字段。
    n=len(seq)
    return [seq.count(k)/max(1,n) for k in range(14)]+[sum(a==b for a,b in zip(seq,seq[1:]))/max(1,n-1),min(1,log1p(n)/log1p(100)),len(set(seq))/14]
def score(i,j):
    return round(-sum(abs(x-y) for x,y in zip(F[i],F[j]))/17,12)
def win(d):return .5 if d==0 else int(d>0)
F={int(k):feature(v) for k,v in read(7,'observer').items()}
wins=[]
for a,b,p,q,w in read(7,'paired')['records']:
    A,B,P,Q=[rows[7][i] for i in [a,b,p,q]]
    assert A[1]==P[1]!=Q[1]==B[1]
    check([A,B],[P,Q])
    z=win(round(score(a,p)+score(b,q)-score(a,q)-score(b,p),12))
    assert z==w
    wins.append(z)
print('双向',Counter(wins),sum(wins)/len(wins))
F={int(k):feature(v) for k,v in read(8,'observer').items()}
triples=read(8,'kept')
owners=Counter(rows[8][i][1] for i,j,g in triples)
pos,neg=[],[]
same=0
for i,j,g in triples:
    A,P=rows[8][i],rows[8][j]
    weight=1/len(owners)/owners[A[1]]
    pos.append((score(i,j),weight))
    for k in g:
        Q=rows[8][k]
        assert A[1]==P[1]!=Q[1]
        check([A],[P,Q])
        neg.append((score(i,k),weight/len(g)))
        same+=win(score(i,j)-score(i,k))*weight/len(g)
# 按加权正负对逐项比较，避开原实现的排序累计法。
auc=sum(w*v*win(a-b) for a,w in pos for b,v in neg)
ref=read(8,'report')['primary']
assert abs(auc-ref['auc'])<1e-10 and abs(same-ref['win'])<1e-10
print('正负对、AUC、组内胜率',len(pos),len(neg),auc,same)
# 利用原重放数组核对周占比及相邻周变动，没有重新生成随机数。
with np.load(root/'core10/simulation.npz') as d:
    x,y=d['truth'],d['noisy']
    assert (y[:,:,0]>=50).all()
    exact=x[:,1:]/x[:,:1]
    noisy=np.clip(y[:,:,1:]/y[:,:,:1],0,1)
    idx=[k for k in range(1,40) if k%4]
    truth=np.diff(exact,axis=0)[np.array(idx)-1]>=.05
    pred=np.diff(noisy,axis=1)[:,np.array(idx)-1]>=.05
    hit=(truth&pred).sum()
    vals=[abs(noisy-exact).mean(),hit/pred.sum(),hit/(len(y)*truth.sum())]
    print('正变动数、平均误差、精确率、召回率',truth.sum(),vals)
    u=read(10,'utility')
    assert np.allclose(vals,[u[k] for k in ['overall','precision','recall']])
print('核查通过')
