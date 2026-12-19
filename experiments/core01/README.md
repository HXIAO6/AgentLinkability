# Core01 复核入口

假设、条件及检验见 PLAN.md，补充诊断见 DIAGNOSTICS.md。noise.py 为看过主结果后对重复输入的描述性复核。实际结果只保存在被忽略的 runs/controlled/core01。原始采集使用本机 .env 的网关与凭据，进程内覆盖 thinking 和 temperature，对照原批次清单。未更改 .env。环境名称仍是 deepseek-flash 网关别名，底层版本未知。

~~~powershell
# 日常复核仅执行下面两行，不会重新调用 DeepSeek。
Set-Location D:\AgentLinkability
& .\.venv\Scripts\python.exe -B experiments/core01/verify.py
~~~

历史命令均使用 .venv 的 python -B，依次执行 experiments/core01 下 collect.py --live-core01、resume.py、analyze.py、check.py、noise.py、verify.py。前两项为付费采集历史，禁止重放。第三项生成观察者表和一次性分析目录，第四项用独立算法检查，后两项为补充统计与复算。新实验必须使用新批次，不改旧档案。

归档保留 snapshot 原始模块、env.json 配置、pinned.json 输入摘要、run.log 发送与终态、resume_70.json 恢复点、private 下计划和逐场答案/工具调用、observer 下会话与事件、analysis 下报告和矩阵、audit 下脚本与测试快照。arrays.npz 的 scores 维度依次为模式、方法、任务对、用户、用户。顺序见 analyze.py。boot 和 null 为宏 AUC，weights 和 perm 为共同重采样方案。archive.json 为归档索引。不要外传逐条材料、日志或凭据。
