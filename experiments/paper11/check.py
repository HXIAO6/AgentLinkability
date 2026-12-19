"""对照冻结的逐例位移验算论文公式，不加载用户信息或重跑打分。"""
from pathlib import Path
from math import comb
from fractions import Fraction
import json
def bound(m):
    # 每一维正确选票为 8/15。用整数权重和有理数保留平局半票。
    return sum(Fraction(comb(m,j)*8**j*7**(m-j)*(1 if 2*j==m else 2),2*15**m)
               for j in range((m+1)//2,m+1))
root=Path("runs/controlled/core10")
probes=json.loads((root/"challenges.json").read_bytes())
for kind,rows in probes.items():
    bounds=[]
    for r in rows:
        m=len(r["shifts"])
        # 同周交换不改活跃数，跨周各改至多四项。
        assert m<=(4 if kind=="one" else 3 if r["span"]==1 else 8)
        assert all(d==1 for d in r["shifts"])
        assert abs(float(bound(m))-r["bound"])<1e-12
        bounds.append(bound(m))
    print(kind,len(rows),float(sum(bounds)/len(rows)))
for m in [0,3,4,8,16]:print(m,bound(m),float(bound(m)))
