"""真实会话仅从通用工具序列计算相似度，匹配信息只参与构造评测集。"""
from data import read,store
from collections import Counter,defaultdict
import numpy as np
NAMES="read write edit notebookedit bash grep glob webfetch websearch task todowrite askuserquestion exitplanmode enterplanmode other".split()
def feature(seq):
    n=len(seq)
    counts=Counter(seq)
    repeat=sum(x==y for x,y in zip(seq,seq[1:]))/max(1,n-1)
    return [*[counts[k]/max(1,n) for k in NAMES],repeat,min(1,np.log1p(n)/np.log(101)),len(counts)/15]
def measure(rows):
    keep=[r for r in rows if r["models"]==["claude-opus-4-6"] and r["agents"]==["Claude Code"] and not r["bad"] and r["day"] and r["prompts"] and r["prompts"][0][1] not in (None,"other","unknown","")]
    x=np.array([feature([n for _,n in r["tools"]]) for r in keep])
    user,repo,day=np.array([[r[k] for k in ("u","d","day")] for r in keep]).T
    tasks=np.array([r["prompts"][0][1] for r in keep])
    results=dict(sessions=len(keep),authors=len(set(user)),zeros=int(sum(not r["tools"] for r in keep)))
    pairs=[]
    for strict in (True,False):
        scores=defaultdict(list)
        for i in range(len(keep)):
            # 目标都必须严格晚于锚点，正负例采用相同的任务、仓库筛选条件。
            pool=(day>day[i])&(tasks!=tasks[i])
            if strict:pool&=repo!=repo[i]
            positives=np.where(pool&(user==user[i]))[0]
            if not len(positives): continue
            sim=-np.abs(x-x[i]).mean(1).round(12)
            for j in positives:
                neg=np.where(pool&(tasks==tasks[j])&(user!=user[i]))[0]
                if not len(neg): continue
                y=sim[neg]
                wins=(sim[j]>y)+.5*(sim[j]==y)
                # 高活跃异人不能因会话数量多而支配分母。
                ids,inv=np.unique(user[neg],return_inverse=True)
                w=float(np.mean(np.bincount(inv,weights=wins)/np.bincount(inv)))
                pairs.append([strict,int(i),int(j),len(ids),w])
                scores[int(user[i])].append(w)
        z=np.array([np.mean(v) for v in scores.values()])
        results[str(strict)]=dict(n=len(z),pairs=sum(map(len,scores.values())),win=z.mean() if len(z) else None,
              interval=np.quantile(np.random.default_rng(505).choice(z,(3000,len(z))).mean(1),[.025,.975]).tolist() if len(z) else [])
    return results,pairs
if __name__=="__main__":
    a,b=measure(read("sessions.json"))
    print(a)
    store("matched.json",b)
    store("trace.json",a)

