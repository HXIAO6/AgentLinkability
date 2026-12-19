# Core02 复现与来源

项目 D:/AgentLinkability。任务由桌面《论文摘要.md》及其流程图启发。文档 SHA-256 为 66AD0110CAF19ABA20F1BC6F2B59D703CD6A4C75999DE173C2FC4C26F66B7247。使用日期 2026-12-18。仅单一 M1 条件验证合成用户同源。先看 HISTORY.md、PLAN.md，再读本地 runs/controlled/core02/report.md。

## 文献落实

- 第 2 篇 [PromptAnonBench 数据卡](https://huggingface.co/datasets/pavidu/PromptAnonBench) 的 WildChat 与 SWE-Chat 部分包含作者标识，访问须登录并同意信息共享。本次没有接受条款或下载其文件。借用分离历史与后续会话的思路。
- 本轮直接使用 Allen Institute for AI 的 [WildChat-1M](https://huggingface.co/datasets/allenai/WildChat-1M/tree/f12f35c1a0a6084770f68fa40a6167d36b1984e1)，[ODC-BY 1.0](https://opendatacommons.org/licenses/by/1-0/)，Zhao 等 [WildChat](https://arxiv.org/abs/2405.01470)。原始数据首个分片 230174129 字节。修改包括中文筛选、按匿名来源临时分组、首问去重、切半、规则计数、聚合分档和合成抽样。原始对话、请求头、哈希地址不送给推理服务。压缩分片含原始字段，只存被忽略的 source 目录，禁止公开或直接分享。
- 第 6 篇 [UserToolBench §3](https://arxiv.org/html/2608.10042v1) 启发持久偏好和跨主题决策。此处把分档转成历史摘要直接传入，不复现其多轮历史推断。统一当前请求，避免独有措辞直接泄漏人物。第 3 篇 [Beyond the Login](https://aclanthology.org/2026.findings-aacl.53/) 启发困难异人配对。
- 第 7 篇 [Web 会话关联](https://epub.uni-regensburg.de/21103/1/Paper_PUL_nordsec_published.pdf) 启发只用可见事件构造会话表示，跨任务打分，不复用其具体分类器。第 8 篇[页面](https://aejournals.org/index.php/AEJ/article/view/3283)描述的是任务环境识别，未独立核实其数据集，不引用成绩作为个体关联证据。第 1、4、5 篇主要用于明确观察权限与固定模型边界。

## 执行和恢复

~~~powershell
# 已完成时只走下面的离线检查，禁止覆盖采集。
Set-Location D:\AgentLinkability
$py = '.\.venv\Scripts\python.exe'
& $py -B experiments/core02/evaluate.py
~~~

历史执行顺序为 source.py、history.py、core.py --live、evaluate.py，均使用上述解释器及 -B 参数。首次下载中断后用 source.py 分段补齐，校验上游哈希后移除本次重复残片。前两步仅用于全新空目录复现，先建 runs/controlled/core02/source，避免覆盖历史。core.py 无参数仅校验设计及配置。--live 有费用，不能在已完成目录重放。任何中断先核对 run.log 的 start、end 和 private 文件。未完成批次只有匹配全部落盘记录且确认停止原因后才允许续跑。新的研究批次另开目录。项目已有 pyarrow、requests、NumPy，不安装新包。

## 字段

history.json 含母体统计，halves.npy 为随机重排的来源×前后半×八维均值，无映射。奇数条时前半多一条。env.json 保存模型参数、分层分布和完整固定题干。snapshot 固定开跑时代码，pins.json 固定输入指纹，private/plan.json 仅含合成人物及映射。所有 sid 独立随机。observer 只导出 sessions 与 events，analysis/arrays.npz 存四任务七维特征、六组得分、置换及重采样。report.json 中 positive 和 negative 为六个任务对的总数。汇总和个体数据均保留在 runs。archive.json 另记全批指纹。
