# Core10 和 Paper10 复现入口

工作目录 D:/AgentLinkability。先读 PLAN.md 和 runs/controlled/core10/report.md。已完成，不要再次运行冻结批次。输入见 input_hashes.json。私有闭合样本 closed.json、逐例 challenges.json、账本及 simulation.npz 都不能外发。后者含真实计数、噪声后未裁剪向量、可用标志、相邻周索引、真上升标签。risk.json 的 membership 中 0 代表全部，其余键是活跃周数，每项为样本量、平均界、最大界。utility.json 中顺序为高负载、连续重复、显式编辑。原始输出见 fleet.log 与 risk.log。

当次在项目根目录使用 PowerShell 和既有 .venv。仅复现时在独立副本内准备空输出目录 runs/controlled/core10，保留相邻的 Core06 至 Core08 输入和 experiments 下既有依赖。脚本完成后补加了防覆盖检查。随机模拟种子1010和1011，账本用系统随机数，计时和账本内容不应逐字节相同。达到预定重放数即停止。仅编译论文无需运行前两步。论文源为 paper10 下 front、middle、back、evaluation、references 五份 Markdown，生成物不直接编辑。

~~~powershell
# 从项目根目录使用既有环境，以 UTF-8 记录输出。
$env:PYTHONUTF8='1'
$py='.\.venv\Scripts\python.exe'
# 仅空白实验副本运行。先汇总，再做归属与成员分析。
& $py -B experiments/core10/fleet.py | Tee-Object runs/controlled/core10/fleet.log
& $py -B experiments/core10/risk.py | Tee-Object runs/controlled/core10/risk.log
# 排版用 D 盘 .tmp/paper09-tools 中的 typst。编译前保留旧版归档。
& $py -B experiments/paper10/build.py
~~~

archive.json 记录环境、输入及本地文件摘要。source.zip 保存本次脚本和所依赖的摘要器、发布器。审阅包 paper10_review.zip 仅含稿件与图表，不含逐周数据。
