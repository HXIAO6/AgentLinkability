"""本地提取相邻轮次，只输出无标识汇总。"""
from pathlib import Path
from collections import defaultdict
from hashlib import sha256
import re,json
import numpy as np
import pyarrow
import pyarrow.parquet as pq

ROOT=Path("runs/controlled/core03")
SRC=ROOT.parent/"core02/source/verified.parquet"
TYPES=["核实","比较","表达","细节","调整","其他"]
def ask(s):
    # 仅取结尾，降低正文中引用问句的影响。
    return bool(re.search(r"[?？]|请提供|能否补充|可以告诉我|如果你需要",s[-100:]))
def intent(s):
    for i,p in enumerate([r"确定|核实|依据|证据|来源|出处|准确|可靠|检查|引用|对吗|真的吗",
            r"比较|对比|区别|差异|备选|哪个好|其他方案|还有别|哪种",
            r"简短|简洁|精简|简要|一句话|表格|列表|分点|格式|列出|总结",
            r"详细|具体|解释|深入|分析|说明|举例|步骤|为什么|展开|怎么|如何",
            r"假如|如果|改|换|不要|重新|不对|要求|考虑|加上|补充|能不能"]):
        if re.search(p,s): return i
    return 5

def related(s,context):
    # 短省略句、衔接词、实词片段重合均可能表示延续，排除显式换题。
    if re.search("换个话题|另一个问题|新话题",s): return False
    return len(s)<=12 or bool(re.match("那|再|继续|上面|刚才|还有|请继续|你说|能否|如果|这个|这些|为什么",s)) or any(
        s[i:i+3] in context for i in range(len(s)-2))

def record(chat):
    # 行依次为首答、次答，各分有无征询。列为机会、延续、短句及六类意图。
    out=np.zeros((4,9),int)
    for j in (0,2):
        if len(chat)<j+2 or [x[0] for x in chat[j:j+2]]!=["user","assistant"]: break
        u,a=chat[j][1],chat[j+1][1]
        row=out[j+int(ask(a))]
        row[0]=1
        if len(chat)<=j+2 or chat[j+2][0]!="user": break
        s=chat[j+2][1]
        if not related(s,u+a): break
        row[1]=1
        row[2]=int(len(s)<=20)
        row[3+intent(s)]=1
    return out

def main():
    pin=sha256(SRC.read_bytes()).hexdigest()
    assert pin=="26f20268b34238aa38fe898eed618232c1f6be52371ea398e1bbd983f15c1882"
    groups=defaultdict(dict)
    for b in pq.ParquetFile(SRC).iter_batches(500,columns="language toxic redacted conversation timestamp header hashed_ip".split()):
        for r in b.to_pylist():
            if r["language"]!="Chinese" or r["toxic"] or r["redacted"] or not r["timestamp"]: continue
            hd=r["header"] or {}
            key=(r["hashed_ip"],hd.get("user-agent"),hd.get("accept-language"))
            chat=[(v["role"],re.sub(r"\s+","",v["content"].lower())) for v in r["conversation"][:6] if v["content"]]
            if not all(key) or not chat or chat[0][0]!="user" or not chat[0][1]: continue
            h=sha256(chat[0][1].encode()).digest()
            if h not in groups[key] or groups[key][h][0]>r["timestamp"]:
                groups[key][h]=(r["timestamp"],record(chat))
    halves=[]
    cross=0
    for g in groups.values():
        if len(g)<10: continue
        ts,x=zip(*sorted(g.values(),key=lambda a:a[0]))
        m=(len(ts)+1)//2
        cross+=ts[m-1].date()!=ts[m].date()
        halves.append([np.sum(y,0) for y in (x[:m],x[m:])])
    a=np.array(halves)
    np.random.default_rng(303).shuffle(a)
    # 仅统计两段都有对应机会的来源，避免把无机会误算作零偏好。
    stats={}
    for name,v,k,d in [("首追",a[:,:,:2].sum(2),1,0),("再追",a[:,:,2:].sum(2),1,0)]+[
            (n,a.sum(2),i,1) for i,n in enumerate(["短句"]+TYPES,2)]:
        z=v[(v[:,:,d]>0).all(1)]
        x=z[:,:,k]/z[:,:,d]
        stats[name]=[len(z),round(float(np.corrcoef(x.T)[0,1]),4) if x.std(0).min()>0 else None]
    info=dict(pin=pin,arrow=pyarrow.__version__,sources=len(a),cross=cross,counts=a.sum(0).tolist(),rho=stats)
    print(info)
    with (ROOT/"history.json").open("x") as f: json.dump(info,f)
    with (ROOT/"counts.npy").open("xb") as f: np.save(f,a)

if __name__=="__main__": main()


