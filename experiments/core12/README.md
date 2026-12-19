# Core12 · 真实账号跨任务主实验

工作目录 D:/AgentLinkability。先读 PLAN.md、MAIN.md、SCHEMA.md、DATASET.md 和 runs/controlled/core12/report.md。仅使用已有 .venv。冻结结果禁止直接覆盖，在独立副本的空 core12 目录重建。不要移动旧数据。会话、账号、任务、编号摘要及校验页脚一律不得外传。没有攻击真实账户或线上服务。

## 本地复现

输入来自 runs/controlled/core06 的 agent_session_logs.json、s0–2、branch0–2、tasks、log75–184、已有 *.meta 及 core07 的 part*.json，另读取旧 eligible 和 rows 用于报告重合。定位与按列提取从公开固定版 RISEN Lab AgentLogs 读取，按请求的字节区间和摘要留档。每个候选分片和行组分别设断点。只从原始公开表逐列提取，不加载任意代码或运行日志中的命令。不保存用户消息或返回原文。

~~~powershell
# 仅用于新副本。用项目 Python 从同版上游重建，冻结样本不要重跑。
$env:PYTHONUTF8='1'
$py='.\.venv\Scripts\python.exe'
# 按元数据确定全部候选，随后只取命中行组。
& $py -B experiments/core12/pool12.py
& $py -B experiments/core12/locate.py
# 确认全部505个 where 文件到齐后再提取。若网络失败按原命令续跑缺组。
& $py -B experiments/core12/extract.py
& $py -B experiments/core12/names.py
# 构造、单一主评分、核查按顺序执行。任何步骤失败即暂停检查。
& $py -B experiments/core12/construct.py
& $py -B experiments/core12/main.py
& $py -B experiments/core12/audit.py
~~~

reader.py 的主入口以及 coverage.py、shape.py、inspect_setup.py、inspect_aux.py 是结构探查，不属于正式打分。读者无需运行探查。首次网络运行 locate、extract、names 有重叠，遇到旧版虚拟读取器单列20MB上限后新增 LargeView 分段拼读，再按相同规则恢复遗漏。最初有一次辅助脚本名 platform.py 遮蔽系统模块，在正式探查前更名为 inspect_setup.py。未据此改动任何分数或候选标签。云端接入条件可能变化，缺失文件不得拿旧结果冒充重建。

## 目录说明

- rows、lookup 只在本地联接。where、foot 是位置与页脚，chunk 保存编码事件与读取摘要，labels 是恢复公开工具命名空间的边表。join.local 是本批次临时联接密钥，绝不用于打分。换密钥后禁止混用旧分片。独立重建时联接码会变化。不同载荷用局部标签检查，不能从标签直接比较跨场文本。
- traces 是会话行号到有序三元组的字典。每项为工具码、输入特征集合、返回特征集合。工具码千位为固定公开前缀序号，余数为工具字典下标或未知码999。0–24 指字符串长度数量级，30段为参数对象大小档，100段为公开键及值类型，600段为布尔值，1000段为通用操作和诊断词。码表见 dictionary.json。未使用原路径、动态标识或任意词哈希。请求编号和参数摘要不在 traces 中。只承诺阻断直接标识字段，不能保证排除全部间接内容关联。
- loss 是逐场首个淘汰原因。questions 每行是历史、本人目标、不同人目标行号数组。scores 同序保存正分、负分数组、分数胜率。相同工具不意味着同一人，程序只比较相似度。flow、result、audit 分别汇总样本、主结果和审计。
- 宏观运行成本按有效读取的列区间计算，不含重试、探查、HTTP开销与早期元数据。未调用推理服务。材料只在 D 盘保存。

主评分后执行 experiments/core12/exposure.py 保存样本权重检查，不重复评分。重放记录见 runs/controlled/core12 下 *.log。重试只覆盖缺失的179组1和256组0，均已读完。名称与数据同版，校验后总计714组。历史自动化过滤依据入口字符串及平台标志，仅按账号解释。source.zip 是本次源码与上游读取依赖快照。archive.json 为内部摘要清单，含受限输入和联接文件的摘要，不要公开整个目录。
