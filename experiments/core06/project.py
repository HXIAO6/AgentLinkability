"""按页读取列，跳过对话正文和工具参数。账户、仓库等原字段仅在内存中参与联接。"""
from source import *
import pyarrow as pa
from collections import Counter,defaultdict

class View(io.RawIOBase):
    # 按文件偏移把分散的列页呈给 Parquet 解码器。
    def __init__(self,n,parts):self.n=n;self.parts=parts;self.pos=0
    def readable(self):return True
    def seekable(self):return True
    def tell(self):return self.pos
    def seek(self,n,whence=0):
        self.pos=[0,self.pos,self.n][whence]+n
        return self.pos
    def read(self,n=-1):
        assert 0<=n<20000000
        buf=bytearray(n)
        a=self.pos
        for k,v in self.parts:
            l,r=max(a,k),min(a+n,k+len(v))
            if l<r:buf[l-a:r-a]=v[l-k:r-k]
        self.pos+=n
        return bytes(buf)

def project(k,i,names):
    m=footer(k,i)
    url,n=info(k,i)
    end=(ROOT/f"{k}{i}.meta").read_bytes()[4:]
    parts=[(0,b"PAR1"),(n-len(end),end)]
    ranges=[]
    for j in range(m.num_row_groups):
        for idx in range(m.num_columns):
            c=m.row_group(j).column(idx)
            if c.path_in_schema not in names:continue
            a=c.dictionary_page_offset or c.data_page_offset
            b=a+c.total_compressed_size
            if ranges and ranges[-1][1]==a:ranges[-1][1]=b
            else:ranges.append([a,b])
    jobs=[]
    with ThreadPoolExecutor(8) as pool:
        for a,b in ranges:
            for p in range(a,b,1024**2):
                jobs.append((p,pool.submit(block,url,p,min(p+1024**2,b))))
        parts.extend((p,f.result()) for p,f in jobs)
    store(f"{k}{i}.ranges",[[p,len(v),hashlib.sha256(v).hexdigest()] for p,v in parts])
    t=pq.ParquetFile(View(n,parts)).read(columns=names,use_threads=False)
    return t.flatten()

def key(s):
    # 跨表只保留不可直接读出的联接键，绝不进入评分。
    return hashlib.sha256(str(s).encode()).hexdigest()[:24] if s is not None else None

def sessions(i):
    path=f"s{i}.json"
    if (ROOT/path).exists():return
    names="id session_index log_found task.id user.id user.type pull_request_artifact.repository.full_name workflow_run.repository.full_name model reasoning_effort event.type created_at completed_at".split()
    t=project(S,i,names).flatten()
    print(i,t.num_rows,t.column_names,flush=True)
    assert set(names)==set(t.column_names)
    rows=[]
    for batch in t.select(names).to_batches(10000):
        for sid,idx,ok,task,u,typ,r,w,model,eff,event,ts,finish in zip(*(x.to_pylist() for x in batch.columns)):
            rows.append([key(sid),idx,ok,key(task),key(u),typ,key(r or w),model,eff,event,ts.date().toordinal() if ts else None,finish.date().toordinal() if finish else None,bool(r and w and r!=w)])
    store(path,rows)
if __name__=="__main__":
    for i in range(3):sessions(i)

