"""断流时按范围请求，校验位置，真实工具表只读所需列。"""
from data import *
from concurrent.futures import ThreadPoolExecutor
import pyarrow.parquet as pq,struct
REV="f6cbfbbc935ba714a53e093eda99166a39048f2e"
BASE=HF+"datasets/cfahlgren1/SWE-chat/resolve/"+REV+"/"
def block(url,a,b):
    for _ in range(4):
        try:
            r=requests.get(url,headers={"Range":f"bytes={a}-{b}"},timeout=15)
            if r.status_code==206 and r.headers["Content-Range"].startswith(f"bytes {a}-{b}/") and len(r.content)==b-a+1:return r.content
        except requests.RequestException: pass
    raise RuntimeError((a,b))
def chinese(s,n):
    url="https://raw.githubusercontent.com/thu-coai/CrossWOZ/master/data/crosswoz/"+s+".json.zip"
    with ThreadPoolExecutor(6) as p:
        save(ROOT/(s+".zip"),b"".join(p.map(lambda a:block(url,a,min(a+131072,n)-1),range(0,n,131072))))
    with zipfile.ZipFile(ROOT/(s+".zip")) as z: assert z.testzip() is None
    print(s,sha256((ROOT/(s+".zip")).read_bytes()).hexdigest(),flush=True)
def footer():
    url=BASE+"conversations.parquet"
    n=1294074987
    end=block(url,n-8,n-1)
    data=block(url,n-8-struct.unpack("<I",end[:4])[0],n-9)
    save(ROOT/"meta.bin",b"PAR1"+data+end)
    f=pq.read_metadata(ROOT/"meta.bin")
    print(f.num_rows,f.num_row_groups,f.schema.names,flush=True)
if __name__=="__main__":
    with ThreadPoolExecutor(2) as p:
        job=p.submit(footer)
        for s,n in [("val",1368203),("test",1367462),("train",13624132)]:chinese(s,n)
        job.result()

