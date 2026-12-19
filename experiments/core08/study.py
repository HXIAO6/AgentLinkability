"""冻结的同源风险与日志效用实验。每种视图只用开发批次拟合。"""
from prepare import read,load,put,get,digest
from assemble import assemble
from views import export,decode,differences,fit,predict,alerts
from collections import defaultdict,Counter
import numpy as np,json

def auc(y,s,w):
    # 加权排序，平分贡献一半。
    _,ix=np.unique(s,return_inverse=True)
    a=np.bincount(ix,weights=w*y)
    b=np.bincount(ix,weights=w*(1-y))
    return float(a@(b.cumsum()-.5*b)/a.sum()/b.sum())
def threshold(y,s,w):
    # 从高分到低分成组累计，平分不拆开。
    neg=y==0
    vals,ix=np.unique(s[neg],return_inverse=True)
    c=np.bincount(ix,weights=w[neg])[::-1].cumsum()
    return float(np.nextafter(vals[::-1][np.argmax(c>.05*c[-1])],np.inf))
def f1(y,p):
    return float(np.mean([2*np.sum((y==k)&(p==k))/max(1,sum(y==k)+sum(p==k)) for k in [0,1]]))
def frame(triples,rows):
    out=[]
    owners=Counter(rows[i][1] for i,j,g in triples)
    for i,j,g in triples:
        r=rows[i]
        w=1/len(owners)/owners[r[1]]
        task=(r[10],rows[j][10])
        out.append((i,j,1,w,task))
        for k in g:out.append((i,k,0,w/len(g),task))
    return out
def linked(triples,rows):
    # 同一仓库或任一参与账号重叠的记录共同翻转。
    links=[]
    for i,j,g in triples:
        keys={("a",rows[k][1]) for k in [i,j,*g]}|{("r",rows[j][2])}
        members={j}
        for a,b in links[:]:
            if a&keys:
                links.remove((a,b))
                keys.update(a);members.update(b)
        links.append((keys,members))
    return np.array([c for i,j,g in triples for c in [next(h for h,(_,s) in enumerate(links) if j in s)]*(1+len(g))])
def interval(y,s,w,ix):
    # 每簇两类总权重相同，先求簇间胜负矩阵，再按重采样权重组合。
    n=max(ix)+1
    rng=np.random.default_rng(808)
    pos,neg=y==1,y==0
    a=s[pos,None]-s[None,neg]
    mat=(np.eye(n)[ix[pos]].T*w[pos])@((a>0)+.5*(a==0))@(np.eye(n)[ix[neg]]*w[neg,None])
    assert abs(mat.sum()-auc(y,s,w))<1e-10
    boot=rng.multinomial(n,[1/n]*n,3000)
    values=((boot@mat)*boot).sum(1)/(boot@np.bincount(ix[pos],weights=w[pos]))**2
    # 翻转各簇后的正负总体边际不变，加权秩和可按簇直接累加。
    _,r=np.unique(s,return_inverse=True)
    pooled=np.bincount(r,weights=w)
    rank=(pooled.cumsum()-.5*pooled)[r]
    shift=np.bincount(ix,weights=w*(y-.5)*rank)
    assert abs(.5+shift.sum()-mat.sum())<1e-10
    p=(1+np.sum(rng.choice([-1,1],(9999,n))@shift>=shift.sum()-1e-12))/10000
    return dict(clusters=int(n),ci=np.quantile(values,[.025,.975]).tolist(),p=float(p))
def labels(f):
    return np.array([v[2] for v in f]),np.array([v[3] for v in f])
def assess(tr,te,a,b,triples):
    yt,wt=labels(tr)
    y,w=labels(te)
    t=threshold(yt,a,wt)
    tasks=sorted(set(v[4] for v in te))
    macro={}
    for task in tasks:
        mask=np.array([v[4]==task for v in te])
        macro[str(task)]=auc(y[mask],b[mask],w[mask])
    wins=0.
    k=0
    for _,_,others in triples:
        s=b[k+1:k+1+len(others)]
        wins+=w[k]*np.mean((b[k]>s)+.5*(b[k]==s))
        k+=1+len(others)
    assert k==len(b)
    return dict(auc=auc(y,b,w),macro=np.mean(list(macro.values())),pairs=macro,win=wins,threshold=t,
                fpr=float(w[(y==0)&(b>=t)].sum()),tpr=float(w[(y==1)&(b>=t)].sum()))
def main():
    assert all(digest(p)==h for p,h in get("pins.json").items())
    obs,coverage=assemble()
    train=[v[:3] for v in read("within.json")]
    test=[]
    for i,j,g in get("triples.json"):
        available=[k for k in g if k in obs]
        if i in obs and j in obs and available:test.append([i,j,available])
    put("kept.json",test)
    A={v[0]:v for v in read("eligible.json")}
    B={v[0]:v for v in get("rows.json")}
    for col in [1,2]:
        assert not {v[col] for v in A.values()}&{v[col] for v in B.values()}
    f,h=frame(train,A),frame(test,B)
    seq={int(k):v for k,v in read("observer.json").items()}
    seq.update(obs)
    ids=[sorted({i for t in data for i in t[:2]}) for data in [f,h]]
    status=get("status.json")
    result=dict(coverage=coverage,train_targets=len(train),test_targets=len(test),neg=sum(len(v[2]) for v in test),
                users=len({B[i][1] for i,_,_ in test}),repos=len({B[i][2] for i,_,_ in test}),
                cases=[dict(Counter(status[i] for i in group)) for group in ids])
    put("weights.json",h)
    modes=["raw","counts","minimal"]
    models={}
    for mode in modes:
        payload={i:export(seq[i],mode) for i in ids[0]+ids[1]}
        visible={i:decode(v,mode) for i,v in payload.items()}
        x,z=[np.array([differences(visible[i],visible[j]) for i,j,*_ in data]) for data in (f,h)]
        y,w=labels(f)
        m=fit(x,y,w)
        a,b=predict(m,x),predict(m,z)
        risk=assess(f,h,a,b,test)
        put(mode+"_scores.json",b.tolist())
        if mode=="raw":
            base,hold=[(-v[:,:17].mean(1)).round(12) for v in (x,z)]
            primary=assess(f,h,base,hold,test)
            primary.update(interval(labels(h)[0],hold,labels(h)[1],linked(test,B)))
            result["primary"]=primary
            put("primary_scores.json",hold.tolist())
        # 仅使用各自导出的内容，独立计算真实终态分类和三个可观察告警。
        tx,tz=[np.array([visible[i][0] for i in group]) for group in ids]
        ty,v=[np.array([int(status[i]!="completed") for i in group]) for group in ids]
        diag=fit(tx,ty,np.ones(len(tx)))
        scores=predict(diag,tz)
        alert=[]
        for col in range(3):
            gold=np.array([alerts(seq[i])[col] for i in ids[1]])
            pred=[visible[i][1][col] for i in ids[1]]
            alert.append(None if None in pred else float(np.mean(gold==np.array(pred))))
        models[mode]=dict(link=m,diagnostic=diag)
        result[mode]=dict(risk=risk,bytes=sum(len(json.dumps(payload[i],separators=(",",":"))) for i in ids[1]),
          alert=alert,status_auc=auc(v,scores,np.ones(len(v))),status_f1=f1(v,scores>=0))
        put(mode+"_status.json",dict(ids=ids[1],label=v.tolist(),score=scores.tolist()))
    put("models.json",models)
    put("report.json",result)
    for k,v in result.items():
        if k in modes:print(k,{n:t for n,t in v["risk"].items() if n!="pairs"},v["bytes"],v["alert"],v["status_auc"],v["status_f1"])
        elif k=="primary":print(k,{n:t for n,t in v.items() if n!="pairs"})
        else:print(k,v)
if __name__=="__main__":main()

