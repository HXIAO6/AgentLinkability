"""将对话动作标签与规则判断分开构建，按对话留存混淆计数。"""
from data import cross,store
from rules import label,improved
import re,numpy as np,sys
def check(split):
    counts=[]
    for v in cross(split).values():
        rows=v["messages"]
        m=np.zeros((2,2,2),int)
        for j in range(2,len(rows)):
            u,a,b=rows[j-2:j+1]
            if [x["role"] for x in (u,a,b)]!=["usr","sys","usr"]:continue
            domains={x[1] for x in u["dialog_act"] if x[0]!="General"}
            if not domains:continue
            # 真值只取前一用户域内的属性请求、选择或实质条件，排除名称复述。纯换域不计，社交收尾保留。
            acts=[x for x in b["dialog_act"] if x[0]!="General"]
            same=[x for x in acts if x[1] in domains]
            if acts and not same:continue
            y=int(any(t=="Select" or (t in ("Request","Inform") and k not in ("名称","none","源领域")) for t,d,k,val in same))
            s,ctx=[re.sub(r"\s+","",z.lower()) for z in (b["content"],u["content"]+a["content"])]
            for i,fn in enumerate([label,improved]):
                m[i,y,int(2<=fn(s,ctx)<=5)]+=1
        counts.append(m)
    a=np.array(counts)
    store(split+"_counts.json",a.tolist())
    for mat in a.sum(0):
        tn,fp,fn,tp=mat.ravel()
        print(split,mat.tolist(),tp/(tp+fp),tp/(tp+fn),fp/(fp+tn))
if __name__=="__main__":check(sys.argv[1])

