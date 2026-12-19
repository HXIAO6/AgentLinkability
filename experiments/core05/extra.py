"""只取已固定公开分片，断点按块复用，最终核验哈希。"""
from pathlib import Path
import json,requests,time,hashlib
from concurrent.futures import ThreadPoolExecutor

ROOT=Path("runs/controlled/core05")
INDEX=json.loads((ROOT.parent/"core04/index.json").read_bytes())
BASE="https://huggingface.co/datasets/allenai/WildChat-1M/resolve/f12f35c1a0a6084770f68fa40a6167d36b1984e1/"
def file(i):
    return ROOT/f"{i}.parquet" if i else ROOT.parent/"core02/source/verified.parquet"
def valid(i):
    return file(i).exists() and hashlib.sha256(file(i).read_bytes()).hexdigest()==INDEX[i]["lfs"]["oid"]
def download(i):
    if valid(i): return
    obj=INDEX[i]
    size=obj["size"]
    url=BASE+obj["path"]
    unit=4*1024**2
    def part(a):
        b=min(size,a+unit)-1
        for _ in range(4):
            try:
                r=requests.get(url,headers={"Range":f"bytes={a}-{b}"},timeout=25)
                if r.status_code==206 and r.headers.get("Content-Range")==f"bytes {a}-{b}/{size}" and len(r.content)==b-a+1:
                    return r.content
            except requests.RequestException: pass
            time.sleep(1)
        raise RuntimeError(f"下载失败 {i} {a}")
    p=file(i).with_suffix(".partial")
    n=p.stat().st_size if p.exists() else 0
    assert n%unit==0 or n==size
    with p.open("ab") as f,ThreadPoolExecutor(5) as pool:
        for block in pool.map(part,range(n,size,unit),buffersize=8) if __import__("sys").version_info>=(3,14) else pool.map(part,range(n,size,unit)):
            f.write(block)
    assert hashlib.sha256(p.read_bytes()).hexdigest()==obj["lfs"]["oid"]
    p.rename(file(i))

if __name__=="__main__":
    for i in [5]:
        download(i)
        print(i,valid(i),flush=True)


