"""在已经观察过的双向样本上解释最小化效果，模型仅由 Core06 的同项目配对训练。"""
from prepare import put,load,get
from views import export,decode,predict,differences
from minimize import release
from score import win
import numpy as np
def joint():
    pairs=load("paired.json")["records"]
    obs=load("observer.json")
    models=get("models.json")
    out={}
    for mode,m in models.items():
        visible={}
        for row in pairs:
            for i in row[:4]:
                x=obs[str(i)]
                if mode=="minimal":assert release(x)==export(x,mode)
                visible[i]=decode(export(x,mode),mode)
        gaps=[]
        for a,b,p,q,_ in pairs:
            d=np.array([differences(visible[i],visible[j]) for i,j in [(a,p),(b,q),(a,q),(b,p)]])
            scores=predict(m["link"],d)
            # 原始和无序视图分别用可见的原始特征。粗档视图按档位范围归一化。
            if mode=="minimal":fixed=-(d/np.array([3,3,3,3,1,1,1])).mean(1)
            else:fixed=-d[:,:17].mean(1)
            gaps.append([round(float(v[0]+v[1]-v[2]-v[3]),12) for v in [fixed.round(12),scores]])
        out[mode]=dict(gaps=gaps)
        for k,name in enumerate(["fixed","learned"]):
            w=[win(z[k],0) for z in gaps]
            out[mode][name]=dict(wins=w.count(1),ties=w.count(.5),rate=np.mean(w))
            print(mode,name,out[mode][name])
    put("joint.json",out)

if __name__=="__main__":joint()

