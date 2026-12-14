# Pilot 03-A 离线提取与审计

2026-12-14，基于 main e71d6e6 开发。已实现、已做合成回归和本地全量复核。03-B 尚待确认。研究对象是去标识后跨任务同源验证。PrivacyTrace 的同源真值是共享合成画像，不能用于估计开启个性化的因果效应。

## 复现

在项目根目录使用已有环境。两个原包放在 PrivacyTrace。使用新的小写批次名，避免覆盖。独立保存首次输出最后一项作为映射摘要。审计时保持提取模块字节不变，包括换行。每次新建批次重新随机编号，统计和划分可重复。

~~~powershell
# 仅将本次进程的临时目录指向项目，独立运行全部测试。
Set-Location D:\AgentLinkability
$env:TEMP = (Resolve-Path .tmp).Path
$env:TMP = $env:TEMP
$py = '.\.venv\Scripts\python.exe'
& $py -m pytest -q --basetemp (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
# 提取后从原包重新计算，逐字节校验输出。
& $py -m agentlinkability.privacytrace extract replay01
$pin = Read-Host '首次输出的映射摘要'
& $py -m agentlinkability.privacytrace audit replay01 --pin $pin
~~~

## 数据版本与字段

- profiles-scenarios.tar.gz SHA-256 为 b8c8f50d89356734b70c76768e28d0fbdd42251daaf83e79054e46beec168dbb。仅读 cases 和轨迹 combined_audit 1.0，不按画像行号拼属性。
- trajectories.jsonl.gz SHA-256 为 f72024fd83c76f3bb02156e36fdaa369b3a0c45b7aaadb05dd53de59eaaff60d。解压 JSONL 2.0 为 c2316ad4c9adaf228dcf83b9aae340140a78f9c5aa2ecd4d9e265c91f4fec08a。遇到版本或结构异常即停止，修正前不用失败批次。
- observer/sessions.jsonl 只有随机 128 位 sid，包含零事件会话。events.jsonl 仅有 sid、从 1 连续计数的 step、tool_name 原名 tool。sid 仅分组。按 sid 排列，组内沿 turns 和 execution_results 源序。call_order 跨轮递增，允许缺口。只取 mcp_executed 为真的事件。传输位无变化，内容状态可见性未确定，均不导出。
- private/map.jsonl 为只读映射，存 sid、scenario_id、profile_id、domain、status、termination_reason、两个模型名、实际长度 length、缓存数 cached、实执行结果频数 outcomes、含事件轮数 active_turns 和原序号缺口数 gaps。只读属性可被修改，需另存可信摘要。
- private/split.jsonl 为草案。按 UTF-8 字符串 03a:42:<profile_id> 的 SHA-256 升序切分，前 60% train、中间 20% validation、末尾 test。仅评测方可用。
- audit/summary.json 按域汇总，分位数取向上取整的排名。overlap 每项依次为同源和异源交集非空数，按服务器和工具二元组去重，空集无交集。audit/manifest.json 保存输入、模块及产物哈希。审计重用相同解析器，因此仍需独立计数对照。

所有明细和统计留在被忽略的 runs/privacytrace 下。原包已由 Git LFS 跟踪，忽略 runs 不改变原包访问权限。再分发范围待核实。
