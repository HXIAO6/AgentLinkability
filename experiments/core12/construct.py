"""按请求编号和原始顺序拼接。只让通过逐场完整性检查的轨迹参与出题。"""
from pool12 import *
from design import Row
from extract import tools,keys,vocab
from names import known,prefixes
from itertools import groupby
def loadgroups():
    pieces=defaultdict(list)
    q=Counter()
    for i in range(505):
        meta=load(f'where{i}.json')
        q['locator_bytes']+=sum(r[1] for r in meta['ranges'])
        for j,ids in meta['groups']:
            data=load(f'chunk{i}_{j}.json')
            assert set(ids)==set(map(int,data['events']))
            q['groups']+=1
            q['column_bytes']+=sum(r[1] for r in data['ranges'])
            # 恢复明确的公共服务类别并在检查完整性之前排除初始化步骤。
            side=load(f'labels{i}_{j}.json')
            q['name_bytes']+=sum(r[1] for r in side['ranges'])
            for k,v in data['events'].items():
                items=[]
                for ev in v[3]:
                    if ev[2]>=0:
                        code=side['labels'][k][ev[1]]
                        if code==-2:
                            q['setup_records_removed']+=1
                            continue
                        if code==-3:
                            v[2].append('name_conflict')
                            continue
                        ev[2]=code
                    items.append(ev)
                v[3]=items
                pieces[int(k)].append(v)
    return pieces,q
def clean(g):
    # 只认首次请求。编号复用且载荷有变化时整场拒绝，不猜测哪份正确。
    if not g:return 'missing',[]
    last=-1
    req={};res={}
    for a,b,errors,events in g:
        if a!=last+1:return 'gap',[]
        last=b
        if errors:return errors[0],[]
        for t,cid,k,h,f in events:
            d=req if k>=0 else res
            if cid in d and d[cid][1:]!=[k,h,f]:return 'conflict',[]
            d.setdefault(cid,[t,k,h,f])
    if not req:return 'no_request',[]
    if req.keys()-res.keys():return 'unanswered',[]
    if res.keys()-req.keys():return 'orphan',[]
    sequence=[]
    for cid,(t,tool,_,arg) in req.items():
        z,_,_,out=res[cid]
        if z<=t:return 'order',[]
        sequence.append([tool,arg,out])
    return 'ok',sequence
def triples(rows):
    # 每位不同候选人只留日期最近的一个目标。历史资格与负目标一起判定。
    hist=defaultdict(list);buckets=defaultdict(list)
    for r in rows:
        block=(r.repo,r.branch,tuple(r.env))
        hist[block,r.uid].append(r)
        buckets[block,r.kind,r.event].append(r)
    for (block,kind,event),group in buckets.items():
        for p in group:
            alt=sorted((q for q in group if q.uid!=p.uid and abs(q.day-p.day)<=30 and distinct(q,p)),key=lambda q:(abs(q.day-p.day),q.i))
            if not alt:continue
            for a in sorted(hist[block,p.uid],key=lambda x:(-x.end,x.i)):
                if a.kind==kind or a.end>=p.day or not distinct(a,p):continue
                others={}
                for q in alt:
                    if a.end<q.day and distinct(a,q):others.setdefault(q.uid,q.i)
                if others:
                    yield [a.i,p.i,list(others.values())]
                    break
def validate(seq):
    # 白名单编码检查。评分数据没有字符串、标识、时间、连接标签或原始路径。
    allowed=set(range(25))|set(range(30,55))|{100+10*i+t for i in range(len(keys)) for t in range(7)}|set(range(600,600+len(keys)*2))|set(range(1000,1000+len(vocab)))
    for tool,arg,out in seq:
        assert type(tool)==int and 0<=tool//1000<=len(prefixes) and (tool%1000==999 or tool%1000<len(known)) and tool%1000!=known.index("run_setup")
        for f in (arg,out):
            assert f and all(type(k)==int and k in allowed for k in f)
        assert all(k<25 or k>=1000 for k in out)
def main():
    pieces,stats=loadgroups()
    rows=[Row(*v) for v in load('rows.json')]
    traj={};loss={}
    for r in rows:
        reason,seq=clean(pieces.get(r.i))
        if seq:
            validate(seq);traj[r.i]=seq
        else:loss[r.i]=reason
    keep=[r for r in rows if r.i in traj]
    ts=list(triples(keep))
    ids={k for i,j,other in ts for k in [i,j,*other]}
    save('traces.json',traj);save('loss.json',loss);save('questions.json',ts)
    # 统计可观察到的服务命名空间、未知名与请求数量，禁止从缺失推造终点。
    allcodes=[tool for i in ids for tool,arg,out in traj[i]]
    report=dict(stats,namespaced=sum(k>=1000 for k in allcodes),unknown_name=sum(k%1000==999 for k in allcodes),eligible=len(rows),closed=len(keep),closed_accounts=len({r.uid for r in keep}),closed_calls=sum(map(len,traj.values())),lost=dict(Counter(loss.values())),sessions=len(ids),calls=sum(len(traj[i]) for i in ids),targets=len(ts),comparisons=sum(len(x[2]) for x in ts),actors=len({r.uid for r in keep if r.i in ids}),projects=len({r.repo for r in keep if r.i in ids}),anchors=len({r.uid for r in keep if r.i in {t[0] for t in ts}}))
    save('flow.json',report);print(report,flush=True)
if __name__=='__main__':main()
