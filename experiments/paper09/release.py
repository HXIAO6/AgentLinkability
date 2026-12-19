"""受信任端的聚合原型。只演示一个固定管理域，绝不能作为对外任意查询接口。"""
from pathlib import Path
import json,secrets,sqlite3
from contextlib import closing

# 固定参数和公开日历的四个期次。实际部署必须另行绑定时钟、身份、范围和持久防回滚存储。
PARAMS="single-domain/v1/7-of-8/50/4"
def geometric():
    # 每次恰好以 7/8 的概率继续计数。两份独立计数之差给出双侧几何噪声。
    k=0
    while secrets.randbelow(8)!=0:
        k+=1
    return k
def combine(records):
    # 同一个管理域内先按账号合并所有项目，任一告警每期至多贡献一次。
    flags={}
    for actor,bits in records:
        if not isinstance(actor,str) or not actor or len(bits)!=3 or any(type(v)!=int or v not in (0,1) for v in bits):
            raise ValueError("仅允许本地账号键和三个二值告警")
        current=flags.setdefault(actor,[0,0,0])
        for j,v in enumerate(bits):current[j]|=v
    return [len(flags)]+[sum(v[j] for v in flags.values()) for j in range(3)]

def post(counts):
    # 不用真实人数决定是否发布。返回固定长度，-1 表示统一不可用标志。
    n,*alerts=counts
    if n<50:return [-1]*4
    return [n]+[min(n,max(0,v)) for v in alerts]

def provision(path):
    # 仅限离线管理员首次初始化。运行时没有自动建账或修复逻辑。
    path=Path(path).resolve()
    with path.open("xb"):pass
    with closing(sqlite3.connect(path)) as db,db:
        db.execute("CREATE TABLE config(id TEXT NOT NULL)")
        db.execute("INSERT INTO config VALUES (?)",(PARAMS,))
        db.execute("CREATE TABLE reports(period INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
def publish(path,period,records):
    # 同一周期的并发请求串行处理。先原子落盘再交付，缓存不存账号或未加噪的计数。
    if type(period)!=int or not 1<=period<=4:raise ValueError("超过固定预算周期")
    uri=Path(path).resolve(strict=True).as_uri()+"?mode=rw"
    with closing(sqlite3.connect(uri,uri=True)) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT id FROM config").fetchall()!=[(PARAMS,)]:raise RuntimeError("配置不一致")
        saved=db.execute("SELECT period,payload FROM reports ORDER BY period").fetchall()
        if [i for i,_ in saved]!=list(range(1,len(saved)+1)):raise RuntimeError("账本不连续")
        if period<=len(saved):
            db.commit()
            return json.loads(saved[period-1][1])
        if period!=len(saved)+1:raise RuntimeError("请按固定期次发布")
        noisy=[x+geometric()-geometric() for x in combine(records)]
        result=post(noisy)
        db.execute("INSERT INTO reports VALUES (?,?)",(period,json.dumps(result)))
        db.commit()
        return result

if __name__=="__main__":
    # 只在项目临时目录运行虚构示例。临时账本不能用于真实服务。
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(dir=".tmp") as d:
        ledger=Path(d)/"demo.db"
        provision(ledger)
        assert combine([("a",[1,0,0]),("a",[1,1,0])])==[1,1,1,0]
        assert post([49,99,2,0])==[-1]*4 and post([52,60,-3,1])==[52,52,0,1]
        for p in range(1,5):
            values=publish(ledger,p,[(str(i),[int(i%2==0),0,1]) for i in range(90)])
            assert values==publish(ledger,p,[])
        try:publish(ledger,5,[])
        except ValueError:pass
        else:raise AssertionError("预算上限未生效")
        print("合成接口检查通过：账号去重、噪声后门槛、裁剪、重复读取和期次上限。")

