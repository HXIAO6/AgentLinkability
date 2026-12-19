"""只读取必要列，虚拟文件中未下载的位置填零。标识和时间只在内存中临时分组。"""
from public import *
import io,pyarrow as pa
from collections import Counter,defaultdict
class View(io.RawIOBase):
    def __init__(self,pieces):
        self.parts=pieces
        self.pos=0
    def readable(self): return True
    def seekable(self): return True
    def seek(self,n,whence=0):
        self.pos=[0,self.pos,1294074987][whence]+n
        return self.pos
    def tell(self): return self.pos
    def read(self,n=-1):
        assert 0<=n<=10000000
        out=bytearray(n)
        a=self.pos
        for offset,buf in self.parts:
            l=max(a,offset)
            h=min(a+n,offset+len(buf))
            if h>l: out[l-a:h-a]=buf[l-offset:h-offset]
        self.pos+=n
        return bytes(out)

def table():
    m=pq.read_metadata(ROOT/"meta.bin")
    cols="session_id repo_id user_id turn_number turn_type model timestamp tool_name agent prompt_intent prompt_pushback".split()
    meta=(ROOT/"meta.bin").read_bytes()[4:]
    pieces=[(0,b"PAR1"),(1294074987-len(meta),meta)]
    chunks=[]
    for j in range(m.num_row_groups):
        for name in cols:
            c=m.row_group(j).column(m.schema.names.index(name))
            start=c.dictionary_page_offset or c.data_page_offset
            chunks.append((start,start+c.total_compressed_size))
    with ThreadPoolExecutor(6) as p:
        for a,b in chunks:
            for k in range(a,b,524288):
                pieces.append((k,p.submit(block,BASE+"conversations.parquet",k,min(b,k+524288)-1)))
        pieces=[(k,v if isinstance(v,bytes) else v.result()) for k,v in pieces]
    store("ranges.json",[[k,len(v),sha256(v).hexdigest()] for k,v in pieces])
    return pq.ParquetFile(View(pieces)).read(columns=cols,use_threads=False)

def aggregate(t):
    # 数据集会话编号、仓库、提交作者重新编码，去掉路径、参数、自定义工具名等直接线索。
    ids=[{},{}]
    sessions={}
    names="read write edit notebookedit bash grep glob webfetch websearch task todowrite askuserquestion exitplanmode enterplanmode".split()
    for batch in t.to_batches(20000):
        for s,repo,user,num,typ,model,ts,tool,agent,intent,push in zip(*(batch.column(k).to_pylist() for k in
                "session_id repo_id user_id turn_number turn_type model timestamp tool_name agent prompt_intent prompt_pushback".split())):
            if not s or not user or not repo: continue
            u,d=[x.setdefault(z,len(x)) for x,z in zip(ids,(user,repo))]
            r=sessions.setdefault(s,dict(u=u,d=d,agents=set(),models=set(),day=None,tools=[],prompts=[],bad=False))
            if (u,d)!=(r["u"],r["d"]):r["bad"]=True
            if agent:r["agents"].add(agent)
            if model:r["models"].add(model)
            if ts:
                day=ts.date().toordinal()
                r["day"]=min(day,r["day"] or day)
            if typ=="tool_use":
                name=(tool or "").lower()
                r["tools"].append([num,name if name in names else "other"])
            if typ=="user_prompt":r["prompts"].append([num,intent,push])
    out=[]
    for r in sessions.values():
        for k in ["agents","models","prompts","tools"]:r[k]=sorted(r[k])
        out.append(r)
    store("sessions.json",out)
    print(len(out),len(ids[0]),len(ids[1]),Counter(len(r["models"]) for r in out),sum(bool(r["tools"]) for r in out))
if __name__=="__main__":aggregate(table())

