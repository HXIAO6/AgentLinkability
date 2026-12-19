"""事后检查概率差异在有限次抽样中的可见程度，不重新评分。"""
import json
import numpy as np
from core import ROOT,P
from analyze import read
from evaluate import store

def main():
    a=np.zeros((24,4))
    b=np.zeros_like(a)
    seed_counts=[]
    for r in read(P/"plan.json"):
        t=read(P/(r["sid"]+".json"))["turns"][0]
        if "state" not in t: continue
        v=t["state"]
        i,j=r["user"],"EFGH".index(r["task"])
        a[i,j]=v["p"]
        b[i,j]=1
        seed_counts.append([v["p"],v["u"]<v["p"]])
    # 固定实际首答条件，按各人可用机会数算抽样方差，忽略语言生成端随后主动收尾。
    n=b.sum(1)
    mask=n>0
    mu=a.sum(1)[mask]/n[mask]
    var=(a*(1-a)).sum(1)[mask]/n[mask]**2
    p,y=np.array(seed_counts).T
    # 每位用户的四题均值受独立抽样干扰；同一人跨任务的期望概率也可能受征询影响。
    out=dict(opportunities=n.tolist(),expected=p.sum(),sampled=y.sum(),sd_count=np.sqrt((p*(1-p)).sum()),
             range=[mu.min(),mu.max()],sd_between=mu.std(),rms_sampling=np.sqrt(var.mean()),
             no_follow=float(np.prod(1-a,axis=1).sum()))
    print(json.dumps(out))
    store(ROOT/"diagnose.json",json.dumps(out,indent=2).encode())

if __name__=="__main__": main()

