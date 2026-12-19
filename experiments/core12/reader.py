"""读取 AgentLogs 工具所需的列页，不保存原始内容。"""
import sys,json,time,threading,requests,hashlib,pyarrow.parquet as pq,struct
from concurrent.futures import ThreadPoolExecutor
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,"experiments/core06")
from project import info,L,View,key,read
BASE=Path("runs/controlled/core12")
tls=threading.local()
def get(url,a,b):
    # 只接受精确的字节区间，避免把错误响应当成日志。
    if not hasattr(tls,"s"):tls.s=requests.Session()
    for trial in range(5):
        try:
            r=tls.s.get(url,headers={"Range":f"bytes={a}-{b-1}"},timeout=55)
            if r.status_code==206 and len(r.content)==b-a and r.headers.get('Content-Range','').startswith(f'bytes {a}-{b-1}/'):return r.content
            if r.status_code==429:time.sleep(60)
        except requests.RequestException:pass
        time.sleep(2**trial)
    raise RuntimeError((a,b))
class LargeView(View):
    # 个别返回列大于旧读取器每次二千万字节的上限，分段读出再交给解码器。
    def read(self,n=-1):
        if n<0:n=self.n-self.pos
        if n<20000000:return super().read(n)
        buf=bytearray()
        while n:
            size=min(10000000,n)
            buf.extend(super().read(size))
            n-=size
        return bytes(buf)
def group(i,j,pool):
    url,n=info(L,i)
    f=Path(f'runs/controlled/core06/agent_session_logs{i}.meta')
    # 其余分片的页脚由定位步骤按旧摘要核验。
    if not f.exists():f=BASE/f"foot{i}.bin"
    end=f.read_bytes()[4:]
    parts=[(0,b"PAR1"),(n-len(end),end)]
    pf=pq.ParquetFile(LargeView(n,parts))
    m=pf.metadata
    prefix="data.choices.list.element.delta.tool_calls.list.element."
    names=['session.id','entry_index','parsed','data.role','data.tool_call_id','data.content.list.element.text','data.content.list.element.type']+[prefix+k for k in ['id','function_name','function_arguments','custom_name','custom_input']]
    ranges=[]
    for k in range(m.num_columns):
        c=m.row_group(j).column(k)
        if c.path_in_schema not in names:continue
        a=c.dictionary_page_offset or c.data_page_offset
        b=a+c.total_compressed_size
        if ranges and a-ranges[-1][1]<4096:ranges[-1][1]=b
        else:ranges.append([a,b])
    jobs=[(k,pool.submit(get,url,k,min(b,k+1048576))) for a,b in ranges for k in range(a,b,1048576)]
    parts.extend((k,v.result()) for k,v in jobs)
    t=pf.read_row_group(j,columns=names,use_threads=False).flatten()
    return t,[[k,len(buf),hashlib.sha256(buf).hexdigest()] for k,buf in parts[2:]]
def entries(t):
    # 仅对有工具返回编号的行读取文本，不读对话作为特征。
    cols=['session.id','entry_index','parsed','data.choices','data.tool_call_id','data.role']
    res=t["data.content"]
    for k,(sid,num,ok,ch,rid,role) in enumerate(zip(*(t[c].to_pylist() for c in cols))):
        calls=[v for x in ch or [] for v in (x.get('delta') or {}).get('tool_calls') or [] if v]
        yield key(sid),num,ok,calls,rid,role,(res[k].as_py() if rid else None)
if __name__=="__main__":
    with ThreadPoolExecutor(10) as pool:t,r=group(75,0,pool)
    c=Counter();a=Counter();b=Counter()
    for sid,num,ok,calls,rid,role,res in entries(t):
        for v in calls:
            name=v["function_name"] or v["custom_name"]
            args=v["function_arguments"] or v["custom_input"]
            c[("req",bool(name),bool(v['id']),bool(args))]+=1
            if v['id']:a[sid,v['id']]+=1
            if args:
                try:json.loads(args);c["json"]+=1
                except ValueError:c["bad"]+=1
        if rid:
            b[sid,rid]+=1
            c[("resp",role if role in ('tool','user','assistant') else 'other',bool(res),bool(any(y.get('text') for y in res or [])))]+=1
    print(c,len(a),len(b),len(a.keys()&b.keys()),Counter(a.values()).most_common(6),sum(v[1] for v in r))

