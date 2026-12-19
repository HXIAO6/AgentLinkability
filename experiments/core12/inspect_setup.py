"""按常见工具汇总缺配率和编号重复现象，仅查看常见通用操作名。"""
from reader import *
import re
with ThreadPoolExecutor(12) as pool:t,r=group(100,2,pool)
a=defaultdict(dict);b=defaultdict(set);names=Counter();bad=Counter();conf=Counter();types=Counter()
for sid,num,ok,calls,rid,role,res in entries(t):
    for v in calls:
        n=v['function_name'] or v['custom_name'] or ''
        name=n if re.fullmatch(r'[a-zA-Z_0-9-]{1,40}',n) else 'masked'
        cid=v['id']
        item=(name,v['function_arguments'] or v['custom_input'])
        if cid in a[sid] and item!=a[sid][cid]:conf[name]+=1
        a[sid][cid]=item
    if rid and role=='tool' and any(y.get('text') for y in res or []):b[sid].add(rid)
for sid,d in a.items():
    for cid,(name,args) in d.items():
        names[name]+=1
        if cid not in b[sid]:
            bad[name]+=1
            types[(name,len(cid or ''),len(str(args))//100)]+=1
print(len(a),sum(set(d)==b[s] for s,d in a.items()),[(z,k,bad[z],conf[z]) for z,k in names.items() if k>=35],[(z,k) for z,k in types.most_common(10) if k>=20])

