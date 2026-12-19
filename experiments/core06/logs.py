"""并行提取通用工具事件，省去提示、工具参数、文件路径和输出。"""
from project import *
import sys
COLS=["session.id","entry_index","parsed"]+["data.choices.list.element.delta.tool_calls.list.element."+v for v in ("function_name","id")]
NAMES="view bash edit str_replace_editor grep rg glob create read_bash write_bash stop_bash search replace insert".split()
def collect(i):
    name=f"log{i}.json"
    if (ROOT/name).exists():return
    t=project(L,i,COLS)
    assert t.num_rows==150000
    rows={}
    for batch in t.select(["session.id","entry_index","parsed","data.choices"]).to_batches(10000):
        for sid,idx,ok,choices in zip(*(c.to_pylist() for c in batch.columns)):
            if sid not in rows:rows[sid]=[idx,idx-1,False,[],0]
            x=rows[sid]
            x[2]|=not ok or idx!=x[1]+1
            x[1]=idx
            for choice in choices or []:
                for call in (choice.get("delta") or {}).get("tool_calls") or []:
                    if not call or not call["function_name"]:continue
                    cid=call["id"]
                    tool=call["function_name"]
                    if not cid:x[2]=True;continue
                    # 临时调用编号只在本场去重使用，不用于关联。专用工具不计具体名字。
                    x[3].append([key(cid)[:16],NAMES.index(tool) if tool in NAMES else -1])
                    x[4]+=1
    store(name,[[key(s),*v] for s,v in rows.items()])
def work(i):
    for attempt in range(2):
        try:
            collect(i)
            return (i,"ok")
        except Exception as e:
            if attempt: return (i,type(e).__name__)
            time.sleep(3)
if __name__=="__main__":
    with ThreadPoolExecutor(2) as pool:
        for result in pool.map(work,range(75,185)):print(*result,flush=True)

