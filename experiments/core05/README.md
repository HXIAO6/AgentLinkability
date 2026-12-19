# Core05 复现入口
项目 D:/AgentLinkability，Git 基线 f39008d，原 .venv。先读 PLAN.md、TRACE.md、SIM.md 和本地 runs/controlled/core05/report.md。原数据、分组、逐条结果与归档均在忽略目录。只供本地研究，不展示或外传原文、标识或映射。没有训练模型，没有调用推理 API。

## 数据与许可
- [THU-CoAI CrossWOZ](https://github.com/thu-coai/CrossWOZ) 由 Zhu 等发布，仓库标注 Apache 2.0。保留三个原始 zip 及 public.log 中的 SHA-256。初始普通下载超时，改由 public.py 校验分块位置与 ZIP 校验码。验证和测试用于行为覆盖，训练包未拟合。用户轮要求前两轮为用户、助手。按上一用户标注域限定，排除纯新域，保留社交收尾。正类为 Select 或 Request、Inform 中除名称、none、源领域外的槽位。Inform 可含普通属性陈述，Select 也不等同最终购买，不能等同个人偏好。开发时看过验证集标签种类和槽位，规则固定后评估测试集。test_counts.json 各对话按旧/新、真值、预测排列，标签明细可重叠。
- [AllenAI WildChat-1M](https://huggingface.co/datasets/allenai/WildChat-1M/tree/f12f35c1a0a6084770f68fa40a6167d36b1984e1)，Zhao 等，ODC-BY。0至4号复用旧分片，第5号由 extra.py 读取 Core04/index.json 后核验。labels.json 在 Core04 每条记录末附新首追、新再追、疑似换题三项。原八列逐条验证。次追只考虑首追同题且有下一助手回复。新语义规则仍受旧连续性判定限制。拟合旧五片全部决策会话，外部第5片舍弃与前片重叠的第98日。模拟后续使用 playback.play 替代 Core04 dialogue.play，调用接口不变，原配置仅供获授权后的合成实验。behavior.realized 依实际生成话语更新下一步，不把意图计划直接当成行为。若判换题则当前用户发言仍会送给助手，此后不再生成。samples.json 是行为抽样，未经过文字模型。
- [cfahlgren1/SWE-chat 数据卡](https://huggingface.co/datasets/cfahlgren1/SWE-chat/blob/f6cbfbbc935ba714a53e093eda99166a39048f2e/README.md)，[SWE-chat 论文](https://arxiv.org/abs/2604.20779)，公开版本标注 ODC-BY。引用并修改为按列聚合、匿名重编码、通用工具序列、配对统计。meta.bin 含列统计，限制在本机。公开表共2692480行，按文件页取11列，跳过正文、路径和参数，保留重编码日期、会话顺序及来源、仓库编号，不恢复身份。ranges.json 记录字节范围摘要，含虚拟文件头。前景任务为首提示的模型标注意图。u为提交作者代理，d为仓库代理，matched.json 每行依次为严格模式、锚点及正例在筛后列表的位置、异人数量、胜率。模型、助手、仓库、日期、作者和意图不进入工具打分。时间按起始日而非结束日。未验证账号与交互者一一对应。开放版本与 [SALT-NLP](https://huggingface.co/datasets/SALT-NLP/SWE-chat) 版本有别，source.json 是后者元数据，仅做访问判断，没有取其受限数据。不要运行 data.py 的下载入口。
- [TAU-USI](https://huggingface.co/datasets/cmu-lti/tau-usi/blob/main/README.md) 去除标注员编号，有限制条款，未申请、未下载。仅适合按其许可进行总体评估。 [AgentLogs](https://huggingface.co/datasets/risenlab/agentlogs) 提供 GitHub 云端会话与日志，任务发起人并不保证逐轮操作者，可作外部验证候选。未采集正文。

## 命令与依赖
首次联网顺序为 public.py、columns.py、extra.py，已有文件无需再下载。使用上轮 experiments/core04 的提取、预测、用户动作模型及生成网关代码。checks.py 还需要 Core03 的 private 记录。执行记录及原位校验见 replay.log。禁止以 -O 禁用断言。
~~~powershell
# 项目根目录下，命令仅在本地读取已存数据，已有产物按字节复核。
$env:PYTHONUTF8='1'
$py='.\.venv\Scripts\python.exe'
foreach($item in 'crosscheck.py val','crosscheck.py test','wild.py','behavior.py','trace.py','checks.py'){
    # 逐个入口复核，任一失败立即停止。
    $parts=$item.Split(' ')
    $parts[0]='experiments/core05/'+$parts[0]
    & $py -B @parts
    if($LASTEXITCODE){throw '复算失败'}
}
~~~

