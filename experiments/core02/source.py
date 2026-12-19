"""只取公开 WildChat-1M 第一分片，不访问受限的 PromptAnonBench。"""
from pathlib import Path
import requests
import hashlib
from concurrent.futures import ThreadPoolExecutor

ROOT = Path("runs/controlled/core02")
URL = "https://huggingface.co/datasets/allenai/WildChat-1M/resolve/f12f35c1a0a6084770f68fa40a6167d36b1984e1/data/train-00000-of-00014.parquet"
PIN = "26f20268b34238aa38fe898eed618232c1f6be52371ea398e1bbd983f15c1882"
SIZE = 230174129


def valid(p):
    return p.exists() and p.stat().st_size == SIZE and hashlib.sha256(p.read_bytes()).hexdigest() == PIN


def fetch():
    # 断流时利用已有前缀，分段请求必须返回正确范围并在最后通过源哈希。
    old = ROOT/"source/wild.parquet"
    if valid(old):
        return old
    target = ROOT/"source/verified.parquet"
    if valid(target):
        return target
    prefix = old.read_bytes() if old.exists() and old.stat().st_size < SIZE else b""
    step = 4*1024**2

    def part(start):
        end = min(SIZE,start+step)-1
        for _ in range(4):
            try:
                r = requests.get(URL,headers={"Range":f"bytes={start}-{end}"},timeout=25)
                if r.status_code==206 and r.headers.get("Content-Range")==f"bytes {start}-{end}/{SIZE}" and len(r.content)==end-start+1:
                    return r.content
            except requests.RequestException:
                pass
        raise RuntimeError("分段传输失败")

    with ThreadPoolExecutor(5) as pool:
        data = prefix+b"".join(pool.map(part,range(len(prefix),SIZE,step)))
    if hashlib.sha256(data).hexdigest() != PIN:
        raise RuntimeError("源文件不符")
    with target.open("xb") as f:
        f.write(data)
    return target


if __name__ == "__main__":
    print(fetch())
