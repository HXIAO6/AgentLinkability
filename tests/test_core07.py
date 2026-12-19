"""合成数据检查簇合并、双向评分与不补选，避免使用新工具日志。"""
import sys,subprocess
from pathlib import Path
def test_replication():
    # 独立解释器避免其他批次同名模块的缓存影响。
    root=Path(__file__).resolve().parents[1]
    if not (root/"runs/controlled/core06/agent_sessions.json").exists():
        import pytest
        pytest.skip("缺本地公开表索引")
    script="""
import sys
sys.path.insert(0,'experiments/core07')
import evaluate as e
from types import SimpleNamespace as R
# 三对记录通过账号和仓库传递重叠，第四对独立。
rows={}
for k,(x,y,d) in enumerate([(1,2,1),(3,4,2),(2,5,2),(6,7,3)]):
    for j in range(4):
        rows[4*k+j]=R(uid=[x,y][j%2],repo=d,day=j//2,event='same',env=['m',None])
pairs=[list(range(i,i+4)) for i in range(0,16,4)]
assert sorted(e.components([p+[1.] for p in pairs],rows))==[[0,1,2],[3]]
# 屏蔽存盘，以相同特征测试平局和空序列。
e.write=lambda *args:None
seq={i:[] for i in rows}
z=e.evaluate_pairs(pairs,rows,seq,lambda i,j:0.)
assert z['primary']['ties']==4 and z['primary']['rate']==.5 and z['primary']['p']==1
assert z['nonempty']['n']==0 and z['disjoint']['n']==3
del seq[0]
z=e.evaluate_pairs(pairs,rows,seq,lambda i,j:float(i%2==j%2))
assert z['primary']['n']==3 and z['primary']['wins']==3 and not z['primary']['stable']
"""
    subprocess.run([sys.executable,"-B","-c",script],cwd=root,check=True)

