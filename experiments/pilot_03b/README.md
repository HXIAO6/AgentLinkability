# Pilot 03-B 开发集复现

在 D:/AgentLinkability 使用现有 Python 3.13.12 和 NumPy 2.5.3。依赖先前生成的本地 pilot03a 固定清单。若丢失该批次，新提取的随机 sid 会改变指纹，需复核原包、划分和映射后另开版本。不要直接跳过校验。协议在 PROTOCOL.md。

~~~powershell
# 先核验现有开发批次，不会重新训练。
Set-Location D:\AgentLinkability
$py = '.\.venv\Scripts\python.exe'
& $py experiments/pilot_03b/verify.py runs/privacytrace/pilot03b_dev01
~~~

~~~powershell
# 仅在确需重新实验时执行。选择全新的批次名，保留测试日志。
$env:TEMP = (Resolve-Path .tmp).Path
$env:TMP = $env:TEMP
$name = 'pilot03b_' + [guid]::NewGuid().ToString('N')
$out = "runs/privacytrace/$name"
$log = ".tmp/$name.log"
& $py -m pytest -q --basetemp ".tmp/test_$name" | Tee-Object $log
if ($LASTEXITCODE -ne 0) { throw '回归失败' }
# 即使中途退出，也保留已生成的批次文件。
& $py -m agentlinkability.pilot03b $name
if ($LASTEXITCODE -ne 0) { throw '运行失败，查看 run.log' }
Copy-Item $log "$out/tests.log"
Copy-Item experiments/pilot_03b/verify.py $out
& $py "$out/verify.py" $out | Tee-Object "$out/verify.log"
if ($LASTEXITCODE -ne 0) { throw '复核失败' }
~~~

## 本地批次字典

- environment.json 记录基线提交、工作区、命令、版本和开始时间。模块、测试和协议快照优先于基线提交。manifest.json 是上游 03-A 清单。
- model.npz 保存训练 sid 顺序、负例循环偏移、输入均值和标准差、带截距的系数。特征依次为负长度差、Jaccard、余弦、编辑相似度、四项行为差、空会话数。由固定源序列与偏移可重建训练对。
- validation.npz 含 methods、scores、sid、flags。scores 维度为方法、域对、行用户、列用户，对角线为正例。sid 为领域乘用户。flags 末维按非空、任务满足、无应用错误、无跳号排列。
- resampling.npz 含所有抽样权重 weights、各域置换 permutations、方法乘重复次数的 bootstrap 和 null。固定模型，区间不含训练变化。
- results.json 为完整指标。run.log 为运行日志，complete.json 标记计算完成并记录核心文件哈希。另查 tests.log、verify.log 确认验收。归档后追加的报告与验收文件由 archive.sha256 单独记录。
- 具体实测数据及阶段判断见 runs/privacytrace/pilot03b_dev01/report.md。不得将批次上传。
