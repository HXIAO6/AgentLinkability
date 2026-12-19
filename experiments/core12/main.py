"""冻结的单一主实验。相似度仅取数值轨迹，不接触谁来自哪里。"""
from pool12 import *
from construct import validate
from math import sqrt
import numpy as np
def representation(seq):
    validate(seq)
    # 四类信号共同参加一次打分。常见词由实际输入值及返回文本提取。
    v=[Counter() for _ in range(4)]
    prev=-1
    for tool,arg,out in seq:
        v[0][tool]+=1
        if prev!=-1:v[1][prev,tool]+=1
        prev=tool
        v[2].update((tool,k) for k in arg)
        v[3].update((tool,k) for k in out)
    return {(i,k):sqrt(cnt/sum(c.values())) for i,c in enumerate(v) for k,cnt in c.items()}
def score(x,y):
    if len(x)>len(y):x,y=y,x
    return round(sum(v*y.get(k,0) for k,v in x.items())/sqrt(sum(v*v for v in x.values())*sum(v*v for v in y.values())),12)
def main():
    ts=load('questions.json')
    rows={v[0]:v for v in load('rows.json')}
    ids={k for i,j,other in ts for k in [i,j,*other]}
    x={int(k):representation(s) for k,s in load('traces.json').items() if int(k) in ids}
    groups={};out=[];users=defaultdict(list)
    # 账号与项目都可能造成数据重复，把连通的所有人视为一个统计单位。
    def find(k):
        groups.setdefault(k,k)
        while groups[k]!=k:
            groups[k]=groups[groups[k]];k=groups[k]
        return k
    for i,j,others in ts:
        user=rows[i][1]
        assert user==rows[j][1]
        for k in [i,j,*others]:
            assert rows[i][2]==rows[k][2] and rows[i][3]==rows[k][3] and rows[i][8]==rows[k][8]
            groups[find(('u',rows[k][1]))]=find(('r',rows[k][2]))
        p=score(x[i],x[j])
        neg=[]
        for k in others:
            assert rows[k][1]!=user and rows[k][10]==rows[j][10]!=rows[i][10]
            assert rows[k][4]==rows[j][4] and abs(rows[k][5]-rows[j][5])<=30
            assert rows[i][6]<min(rows[k][5],rows[j][5])
            neg.append(score(x[i],x[k]))
        w=sum(int(p>q)+.5*int(p==q) for q in neg)/len(neg)
        users[user].append(w)
        out.append([p,neg,w])
    save('scores.json',out)
    grouped=defaultdict(list)
    for u,z in users.items():grouped[find(('u',u))].append(float(np.mean(z)))
    bins=list(grouped.values())
    n=len(bins)
    assert n>0
    vals=np.array([sum(g) for g in bins])
    sizes=np.array(list(map(len,bins)))
    rng=np.random.default_rng(1212)
    # 整组重抽并按账号数归一化。按簇整体翻转偏差，分批计算避免额外内存。
    draws=rng.integers(n,size=(10000,n))
    boot=vals[draws].sum(1)/sizes[draws].sum(1)
    dev=vals-.5*sizes
    ge=0
    for b in range(0,99999,1000):
        flip=rng.choice([-1,1],size=(min(1000,99999-b),n))
        ge+=int(((flip*dev).sum(1)>=dev.sum()-1e-12).sum())
    results=dict(actors=len(users),clusters=n,largest=int(max(sizes)),rate=float(vals.sum()/sizes.sum()),ci=np.quantile(boot,[.025,.975]).tolist(),p=(ge+1)/100000,coverage=len(users)>=100 and n>=30,ties=sum(int(p==q) for p,neg,w in out for q in neg),median_targets=float(np.median([len(z) for z in users.values()])))
    save('result.json',results);print(results)
if __name__=='__main__':main()
