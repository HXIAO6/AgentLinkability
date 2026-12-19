"""仅检查缺配原因和工具类型，不做关联打分。"""
from reader import *
from logs import NAMES
with ThreadPoolExecutor(12) as pool:t,r=group(76,1,pool)
a=defaultdict(dict);b=defaultdict(set);names=Counter();bad=Counter();conf=Counter()
for sid,num,ok,calls,rid,role,res in entries(t):
    for v in calls:
        n=v['function_name'] or v['custom_name']
        name=n if n in NAMES+['report_progress','think','task','code_review','codeql_checker','update_plan','complete','store_memory','skill','setup','reply_to_comment'] else 'other'
        cid=v['id']
        item=(name,v['function_arguments'] or v['custom_input'])
        if cid in a[sid] and item!=a[sid][cid]:conf[name]+=1
        a[sid][cid]=item
    if rid and role=='tool' and any(y.get('text') for y in res or []):b[sid].add(rid)
for sid,d in a.items():
    for cid,(name,args) in d.items():
        names[name]+=1
        if cid not in b[sid]:bad[name]+=1
print(len(a),sum(set(d)==b[s] for s,d in a.items()),names,bad,conf)
