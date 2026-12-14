# AgentLinkability

第一阶段实现 office-v1 模拟办公环境、M0/M1 双组会话和去标识轨迹导出。研究问题是仅从工具名称、顺序以及成功或失败状态，能否看出两段不同任务的记录来自同一用户，以及共享画像是否影响这种判断。本阶段验收的是工程流程。

## 快速开始

项目需 Python 3.11+。下面是 Windows PowerShell 命令。应用运行只用 Python 标准库，开发测试用 pytest，可编辑安装由 setuptools 构建。在项目目录运行。项目移动后，已有虚拟环境可先用其中的 Python 重新执行可编辑安装，让命令指向新的源码目录。

~~~powershell
# 把虚拟环境、安装临时文件和测试临时文件留在 D 盘项目里。
Set-Location -LiteralPath 'D:\AgentLinkability'
New-Item -ItemType Directory -Path .tmp -Force | Out-Null
$env:TEMP = (Resolve-Path .tmp).Path
$env:TMP = $env:TEMP
python -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install --no-cache-dir -e '.[dev]'

# 检查输入、跑测试、单跑一条请求，再运行完整离线批次。
& $python -m agentlinkability validate
& $python -m pytest -q --basetemp .tmp/pytest-manual
& $python -m agentlinkability run --backend offline --request-id v7m4 --mode M0
& $python -m agentlinkability batch --backend offline --seed 42

# 将这里替换为刚才命令打印的“输出目录”，可分别审计单跑与整批。
& $python -m agentlinkability audit --run-dir '.\runs\offline\<批次编号>'
~~~

已安装的环境可直接从 $python 赋值开始。当前 D 盘环境用 --system-site-packages 复用了已安装的 pytest，无需重复下载。默认后端是 offline。新运行分配一个随机批次编号，从检查点续跑则沿用原编号。可用 --output-root 选择保存位置。批次种子只控制执行顺序。每次生成新的随机 sid，输出文件按 sid 及会话内步号排序。

## 环境与双组控制

- 附录四表落在 data/private/，12 条请求逐字导入。三名用户共用同一份办公数据和八个工具。北京时间固定为 2026 年 12 月 14 日，查询中的“明天”是 12 月 15 日。
- M0 只收到共同系统提示与当前请求。M1 使用相同用户消息，在系统提示最后追加一行对应共享摘要。模型可用的八个工具及其顺序一致。每次运行用全新消息和只读夹具实例。
- 八个工具是 calendar_search、calendar_detail、calendar_freebusy、calendar_find_slot、document_search、document_metadata、document_read、document_compare。时间用 +08:00 的分钟级 ISO 8601 表达，区间左闭右开。工具返回固定的 ok/data 或 error/code。周报任务在搜索时限 published 和 weekly。
- 会话把模型声明的一批调用按数组顺序执行，完整回传后才发起下一轮。该顺序是模型的声明顺序。上限为 10 次工具尝试和 11 轮模型决策。通信错误中规定可重试的情况每轮最多多试一次，已处理的工具不会重跑。
- 离线脚本根据请求文字走四类路径，从工具返回构造最终答复。它不看画像，也不读取评测卡片。两组路径在本批一致，属于脚本的预期行为。

## 模型结束状态

| 接口返回的 finish_reason | 会话处理 |
| --- | --- |
| stop | 有非空答复且无工具调用时计为 completed，空答复记 EMPTY_RESPONSE |
| tool_calls | 校验调用列表后执行并回传，继续等待模型的下一轮 |
| length | 记为 truncated / MODEL_LENGTH |
| content_filter | 记为 failed / MODEL_CONTENT_FILTER |
| 缺失、未知或与工具列表矛盾 | 记为 failed / PROTOCOL_ERROR |

截断或内容拦截会保留此前已经执行的工具事件。当前轮的部分答复和未完整声明的调用会被丢弃。

## 批量中断恢复

新批次启动后会立即打印编号。中断后在同一项目目录用该编号续跑，若原来指定了 --output-root，续跑时也要指定同一路径。

~~~powershell
# 新开一批离线会话，记下命令打印的批次编号。
& $python -m agentlinkability batch --backend offline --seed 42

# 中断后填入原批次编号。种子和后端会从检查点读取。
& $python -m agentlinkability batch --resume '<原批次编号>'

# 检查最终输出，使用命令打印的输出目录。
& $python -m agentlinkability audit --run-dir '.\runs\offline\<原批次编号>'
~~~

- 检查点在 runs/.checkpoints/<批次编号>/private/。每个会话结束后单独提交到本地数据库。已保存的完成、失败和截断会话会直接复用。中断时尚未提交的离线会话，从该会话开头用原 sid 重新执行。
- 续跑会核对后端、种子、排程、数据和夹具哈希、提示、工具定义、调用额度、模型设置和执行代码。真实接口另核对端点指纹，密钥不保存。配置有变动时会停止续跑。以后如果一场真实会话中断在提交前，程序会停止自动续跑，因为外部接口可能已经收到请求。
- 同一批次只允许一个进程执行。24 个会话全部提交并通过审计后，才发布到 runs/<后端>/<批次编号>/。对已经发布的批次再次执行 --resume，返回已有结果。检查点保留在私有目录，分享时只复制最终批次中的 observer/。

同一任务可按固定输入重复执行，例如 `python -m agentlinkability batch --backend offline --task B --repeats 5 --seed 42`。每个请求和模式都执行 5 次，共 30 次独立会话。续跑会从检查点恢复任务和次数，私有标签用 `repeat_id` 区分重复，模型消息和观察者文件没有该字段。

## 输出与人工评分

| 产物 | 用途 |
| --- | --- |
| observer/sessions.jsonl | 每个会话一行，仅含 sid，用于还原零调用会话 |
| observer/events.jsonl | 每个尝试一行，仅含 sid、step、tool、status。未注册的工具只记 UNKNOWN |
| private/labels.csv | 请求、用户、任务、模式、会话状态、调用次数、模型重试及失败码 |
| private/review.jsonl | 最终答复与初始为 pending 的答案、偏好评分 |
| private/manifest.json | 环境、四张输入表和工具的哈希、提示版本、模型、参数、软件版本、种子、额度及用量 |
| private/summary.md | 两组运行和初始评分快照，以及六个模式内配对示例 |

给观察者交付时只复制 observer/。data/private/、data/eval/ 和批次 private/ 由研究者保管。主导出未开启参数数量。可按 [office-v1 评测卡片](data/eval/office-v1.md) 手工复核答案。评分更新在 review.jsonl 中，运行时的 summary.md 保留初始快照。audit 会逐条将 labels.csv 的请求、用户和任务与冻结的 mapping.csv 比对，重新计算四张输入 CSV 和环境 JSON 的 SHA-256 并核对清单。审计旧批次时需要保留当时使用的原始文件字节，包括行尾。

## 后续真实模型配置

真实适配器走 OpenAI 兼容的 POST /chat/completions，由模型在 tool_choice=auto 模式自行决策。用当前终端的环境变量配置，参见 [.env.example](.env.example)。程序不会自动加载 .env。

| 环境变量 | 设置方法 |
| --- | --- |
| AGENTLINKABILITY_BASE_URL | 供应商接口基址，通常以 /v1 结尾。程序追加 /chat/completions |
| AGENTLINKABILITY_MODEL | 支持工具调用的模型名称或部署名称 |
| AGENTLINKABILITY_API_KEY | 由终端环境提供的密钥 |
| AGENTLINKABILITY_TEMPERATURE | 默认 0.2。设为 omit 时完全省略，DeepSeek 首轮使用 omit |
| AGENTLINKABILITY_THINKING | 设为 disabled 或 enabled 时发送对应开关。未设置或设为 omit 时省略该字段 |
| AGENTLINKABILITY_TIMEOUT | 单次请求超时，默认 60 秒 |

确认模型、端点、运行位置和预算后，可先用以下单跑命令核对真实接口。缺少前三项中的任何一项，程序会在发送请求前报错。服务商自己的提示缓存策略需要在选定服务商后核实。项目本身每次重建会话，不复用缓存上下文，并发送 Cache-Control: no-store。

~~~powershell
# 仅在已安排真实单跑并设置好环境变量后执行。
& $python -m agentlinkability run --backend live --request-id v7m4 --mode M0
~~~

### DeepSeek 首次单跑

DeepSeek 的 Chat Completions 接口支持工具自动选择和顶层的 `thinking: {"type": "disabled"}`。程序收到 `tool_calls` 后在本地执行工具，用原 `tool_call_id` 回传结果。显式启用 thinking 时，工具轮的推理字段仅在同一会话内回传，不写入产物。本次按官方格式做模拟测试，`cf.api.fan` 对模型名和字段的支持待实际单跑确认。[DeepSeek 工具调用文档](https://api-docs.deepseek.com/guides/tool_calls) · [思考模式文档](https://api-docs.deepseek.com/guides/thinking_mode)

先在本地环境变量配置 AGENTLINKABILITY_API_KEY，再在能读取该变量的 PowerShell 中运行。下面的命令只发起一场会话，工具调用可能引发多轮模型请求。

~~~powershell
# 使用当前项目的 Python。密钥由本地环境提供。
Set-Location -LiteralPath 'D:\AgentLinkability'
$env:AGENTLINKABILITY_BASE_URL = 'https://cf.api.fan/v1'
$env:AGENTLINKABILITY_MODEL = 'deepseek-flash'
$env:AGENTLINKABILITY_TEMPERATURE = 'omit'
$env:AGENTLINKABILITY_THINKING = 'disabled'
.\.venv\Scripts\python.exe -m agentlinkability run --backend live --request-id v7m4 --mode M0
~~~

单跑后，到命令打印的目录查看 `private/labels.csv`。正常完成时 `run_status` 为 `completed`。产物审计通过只说明文件结构和输入对应正确，接口失败也会保留产物。

预算从单跑清单里的 prompt_tokens 与 completion_tokens 起算。分别乘供应商每百万输入、输出 token 的单价，再除以一百万并相加。用多类任务单跑估算均值，再按计划会话数扩展。传输重试可能另外计费，失败请求的用量不一定由接口返回。离线清单的 usage 为 null。

## 项目结构

~~~text
AgentLinkability/
├─ src/agentlinkability/
│  ├─ __main__.py                # 命令入口
│  ├─ inputs.py、planner.py      # 附录校验、双组输入与排程
│  ├─ tools.py、registry.py      # 八个工具、参数约束与错误码
│  ├─ providers.py、offline.py  # 真实接口协议和离线脚本
│  ├─ runner.py                 # 单会话循环、结束状态与重试额度
│  ├─ checkpoint.py             # 私有检查点、并发锁、断点续跑
│  └─ export.py、review.py       # 白名单导出、审计和私有汇总
├─ data/
│  ├─ private/                  # 附录原始四表
│  ├─ fixtures/office-v1.json   # 5 场会议与 5 份文档
│  └─ eval/office-v1.md         # 独立人工评分卡片
├─ tests/                       # 单元、协议和端到端测试
├─ runs/
│  ├─ offline/                  # 已发布的离线批次
│  └─ .checkpoints/              # 研究者私有的恢复数据
├─ pyproject.toml
├─ .env.example
└─ .gitignore
~~~

## 本次修复验收

在 D:\AgentLinkability 使用 Python 3.13.12、pytest 8.4.2。重新关联了移动前已有的虚拟环境。清空模型凭据后执行：

~~~powershell
# 重跑全部测试，临时文件留在项目目录。
& $python -m pytest -q --basetemp .tmp/pytest-repair-acceptance
# 核对冻结输入、执行 24 次流程并审计同一批次。
& $python -m agentlinkability validate
& $python -m agentlinkability batch --backend offline --seed 42
& $python -m agentlinkability audit --run-dir '.\runs\offline\7fcf8919076341fb8773a131cd53bc81'
& $python -m agentlinkability batch --resume '7fcf8919076341fb8773a131cd53bc81'
~~~

- 111 项测试通过。新增测试覆盖模型结束原因、双组内同时交换两个用户的请求编号、清单与原表哈希变化、会话执行进程硬退出、发布前中断、续跑配置变动和并发保护。
- 新批次 24 次离线会话完成，M0 和 M1 各 12 次，合计 36 条事件，失败、截断、重试、工具错误和零调用均为 0。再次续跑显示已保存 24/24，会话没有重跑，输出目录一致。两份历史离线产物也通过了独立审计。[新批次摘要](runs/offline/7fcf8919076341fb8773a131cd53bc81/private/summary.md)
- 本次仅用离线脚本和模拟 HTTP 验证。真实供应商的响应和实际费用仍待实测。

## 第一阶段验收记录（历史）

实际环境为 Windows、Python 3.13.12、pytest 8.4.2。执行了可编辑安装、输入校验、全套测试、一次离线单跑、一次种子为 42 的离线批次，以及对两次产物独立运行 audit。还与两份 Markdown 原文独立复核了四张表、共同系统提示和全部 10 条办公记录。

| 验收项目 | 测试名或命令 | 结果 |
| --- | --- | --- |
| 附录映射和双组控制 | test_pairs_share_only_the_intended_inputs、test_seed_shuffles_only_plan_order、test_invalid_tables_are_rejected | 通过 |
| 八个工具和时间、版本边界 | test_each_tool_success、test_each_tool_errors、test_half_open_boundary_and_empty_results、test_freebusy_merges_adjacency、test_document_filters_sort_and_normalize_title | 通过 |
| B、D 各两条路径相互核对 | test_b_independent_paths_use_same_earliest_start、test_d_compare_matches_separate_reads | 通过 |
| 零调用、协议、多调用和恢复 | test_zero_call_and_empty_reply、test_multi_call_serial_order_and_original_id、test_invalid_and_unknown_can_recover、test_zero_call_and_failed_sessions_are_preserved | 通过 |
| 十次上限、重试和重置 | test_exactly_ten_attempts_then_final_decision、test_exactly_ten_then_extra_call_truncates、test_over_budget_batch_runs_only_remaining_calls、test_retry_does_not_repeat_tool_execution、test_retry_stops_at_once、test_sessions_reset_and_have_independent_random_ids | 通过 |
| 哨兵隔离及审计反例 | test_sentinels_never_reach_observer、test_audit_rejects_invalid_observer_rows、test_cli_audit_rejects_extra_observer_file_and_label_mismatch | 通过 |
| 无凭据离线及完整配对 | test_offline_batch_cli_without_credentials、test_single_cli_no_overwrite_and_no_counter_reuse、test_live_missing_config_never_creates_output | 通过 |
| 真实接口协议 | test_live_adapter_and_loop_with_fake_http 和 test_providers.py | 模拟 HTTP 测试通过 |
| 全量测试 | python -m pytest -q --basetemp .tmp/pytest-acceptance | 84 通过，0 失败 |
| 单跑产物 | run --backend offline --request-id v7m4 --mode M0，另行 audit | 1 会话，1 事件 |
| 24 会话产物 | batch --backend offline --seed 42，另行 audit | 24 会话，36 事件，M0/M1 各 12 会话 |

- [本次单跑摘要](runs/offline/6c3ea3cc06814cf08f0fc014f13bd18c/private/summary.md)
- [本次 24 会话摘要](runs/offline/ce31a9bdce53445cabb9698b8920fd73/private/summary.md)
- [本次 24 会话清单](runs/offline/ce31a9bdce53445cabb9698b8920fd73/private/manifest.json)

24 次均走到最终答复，每组各记录 18 条事件。零调用、工具错误、重试、截断和失败均为 0，这些边界由独立测试覆盖。人工评分均为 pending。真实供应商端到端兼容性、实际费用和模型决策行为仍待选择端点后实测。本地 miniAgent2.0 仅用于阅读参考位置，项目可独立安装和运行。
