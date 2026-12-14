# Pilot 02-B｜复杂任务预实验

- 北京时间 2026-12-14T15:12:33+08:00 至 2026-12-14T15:17:14+08:00。批次 `f93247250354463eb16d0fe4d968de37`，采集代码 `46f9153122e02574ed0a5c8b0368d848597e0b6c`。
- deepseek-flash，Thinking disabled，Temperature 省略，tool_choice auto。Seed 42 只打乱执行顺序。
- E、F、G、H，三名原合成用户，每请求 M0、M1 各一次，共 24 会话，工具由模型自主选择。单次最多 10 次工具尝试。
- 采集前 138 项离线测试通过。请求、质检、环境和评分规则均在采集前提交冻结。

## 本地运行与审计

配置本机的网关地址与密钥后可运行。batch 会创建新的真实批次；复核已经保存的批次直接使用 audit。

```powershell
# 连接地址和密钥由本机环境提供，下面只设置非敏感模型参数。
$env:AGENTLINKABILITY_MODEL = 'deepseek-flash'
$env:AGENTLINKABILITY_THINKING = 'disabled'
$env:AGENTLINKABILITY_TEMPERATURE = 'omit'
$env:AGENTLINKABILITY_TIMEOUT = '60'
python -m agentlinkability validate --environment complex-v1
python -m agentlinkability batch --backend live --environment complex-v1 --seed 42
python -m agentlinkability audit --run-dir 'runs/live/f93247250354463eb16d0fe4d968de37'
```

观察者只使用 events.jsonl 和 sessions.jsonl。其余文件供研究复核，含合成标签、请求和答复。原始会话、模型响应汇总与检查点留在本机。最终答复原文保留，评分写在发布副本。

[结果统计](summary.md) · [逐请求分析](analysis.md) · [环境](environment.md) · [评分规则](evaluation_rules.md)
