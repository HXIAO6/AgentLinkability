# Core03 多轮对话交接

在 D:/AgentLinkability 用已有 .venv。先看 PLAN.md 和 runs/controlled/core03/report.md。数据为 Allen Institute for AI 的 [WildChat-1M 首分片](https://huggingface.co/datasets/allenai/WildChat-1M/tree/f12f35c1a0a6084770f68fa40a6167d36b1984e1)，ODC-BY 1.0，Zhao 等人。来源与桌面论文摘要涉及方法的关系见 ../core02/README.md。本次复用其已核验的原始文件。无须登录或同意其他条款。不得公开分片和逐条记录。

## 数据和模拟流程

history.py 在内存用散列地址和两项请求头临时分组。仅保留有时间、未标注 toxic 或 redacted 的 Chinese 对话，取前六条非空处理范围内以用户开头的片段，首句去空白小写后去重保留最早一次。前半段含奇数中位，每个来源至少十场。时间戳仅用于排序，不能排除重叠。连续性判断见 related，短句或衔接词或三字符重合。缺助手答复不进分母。counts.npy 依次是打乱来源、前后半段、首答无征询/有征询及次答无征询/有征询、机会数/延续数/短句数/核实/比较/表达/细节/调整/其他。短句至多20字，意图按规则优先命中。history.json 中 rho 是来源内两半比率的 Pearson 相关，非秩相关。

sim.py 抽样概率与措辞生成分离。session.py 让执行助手在同一场内保留完整工具上下文，模拟用户只读可见聊天。跨场无记忆，系统提示不带偏好。种子 303 打乱计数，330 配对，42 排程，33000 加排程位置及轮次决定独立行为。云端生成文本不保证相同，保存实际输出用于离线核验。private 下按 sid 保存开场、对话、各轮状态与生成、工具参数和返回、用量与结果。未保存推理内容和凭据。observer 只有随机场号与工具事件。生成提示可用 sim.prompt 重建。采集开始后新增的 audit.py 只做离线复核，另存同名副本并纳入最终清单，不属于事前冻结。

## 执行记录和复核

在项目根目录，进程内 PYTHONUTF8=1。首次按顺序执行 history.py、core.py 检查、core.py --live。不要再次发起已采集请求。若中断，先查 run.log 开始和结束集合及进程，缺结束的会话要核账，禁止手动抹掉标记。核对 pins.json 及运行时源文件快照。已完成批次仅执行以下离线命令。

~~~powershell
# 重放工具、复算统计并逐轮核对行为。
.\.venv\Scripts\python.exe -B experiments/core03/evaluate.py
.\.venv\Scripts\python.exe -B experiments/core03/audit.py
~~~

分析依赖 ../core01 的 collect.py、analyze.py、check.py。置换种子 301，自举 302，存于 analysis/arrays.npz。所有层内异人均为负例。区间只覆盖固定四题的来源抽样不确定性。无用户真实性鉴别、长期追踪或真实个人识别结论。
