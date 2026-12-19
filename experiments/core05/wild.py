"""锁定原目标并核查两轮候选变化，所有增量只作探索性诊断。"""
from data import ROOT,read,store
from relabel import extract
from predict import evaluate
from collections import Counter
import json
def convert(rows):
    return [[[*v[:4],v[8],v[5],v[9],v[7]] for v in g] for g in rows]
def stats(rows):
    old=json.loads((ROOT.parent/"core04/rows5.json").read_bytes())
    assert [[v[:8] for v in g] for g in rows]==old
    c=Counter()
    for g in rows:
        for v in g:
            if not v[2]: continue
            if not any(w[2] and w[0]<v[0] and w[1]!=v[1] for w in g): continue
            c["n"]+=1
            c["old_"+str(v[4])]+=1
            c["suspect"]+=v[10]
            c["first_old"]+=int(2<=v[4]<=5)
            c["first_new"]+=int(2<=v[8]<=5)
            if v[8]!=v[4]: c["extra_"+str(v[8])]+=1
            c["late_old"]+=int(not 2<=v[4]<=5 and 2<=v[6]<=5)
            c["late_new"]+=int(not 2<=v[8]<=5 and 2<=v[9]<=5)
    assert c["n"]==264 and c["first_old"]==31
    new=convert(rows)
    a,b=evaluate(new,"main")
    store("new_scores.json",b)
    # 两轮累计标签只用于决策预测，不解释其余输出。
    for g in new:
        for v in g:
            if not 2<=v[4]<=5 and 2<=v[6]<=5:v[4]=v[6]
    late=evaluate(new,"main")[0]
    out=dict(counts=dict(c),first=a["decision"],both=late["decision"])
    print(out)
    store("wild.json",out)
if __name__=="__main__":
    rows=extract(range(5))
    store("labels.json",rows)
    stats(rows)

