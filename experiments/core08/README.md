# Core08 同项目关联风险与日志最小化

使用项目根目录 D:/AgentLinkability，Git 基线 f39008d，原 .venv。主实验协议 PLAN.md 和实现细则 METHOD.md。先读 runs/controlled/core08/report.md 和 paper_draft.md。数据均限制在忽略目录。没有付费推理，没有启动模拟器。

## 数据及顺序
使用 [AgentLogs dataset by RISEN Lab](https://huggingface.co/datasets/risenlab/agentlogs) 固定提交 26d873c4774c19038b3bfe53acf5931bf5d5798f，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，原始归属和修改链见 Core06、07 README。Core06 within 用于训练及阈值。Core06、07 双向结果用于事后机制分解。新增测试排除上轮所有冻结账号和仓库及早期正式与探测片涉及账号和仓库。索引和元数据已查看，项目与账号隔离指工具评分样本。不应把此版本重复分析当新盲测。

首次顺序为 prepare.py 冻结名单和主协议，再 fetch08.py 按上轮缓存页脚位置与哈希读取剩余索引和命中工具列。采集运行期间记录 METHOD.md、status08.py 取独立终态列和 mechanism.py 分解旧结果，最后 study.py 与 joint.py 计分。主协议、选择器和名单在 pins.json，细则不在首次钉住的文件中。无需重复下载。状态为记录终态，非 completed 包含取消，不能当作故障原因。非完成预测按类别均衡，报告未加权 Macro-F1。会话集合按实际参与配对的唯一行去重。

## 离线复算
~~~powershell
# 在根目录本地复算并逐文件核对，不再次下载或请求推理。
$env:PYTHONUTF8='1'
$py='.\.venv\Scripts\python.exe'
foreach($name in 'mechanism','study','joint'){
   & $py -B "experiments/core08/$name.py"
   if($LASTEXITCODE){throw '复算失败'}
}
~~~

输入清单、记录键和逐条权重只作本地联接，不能分享。weights.json 按行保存两段日志的内部行号、标签、权重和任务类别组合，primary_scores.json 和各视图的 scores 文件同行。models.json 包含只拟合开发集的参数。report.json 记录全部指标，ablation06/07 和 joint 按原双向样本顺序留存。日志范围摘要以各 part 文件为准。论文草稿用本地聚合数值撰写。

## 原型
minimize.py 提供 Summary.add 和 values，可在本地按会话计算七值摘要。输入只允许白名单工具编号，顺序为 view、bash、edit、str_replace_editor、grep、rg、glob、create、read_bash、write_bash、stop_bash、search、replace、insert。输出依次为读取、编辑、命令、检索的四档计数，后三位为高调用量、连续重复、显式编辑。不会分析命令内容。原型保留一行一场，不能用作匿名化保证。
