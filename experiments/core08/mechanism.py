"""仅解释既有结果，按原四元组去除或保留一组信息，不重新筛样。"""
from prepare import read,load,put
from score import feature,win
import numpy as np

def decompose(obs,records):
    groups={"frequency":list(range(14)),"repeat":[14],"count":[15],"diversity":[16]}
    masks={"full":list(range(17))}
    for key,idx in groups.items():
        masks[key]=idx
        masks["drop_"+key]=[i for i in range(17) if i not in idx]
    vectors={i:feature(obs[str(i)],14) for row in records for i in row[:4]}
    output={}
    for name,m in masks.items():
        def d(i,j):return round(float(np.abs(vectors[i][m]-vectors[j][m]).mean()),12)
        lines=[]
        for a,b,p,q,old in records:
            gap=round(d(a,q)+d(b,p)-d(a,p)-d(b,q),12)
            w=win(gap,0)
            if name=="full":assert old==w
            # 分别只给其中一个历史，去掉联合一一对应的限制。
            left,right=win(d(a,q),d(a,p)),win(d(b,p),d(b,q))
            lines.append([gap,w,left,right])
        z=np.array(lines)
        output[name]=dict(n=len(z),wins=int(sum(z[:,1]==1)),ties=int(sum(z[:,1]==.5)),rate=z[:,1].mean(),one_history=z[:,2:].mean(),records=lines)
    return output
if __name__=="__main__":
    for name,obs,rec in [("06",read("observer.json"),read("swap.json")),("07",load("observer.json"),load("paired.json")["records"])]:
        result=decompose(obs,rec)
        put("ablation"+name+".json",result)
        print(name,[(k,round(v["rate"],4),v["ties"],round(v["one_history"],4)) for k,v in result.items()])

