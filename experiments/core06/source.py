"""只请求公开表的必要列，分段核对区间，跳过正文。"""
import json,requests,struct,io,hashlib,time
from pathlib import Path
import pyarrow.parquet as pq
from concurrent.futures import ThreadPoolExecutor
ROOT=Path("runs/controlled/core06")
S,L,T="agent_sessions agent_session_logs agent_tasks".split()
def read(n):return json.loads((ROOT/n).read_bytes())
def save(p,b):
    if not p.exists():
        with p.open("xb") as f:f.write(b)
    assert p.read_bytes()==b
def store(n,x):save(ROOT/n,json.dumps(x,sort_keys=True).encode())
meta={k:read(k+".json") for k in [S,L,T]}
def info(k,i):
    item=meta[k]["parts"][i]
    return "https://huggingface.co/datasets/risenlab/agentlogs/resolve/"+meta[k]["sha"]+"/"+item["path"],item["size"]
def block(url,a,b):
    for _ in range(4):
        try:
            r=requests.get(url,headers={"Range":f"bytes={a}-{b-1}"},timeout=25)
            if r.status_code==206 and r.headers["Content-Range"].startswith(f"bytes {a}-{b-1}/") and len(r.content)==b-a:return r.content
        except requests.RequestException:pass
        time.sleep(1)
    raise RuntimeError((url,a,b))
def footer(k,i):
    p=ROOT/f"{k}{i}.meta"
    if not p.exists():
        url,n=info(k,i)
        end=block(url,n-65536,n)
        size=struct.unpack("<I",end[-8:-4])[0]+8
        data=end[-size:] if size<=len(end) else block(url,n-size,n)
        save(p,b"PAR1"+data)
    return pq.read_metadata(p)
if __name__=="__main__":
    for k in [S,L,T]:
        m=footer(k,0)
        print(k,m.num_rows,m.num_row_groups)
        print([(c.path_in_schema,c.total_compressed_size) for c in [m.row_group(0).column(j) for j in range(m.num_columns)]])

