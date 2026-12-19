"""从任务元信息提取类别和重复标志，标题仅在本机内存判定，不保存文本。"""
from project import *
import re
def category(s):
    # 限定粗粒度任务类别。模糊标题保留为未分类，不能冒充人工意图标注。
    for i,p in enumerate([r"\b(fix\w*|resolv\w*|bug\w*|crash\w*|repair\w*|incorrect|error)\b|修复|修正",
        r"\b(test\w*|specs?|coverage)\b|测试",
        r"\b(doc\w*|readme|guides?|tutorial\w*)\b|文档",
        r"\b(upgrad\w*|bump\w*|dependenc\w*|workflow\w*|ci|build\w*|docker\w*)\b|构建|依赖",
        r"\b(refactor\w*|clean\w*|remov\w*|simplif\w*|optimi\w*|replac\w*|migrat\w*)\b|重构|优化|移除",
        r"\b(add\w*|implement\w*|introduc\w*|creat\w*|support\w*|enabl\w*|integrat\w*)\b|新增|实现|添加",
        r"\b(updat\w*|chang\w*|improv\w*|enhanc\w*|modif\w*)\b|更新|修改|改进"]):
        if re.search(p,s):return i
    return -1
def tasks():
    cols="id repository.full_name creator.id creator.type custom_agent.id custom_agent.is_automation automation_id name".split()
    t=project(T,0,cols).select(cols)
    seen={}
    results=[]
    for batch in t.to_batches(10000):
        for tid,repo,user,typ,custom,auto,job,title in zip(*(z.to_pylist() for z in batch.columns)):
            s=(title or "").strip().lower()
            # 数字、版本号和网址归一后完全相同的标题视为模板风险。
            text=re.sub(r"https?://\S+|\d+"," ",s)
            norm=" ".join(re.findall(r"\w+",text))
            dup=seen.setdefault(key(norm),len(seen)) if len(norm)>=8 else None
            results.append([key(tid),key(repo),key(user),typ,bool(custom or auto or job),category(s),dup])
    store("tasks.json",results)
    print(len(results),sum(r[4] for r in results),Counter(r[5] for r in results),flush=True)
def branches(i):
    cols="base.ref pull_request_artifact.id remote_steerable".split()
    # 与已核验会话同一版本同一行序。单独保留投影校验文件。
    t=project(S,i,cols).select(cols)
    rows=[]
    for batch in t.to_batches(10000):
        for branch,pr,remote in zip(*(z.to_pylist() for z in batch.columns)):
            rows.append([key(branch),key(pr),remote])
    assert len(rows)==len(read(f"s{i}.json"))
    store(f"branch{i}.json",rows)
    print(i,len(rows),sum(not r[0] for r in rows),flush=True)
if __name__=="__main__":
    import project as mod
    mod.store=lambda n,v:store("context_"+n,v)
    if not (ROOT/"tasks.json").exists():tasks()
    for i in range(3):
        if not (ROOT/f"branch{i}.json").exists():branches(i)

