"""三个独立日志视图。模型只能读取导出值，禁止从评测表补回已删除的信息。"""
import numpy as np
from itertools import groupby
from score import feature
from collections import Counter
# 序号与 Core06 白名单一致，读、写、命令、检索。
FAMILY=[0,2,1,1,3,3,3,1,2,2,2,3,1,1]

def alerts(seq):
    return [int(len(seq)>=50),int(any(len(list(g))>=5 for _,g in groupby(seq))),int(any(FAMILY[t]==1 for t in seq))]
def export(seq,mode):
    if mode=="raw":return list(seq)
    freq=Counter(seq)
    if mode=="counts":return [freq[k] for k in range(14)]
    assert mode=="minimal"
    f=Counter(FAMILY[k] for k in seq)
    return [sum(f[k]>=v for v in (1,5,20)) for k in range(4)]+alerts(seq)

def decode(x,mode):
    if mode=="minimal":return np.array(x,float),x[-3:],None
    if mode=="counts":
        n=sum(x)
        return np.r_[np.array(x)/max(n,1),min(1,np.log1p(n)/np.log(101)),np.count_nonzero(x)/14],[
            int(n>=50),None,int(any(v and FAMILY[k]==1 for k,v in enumerate(x)))],None
    # 有序视图可提取相邻转移分布，但原距离严格采用已冻结的17维。
    a=np.zeros((14,14))
    for u,v in zip(x,x[1:]):a[u,v]+=1
    return feature(x,14),alerts(x),a/max(1,len(x)-1)

def differences(a,b):
    x,_,u=a
    y,_,v=b
    d=np.abs(x-y)
    return np.r_[d,np.abs(u-v).sum()/2] if u is not None else d

def fit(x,y,w):
    # 每类各占一半训练权重。标准化、模型和阈值都不能接触测试标签。
    y=np.asarray(y,float)
    x=np.asarray(x,float)
    w=np.array(w,float)
    for v in (0,1):
        assert sum(y==v)
        w[y==v]*=.5/w[y==v].sum()
    mu=w@x
    scale=np.sqrt(w@((x-mu)**2))
    scale[scale<1e-9]=1
    z=np.c_[np.ones(len(x)),(x-mu)/scale]
    penalty=np.eye(z.shape[1])*.1
    penalty[0,0]=0
    b=np.zeros(z.shape[1])
    for _ in range(80):
        p=1/(1+np.exp(-np.clip(z@b,-35,35)))
        grad=z.T@(w*(p-y))+penalty@b
        h=z.T@((w*p*(1-p))[:,None]*z)+penalty
        b-=np.linalg.solve(h,grad)
        if np.max(abs(grad))<1e-10:break
    assert np.max(abs(grad))<1e-7
    return dict(mean=mu.tolist(),scale=scale.tolist(),coef=b.tolist())
def predict(model,x):
    b=np.array(model["coef"])
    return (b[0]+(np.asarray(x)-model["mean"])/model["scale"]@b[1:]).round(12)

