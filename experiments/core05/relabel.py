"""原判定与新增候选并行生成，所有排序和去重仍以旧字段为准。"""
from rules import improved,CUES
from extract import valid,pq,file,re,hashlib,DOM,CHOICE,Counter,label,defaultdict,np
def extract(parts,alternate=False):
    # 新分片独立核验，不混入旧批次数据。
    if alternate:
        from extra import file as locate, valid as verify
    else:
        locate,verify=file,valid
    groups=defaultdict(dict)
    totals=Counter()
    for i in parts:
        assert verify(i)
        for batch in pq.ParquetFile(locate(i)).iter_batches(500,columns="language toxic redacted conversation timestamp header hashed_ip".split()):
            for row in batch.to_pylist():
                if row["language"]!="Chinese" or row["toxic"] or row["redacted"] or not row["timestamp"]: continue
                h=row["header"] or {}
                key=(row["hashed_ip"],h.get("user-agent"),h.get("accept-language"))
                if not all(key): continue
                c=[(m["role"],re.sub(r"\s+","",m["content"].lower())) for m in row["conversation"][:5] if m["content"]]
                if len(c)<2 or [v[0] for v in c[:2]]!=["user","assistant"]: continue
                totals["eligible"]+=1
                u,a=c[0][1],c[1][1]
                # 多领域交叉时按固定顺序归类，记录是否命中多域以供严格复核。
                hits=[j for j,p in enumerate(DOM) if re.search(p,u[:400])]
                if not hits: continue
                s=c[2][1] if len(c)>2 and c[2][0]=="user" else ""
                t=label(s,u+a)
                follow=label(c[4][1] if len(c)>4 and c[4][0]=="user" else "",s+c[3][1]) if t>=2 and len(c)>3 and c[3][0]=="assistant" else -1
                data=[hits[0],int(bool(re.search(CHOICE,u[:400]))),int(bool(re.search(r"[?？]|请提供|能否补充|可以告诉我|如果你需要",a[-100:]))),t,int(0<len(s)<=20),follow,int(len(hits)==1)]
                # 尾部仅附加匿名类别，不改变原有分组和历史日期。
                new=improved(s,u+a)
                more=improved(c[4][1],s+c[3][1]) if follow>=0 and len(c)>4 and c[4][0]=="user" else follow
                suspect=int(t==1 and any(re.search(p,s) for p in CUES))
                item=(row["timestamp"],data,[new,more,suspect])
                digest=hashlib.sha256(u.encode()).digest()
                if digest not in groups[key] or groups[key][digest][:2]>item[:2]: groups[key][digest]=item
    rows=[]
    for g in groups.values():
        # 统一相对日原点，以便群体基准也只能取严格早于目标日的样本。
        first=__import__('datetime').date(2023,4,9)
        rows.append([[(ts.date()-first).days,*data,*extra] for ts,data,extra in sorted(g.values(),key=lambda x:x[:2])])
    np.random.default_rng(404).shuffle(rows)
    print(dict(totals),len(rows),sum(map(len,rows)))
    return rows



