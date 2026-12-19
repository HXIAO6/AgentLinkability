# Core06 真实轨迹交接

项目 D:/AgentLinkability，Git 基线 f39008d，沿用 .venv。先读本目录 PLAN.md、LOG.md、SCORE.md 和 runs/controlled/core06/report.md。实验为离线观察性研究。没有推理 API 或模型训练，没有操作线上仓库。不尝试识别个人。原始名称、编号、标题、参数与映射不得外发。元数据页脚可能包含列统计样例，哈希键可被猜测，整批仅限本机。

## 来源与修改

- [AgentLogs dataset by RISEN Lab](https://huggingface.co/datasets/risenlab/agentlogs) ，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，仓库抽样来源及额外归属见[发布方原说明](https://huggingface.co/datasets/risenlab/agentlogs/blob/main/README.md)。版本 26d873c4774c19038b3bfe53acf5931bf5d5798f。以固定提交 API 的 tree 下 agent_sessions、agent_tasks、agent_session_logs 三个路径建立同名 JSON 文件，结构为 sha 及 parts，保存原文件名、长度和源哈希。按列截取、重编码联接键、标题分类、呼叫去重及匿名评分。只取公开仓库里的云端开发代理任务，不代表全部开发者或消费领域用户。
- [SWE-chat 公开表](https://huggingface.co/datasets/cfahlgren1/SWE-chat)，ODC-BY，版本 f6cbfbbc935ba714a53e093eda99166a39048f2e。复用 Core05/sessions.json，不合并不同数据集账号。原版 SALT-NLP 的提交未变，仍需接受访问条件，没有下载。未重下公开版本。
- 首次联网步骤依次为 source.py 查结构、project.py 读取全会话、logs.py 取第75至184日志分片和 context.py 获取补充字段。均位于 experiments/core06。第0日志片仅作重复调用及字段抽查，不参与评分。*.meta 为列元信息，*.ranges 为读取区间和 SHA-256，含虚拟头部。分块读取检查范围，未下载完整远端文件，不声称已复算远端整表哈希。先前只读的第0片诊断额外列记录为 audit_agent_session_logs0.ranges。当前归档无需联网。
- s0 至 s2 数组顺序为会话键、会话序号、有日志、任务键、账号键、账号类型、仓库键、模型、推理档位、触发方式、起始日、完成日、仓库冲突。branches 记录保存在 branch0 至 branch2，与会话同行，依次为基准分支键、PR 键及能否远程引导。tasks 记录任务、仓库、创建者键、类型、自定义或自动化标记、任务类别、标题模板组。context.py 只在内存使用标题，粗分修复、测试、文档、构建与依赖、重构、开发、更新，按优先顺序首个命中，未做人工准确率评估。不能排除任务模板近重复。
- log*.json 记录会话键、首末日志位置、异常标志、调用键及通用工具序号、原条数。编号重复以首次出现为准。非白名单只记为负一，评分不接触。eligible.json 的字段顺序见 design.Row。observer.json 为内部行号到通用工具序列，仅序列传入 feature。main、within、tight、manual、effort 等逐条结果为锚行、目标行、异人目标行列表、胜率。swap 为甲乙历史、甲乙目标及对应是否胜出。manual 只筛触发名称包含 auto、workflow、api_call、bot 的记录，不能保证自然人。summary.json 为聚合结果。audit.json 是逐对重算与删单仓库诊断。sensitivity.json 为事后检查，非独立测试。

## 离线复核
项目根目录执行，输出文件已存在时逐字节核对，不覆盖。禁止用 -O 跳过断言。frame.py 和 design.py 可额外复核不涉及评分的全表覆盖，二者使用不同筛选层次。全项目测试使用项目内 .tmp。
~~~powershell
# 按冻结顺序复核计分、匹配和稳健性。
$env:PYTHONUTF8='1'
$py='.\.venv\Scripts\python.exe'
foreach($name in 'test_local','score','audit','sensitivity'){
    & $py -B "experiments/core06/$name.py"
    if($LASTEXITCODE){throw '复算失败'}
}
~~~

