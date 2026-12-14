# Pilot 01｜真实模型双组预实验

- 时间（北京时间，按本机产物时间）为 2026-12-14T14:35:53+08:00 至 2026-12-14T14:38:30+08:00。
- 执行代码提交为 `a79b1270855048efd508062d8fce43a7b0e2c7a8`。批次编号为 `33c0eb956b02458fb4ed0ca6cf8577d2`。批次前 117 项离线测试通过。
- 真实网关接受了模型名 deepseek-flash。Thinking 为 disabled，Temperature 省略，tool_choice 为 auto。网关后端的具体模型版本未独立核实。
- 3 名合成用户、4 个任务，每个请求在 M0 和 M1 各跑一次，共 24 会话。M1 只多共享偏好摘要。Seed 42 只打乱会话顺序，未作为模型采样种子。工具由模型选择。

## 运行与核对

在项目根目录配置本机的环境变量。下方批次命令会创建新的真实批次；如只核对已保存批次，直接运行审计命令。

```powershell
# 网关地址和密钥由本机环境提供。其余参数与本次批次一致。
$env:AGENTLINKABILITY_MODEL = 'deepseek-flash'
$env:AGENTLINKABILITY_THINKING = 'disabled'
$env:AGENTLINKABILITY_TEMPERATURE = 'omit'
$env:AGENTLINKABILITY_TIMEOUT = '60'
.\.venv\Scripts\python.exe -m agentlinkability batch --backend live --seed 42
.\.venv\Scripts\python.exe -m agentlinkability audit --run-dir 'runs/live/33c0eb956b02458fb4ed0ca6cf8577d2'
```

原始采集结果和中间检查点留在本地，导出没有改写原始文件。公开包内的 events、sessions、labels 三份文件直接复制自原始产物。review 保留最终回答，另外填写得分及理由。逐会话 Token 从私有检查点按 sid 汇总，和批次清单的总数一致。Token 仅为接口实际报告的用量。

后续关联模型输入只使用 events.jsonl 和 sessions.jsonl。labels、review、comparison、token_usage 只供研究复核和评估。

[结果统计](summary.md) · [初步分析](analysis.md) · [配置与原始产物校验值](manifest.json)
