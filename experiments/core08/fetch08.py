"""逐行组先查会话归属，仅为冻结名单请求工具名和编号。断点按完整分片保存。"""
from prepare import BASE,get as load,put as write,digest,LAST
from source import L,info
from project import View,key
from logs import COLS,NAMES
from concurrent.futures import ThreadPoolExecutor,as_completed
from threading import local
import json,requests,struct,hashlib,time,pyarrow.parquet as pq
PARTS=[*range(1,75),*range(185,505)]
tls=local()
def request(url,a,b):
    if not hasattr(tls,"session"):tls.session=requests.Session()
    for attempt in range(5):
        try:
            r=tls.session.get(url,headers={"Range":f"bytes={a}-{b-1}"},timeout=35)
            if r.status_code==206 and r.headers.get("Content-Range","").startswith(f"bytes {a}-{b-1}/") and len(r.content)==b-a:return r.content
            if r.status_code==429:
                time.sleep(max(60,int(r.headers.get("Retry-After","60"))))
        except (requests.RequestException,ValueError):pass
        time.sleep(2**attempt)
    raise RuntimeError((a,b))
def gather(i,lookup,pool):
    file=f"part{i}.json"
    if (BASE/file).exists():return "saved"
    url,n=info(L,i)
    # 复用上轮记录的页脚区间，核对新下载数据与已存摘要。
    old=json.loads((LAST/file).read_bytes())["ranges"]
    pos,length,h=old[0]
    foot=request(url,pos,n)
    assert len(foot)==length and hashlib.sha256(foot).hexdigest()==h
    pieces=[(0,b"PAR1"),(pos,foot)]
    fmt=pq.ParquetFile(View(n,pieces))
    m=fmt.metadata
    def get(groups,fields):
        todo=[]
        for j in groups:
            entries=[]
            for h in range(m.num_columns):
                c=m.row_group(j).column(h)
                if c.path_in_schema not in fields:continue
                a=c.dictionary_page_offset or c.data_page_offset
                b=a+c.total_compressed_size
                if entries and entries[-1][1]==a: entries[-1][1]=b
                else:entries.append([a,b])
            assert entries
            for a,b in entries:todo.append((a,pool.submit(request,url,a,b)))
        pieces.extend((a,f.result()) for a,f in todo)
    # 初读 session.id。用行号筛选原表，避免正文或参数进入本地。
    get(range(m.num_row_groups),COLS[:1])
    hit={}
    found=set()
    for j in range(m.num_row_groups):
        sid=fmt.read_row_group(j,columns=COLS[:1],use_threads=False).flatten()["session.id"].to_pylist()
        assert len(sid)==m.row_group(j).num_rows and all(sid)
        mapping={s:lookup.get(key(s)) for s in set(sid)}
        selected=[(k,mapping[s]) for k,s in enumerate(sid) if mapping[s] is not None]
        if selected:hit[j]=selected
        found.update(key(s) for s in mapping if mapping[s] is not None)
    events={}
    if hit:
        get(hit,COLS[1:])
        for j,indices in hit.items():
            t=fmt.read_row_group(j,columns=COLS[1:],use_threads=False).flatten().take([k for k,_ in indices])
            for (_,idx),num,ok,choices in zip(indices,*(t[c].to_pylist() for c in ["entry_index","parsed","data.choices"])):
                rec=events.setdefault(idx,[num,num-1,False,[]])
                rec[2]|=not ok or num!=rec[1]+1
                rec[1]=num
                for choice in choices or []:
                    for call in (choice.get("delta") or {}).get("tool_calls") or []:
                        if not call or not call["function_name"]:continue
                        name,cid=call["function_name"],call["id"]
                        if not cid:rec[2]=True;continue
                        rec[3].append([key(cid)[:16],NAMES.index(name) if name in NAMES else -1])
    assert len(events)==len(found)
    write(file,dict(rows=m.num_rows,groups=list(hit),events=events,
                    ranges=[[k,len(v),hashlib.sha256(v).hexdigest()] for k,v in pieces[1:]]))
    return len(events)
def main():
    assert all(digest(p)==h for p,h in load("pins.json").items())
    lookup=load("lookup.json")
    missing=[]
    with ThreadPoolExecutor(9) as pool,ThreadPoolExecutor(4) as work:
        jobs={work.submit(gather,i,lookup,pool):i for i in PARTS if not (BASE/f"part{i}.json").exists()}
        for f in as_completed(jobs):
            i=jobs[f]
            try:print(i,f.result(),flush=True)
            except Exception as e:
                print(i,type(e).__name__,flush=True)
                missing.append(i)
                if len(missing)==1:
                    import traceback
                    print([(x.name,x.lineno) for x in traceback.extract_tb(e.__traceback__)],flush=True)
                if len(missing)>=5:
                    for job in jobs:job.cancel()
                    break
    if missing:raise RuntimeError(missing)
if __name__=="__main__":main()


