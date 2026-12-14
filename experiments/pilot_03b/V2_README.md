# v2 本地复现

协议 V2.md，事后分析 V2_followup.md。需原版 03-A 以及两份原包、现有 Python 和 NumPy。命令从 D:/AgentLinkability 运行。

~~~powershell
# 独立复核已有批次，只打印聚合 JSON。检查脚本依赖同目录 verify.py。
$py = '.\.venv\Scripts\python.exe'
& $py experiments/pilot_03b/check_v2.py runs/privacytrace/pilot03b_dev02
# 仅需重跑时使用新目录，并保存日志。
$n = 'pilot03b_dev02_' + [guid]::NewGuid().ToString('N')
$r = "runs/privacytrace/$n"
$env:TEMP=(Resolve-Path .tmp).Path
$env:TMP=$env:TEMP
& $py -m pytest -q --basetemp ".tmp/test_$n" | Tee-Object ".tmp/$n.log"
if ($LASTEXITCODE -ne 0) { throw '测试失败' }
& $py -m agentlinkability.habits $n
if ($LASTEXITCODE -ne 0) { throw '实验未完成' }
Copy-Item ".tmp/$n.log" "$r/tests.log"
& $py experiments/pilot_03b/check_v2.py $r | Set-Content -Encoding ascii "$r/check.json"
if ($LASTEXITCODE -ne 0) { throw '复核失败' }
~~~

positive、random、real 各有 JSON 汇总和 NPZ 数组。x 为域×用户×六特征，折索引对应训练用户按 profile_id 排序。shifts 为折×域对×偏移。params 每折依次为两个模型的均值、标准差、含首位截距的系数，输入维度分别 6 和 18。scores 为折×方法×域对×行用户×列用户，auc 为前三维，null 为折×方法×置换。域序同 v1。诊断 diagnostics 的 sid 对应 x 前两维，values 依次为任务四类、首轮四类、任务词数、约束数、首轮词数。uncertainty 的 names 对应 corr、boots 列，null 仅四类首轮。habits.json 的 stats 为点估计及区间端点。check.json 的 table 为域对×两侧人数、共同人数、独立期望、相关×四类。complete.json 核对运行核心文件，archive.sha256 另含事后报告和测试。所有明细必须留本地。
