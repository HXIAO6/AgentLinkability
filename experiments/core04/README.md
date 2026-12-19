# Core04 开发交接
先读 PLAN.md、SIM.md 和 runs/controlled/core04/report.md。根目录 D:/AgentLinkability，Git 基线 f39008d，沿用 .venv 和 Core03 权限，数据仅限本机。使用 Allen Institute for AI [WildChat-1M](https://huggingface.co/datasets/allenai/WildChat-1M/tree/f12f35c1a0a6084770f68fa40a6167d36b1984e1) 的 ODC-BY 1.0 数据，Zhao 等人。复用 core02/source/verified.parquet，另取原始1至4号分片。index.json 来自 https://huggingface.co/api/datasets/allenai/WildChat-1M/tree/f12f35c1a0a6084770f68fa40a6167d36b1984e1/data ，以 LFS SHA-256 校验。本次做中文过滤、分组、去重、分类、汇总、统计预测与模拟。原分片仍含原始敏感字段，不得公开或外发。

## 论文启发
[Mind the Sim2Real Gap](https://arxiv.org/abs/2603.11245) 报告模拟器易过于配合且表达趋同，因此允许收尾、未知意图与澄清，分别验证实际延续和决策动作。[RealUserSim](https://arxiv.org/abs/2605.20204) 指出强指令可能夸大行为，借鉴其真实分布驱动思路。这里只参考论文摘要，未复现其模型和基准。

## 数据约定
来源为散列地址、user-agent、accept-language 共同代理。只取中文、无毒性及脱敏标记、有时间且开头用户和助手有内容的会话。检查前五条，首问去空白、转小写后按来源去重。前400字首个匹配域决定主域，另标记单域。rows5.json 是种子404打乱的来源列表。内层依次为距2023-04-09的UTC日、领域、是否决策题、首答末尾征询、首追类别、首追是否短句、次追类别或负一、是否单域。域依次为编程、学术、旅行、消费、工作、学习、写作、生活。行为顺序见 extract.LABELS。未见下文不代表满意，换题不作同题延续。rows1.json 是初查，日期相对来源最早日，不用于主分析。
main/single/all.json 各来源内为日、域、历史条数、三个标签、三个群体预测、三个历史预测。指标顺序为明确决策追问、延续、延续时短句。其他来源早期全域率向0.5加2个伪观测，再向上级分布回缩8次，依次按域、征询、同来源其他域历史预测。自举固定已拟合概率。单域和全量只作诊断。
model.json 存校准计数和历史频数，trace.json 存240个合成来源各16场的动作样本，不含生成文本。dialogue.play 沿用 Core03 执行接口并新增 model 参数，r 需给 task、sid、seed、history。history 从 Simulator.history 独立抽样并跨场固定，seed 每场独立。不同来源可有完全相同历史。模拟器第二次追问依赖上一次抽中意图，未判定实际生成文字符合意图。最多三轮。generate.py 只用于后续获授权的合成会话，本轮用替身测试。勿将真实原文传给模型。

## 执行记录
首次执行顺序为 fetch.py、extract.py 1、extract.py 5、predict.py 5、validate.py、replay.py。首次单域取列越界已修正，已写主结果按相等复核。首次重放遇到 JSON 数值键字符串化，修正后全部相等。以 predict_ok.log 和 replay_ok.log 为准。已归档批次不要重复创建。根目录离线复核命令如下。
~~~powershell
# 复算原始分片、实际预测、模拟分布和轨迹，不请求推理服务。
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -B experiments/core04/replay.py
# 将测试临时文件限制在项目目录。
$env:TEMP=(Resolve-Path .tmp).Path
$env:TMP=$env:TEMP
.\.venv\Scripts\python.exe -B -m pytest -q --basetemp (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
~~~
