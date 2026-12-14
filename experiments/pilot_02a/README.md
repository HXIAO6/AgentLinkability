# Pilot 02-A｜寻找共同空档的重复性预实验

- 北京时间 2026-12-14T14:57:03+08:00 至 2026-12-14T14:59:48+08:00，按本地采集产物时间计算。
- 采集代码提交为 2834bdeedabba6caa9b01d554346ab48ffc0eb95。批次编号为 eb6189c793b844dab20aff333cfacf2e，运行前 119 项离线测试通过。
- deepseek-flash，Thinking disabled，Temperature 省略，tool_choice auto。沿用 Pilot 01 网关和冻结的请求、共享画像、提示、工具定义与数据库。
- w3f6、r4j7、n9z2 各在 M0、M1 独立重复 5 次，共 30 场。Seed 42 仅打乱排程。每场新建消息历史，由模型自行决定工具。

## 运行和审计

先在本地终端配置网关与密钥，并设置模型、Thinking 和 Temperature。以下 batch 命令会新开一批。复核已保存数据只用 audit。

```powershell
# 下面设置本轮模型参数，连接配置和密钥由本机环境提供。
$env:AGENTLINKABILITY_MODEL = 'deepseek-flash'
$env:AGENTLINKABILITY_THINKING = 'disabled'
$env:AGENTLINKABILITY_TEMPERATURE = 'omit'
$env:AGENTLINKABILITY_TIMEOUT = '60'
.\.venv\Scripts\python.exe -m agentlinkability batch --backend live --task B --repeats 5 --seed 42
.\.venv\Scripts\python.exe -m agentlinkability audit --run-dir 'runs/live/eb6189c793b844dab20aff333cfacf2e'
```

events.jsonl 和 sessions.jsonl 是观察者输入。其余表供研究评测，包含合成标签、重复编号或答复。review.jsonl 保留模型最终答复并附逐条评分。 Token 从逐会话检查点汇总，空栏表示接口未报告对应字段。原始批次和检查点保留在本地。

[实验摘要](summary.md) · [路径分析](analysis.md) · [脱敏配置](manifest.json)
