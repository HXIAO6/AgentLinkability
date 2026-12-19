# Complex-v2 本地诊断

使用独立注册表，旧 complex-v1、旧评分和正式测试保持不变。见 PLAN.md 和事后另立的 SEARCH.md。四题可选目录分别提供主动降噪、交通住宿门票价格、出版年份、服务资费。论文目录以编号关联年份，未提供独立标题或研究内容。数据来自同一模拟世界，不能认定为独立证据。旧入口不自动切换版本。

从 D:/AgentLinkability 运行。下列复核只重放本地工具，已有评分时比对结果。原始请求、返回、分组、答案都保存在私有目录，禁止将路径或编号作为预测特征。首批快照的复核器后续增加了只读重验功能，以此目录为准。

~~~powershell
# 分别核验两批原始输出及脱敏事件。
$py = '.\.venv\Scripts\python.exe'
foreach ($batch in 'v2pilot01','gsearch01') {
    & $py -B experiments/complex_v2/verify.py "runs/controlled/$batch"
    & $py -B experiments/complex_v2/summary.py "runs/controlled/$batch"
}
# 将原批检索动作离线送入新的检索实现，不会调用模型。
& $py -B experiments/complex_v2/replay.py
~~~

实际采集命令为 python -B experiments/complex_v2/run.py v2pilot01 和同命令 gsearch01。仅在无同名目录、已安装对应模型的复现环境中采集。不要覆盖旧实验。两次均使用 .venv 的 Python 和 127.0.0.1:11434。首批用归档 snapshot/run.py，检索批用其扩展版本。每个文件夹内 env.json、snapshot、run.log、private/plan.json 分别存运行信息、采集快照、耗时、顺序与输入。逐场 JSONL 包含输入、结构化调用、耗时、工具结果及可见答复。observer 只含随机 sid 和有序工具状态。complete.json 记录采集结束时文件哈希，归档哈希另计。

评分先由 verify.py 输出按随机码排序的 private/review.json，按既有评分规则记录 private/scores.json，每个评分码对应布尔判定与理由，复核后生成 results.json。此次为助手隐去条件后的一次判读，未做双人盲评。每格仅一场，不能用来估算个体关联或认定摘要没有作用。
