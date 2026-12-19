"""下载公开对话标注及工具数据的元信息。"""
from pathlib import Path
from hashlib import sha256
import requests,json,zipfile
ROOT=Path("runs/controlled/core05")
HF="https://huggingface.co/"
NAME="SALT-NLP/SWE-chat"
def save(p,content):
    # 已有文件始终逐字节核对。
    if not p.exists():
        with p.open("xb") as f: f.write(content)
    assert p.read_bytes()==content
def store(name,obj):
    save(ROOT/name,json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2).encode())
def read(name):
    return json.loads((ROOT/name).read_bytes())
def cross(split):
    with zipfile.ZipFile(ROOT/(split+".zip")) as z:
        return json.loads(z.read(split+".json"))
def fetch(url):
    r=requests.get(url,timeout=45)
    r.raise_for_status()
    return r.content
if __name__=="__main__":
    meta=json.loads(fetch(HF+"api/datasets/"+NAME))
    print(meta["gated"])
    sha=meta["sha"]
    tree=json.loads(fetch(HF+"api/datasets/"+NAME+"/tree/"+sha))
    store("source.json",dict(sha=sha,files={i["path"]:i for i in tree if i["path"] in ["sessions.parquet","conversations.parquet"]}))
    print(sha)
    for s in ["val","test","train"]:
        url="https://raw.githubusercontent.com/thu-coai/CrossWOZ/master/data/crosswoz/"+s+".json.zip"
        x=fetch(url)
        save(ROOT/(s+".zip"),x)
        print(s,sha256(x).hexdigest(),flush=True)


