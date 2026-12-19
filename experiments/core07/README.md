# Core07 独立复现入口

根目录 D:/AgentLinkability，基线 f39008d，沿用项目 .venv。先读 PLAN.md 与 runs/controlled/core07/report.md。用 Core06 同版本 [AgentLogs dataset by RISEN Lab](https://huggingface.co/datasets/risenlab/agentlogs)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，版本 26d873c4774c19038b3bfe53acf5931bf5d5798f，其他归属见发布方数据卡和 experiments/core06/README.md。本批由原数据按列截取、重编码、去重并做聚合统计。公开库不等于可公开逐条轨迹。来源代理、键和映射留在被忽略的本机目录，不用于识别自然人。

## 从冻结到检验

1. freeze.py 校验 Core06 的归档清单，排除其日志窗口与试读片全部来源。使用旧任务元数据的分类限定可比性。双向用原 score.swap 和恒零评分器取得四元组，跨仓用原 design.groups。plan.json 的 pairs 是甲乙历史行、甲乙目标行，14 和 3 为锚历史、本人目标、匹配异人列表。行号仅为本地联接键。rows.json 对应 design.Row，lookup.json 指向重新编码的会话。pins.json 仅覆盖事前方案、选择器、名单和旧归档，采集与复核代码在最终清单中另存。名单只读，不能依据结果补选。
2. collect.py 先查剩余分片中各行组的会话列，仅对有候选的行组读取日志序号、解析状态、delta 工具名与调用编号。每片 part*.json 保留总行数、命中行组、去标识后的命中事件和字节范围 SHA-256。请求区间已检查，未校验未下载的整表字节。collect.log 每行是分片号和命中会话数，跨分片可重复。不重新运行联网脚本。
3. evaluate.py 按编号连续性拼接，按场内调用编号去重，复用原14类白名单、评分及跨仓统计。observer.json 仅通用工具编号序列。loss.json 列出不合格行和原因。paired.json 含双向结果、正确对应与互换的分差和连通簇。subsets.json 与 cross_*.json 为各条件逐条结果。双向区间按连通簇有放回抽样10000次，使用每次簇内配对总胜数除以总配对数。连通簇翻转假定零假设下各簇方向可交换，不是随机分派实验。平局计半，互斥子集的精确二项检查去平局。跨仓沿用 Core06 的种子606。
4. audit07.py 重新验证数据隔离与名单，独立重算距离、胜负、簇连通关系和精确翻转概率。复核与原始输出逐字节比较，不允许覆盖。

## 根目录离线复算
~~~powershell
# 在项目虚拟环境中复核已保存的数据，不调用网络或推理服务。
$env:PYTHONUTF8='1'
$py='.\.venv\Scripts\python.exe'
foreach($name in 'evaluate','audit07'){
    & $py -B "experiments/core07/$name.py"
    if($LASTEXITCODE){throw '复核失败'}
}
~~~
全量测试把进程内 TEMP 和 TMP 指向 D:/AgentLinkability/.tmp，使用 pytest -q 并提供独立临时目录。禁止使用 -O。保留 Core06 归档与源码，后续另开批次。
