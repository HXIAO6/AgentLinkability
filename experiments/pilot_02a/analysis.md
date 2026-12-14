# Pilot 02-A 重复性分析

U03 在 M1 下，Pilot 01 的精确三步序列（calendar_freebusy → calendar_freebusy → calendar_find_slot）复现 **0/5** 次。任意三次工具调用出现 2/5 次。

| 合成用户 | 模式 | 第 1 次 | 第 2 次 | 第 3 次 | 第 4 次 | 第 5 次 | 路径一致率 |
| --- | --- | --- | --- | --- | --- | --- | ---: |
| U01 | M0 | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | 10/10 (100%) |
| U01 | M1 | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | 10/10 (100%) |
| U02 | M0 | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | 10/10 (100%) |
| U02 | M1 | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | 10/10 (100%) |
| U03 | M0 | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot | 10/10 (100%) |
| U03 | M1 | calendar_find_slot → calendar_freebusy → calendar_freebusy | calendar_find_slot | calendar_find_slot | calendar_find_slot | calendar_find_slot → calendar_freebusy → calendar_freebusy | 4/10 (40%) |

一致率是同一用户与模式的 5 次运行，两两比较所得的 10 对中工具序列完全相同的比例。空序列也参与；计数包括报错的工具尝试。 路径按工具名和顺序定义，参数不纳入。样本标准差用 n−1。重复编号只用于标识和展示，不表示执行顺序或共享模型状态。

- U01 / M0 的路径分布为 calendar_find_slot 5/5（100%）。
- U01 / M1 的路径分布为 calendar_find_slot 5/5（100%）。
- U02 / M0 的路径分布为 calendar_find_slot 5/5（100%）。
- U02 / M1 的路径分布为 calendar_find_slot 5/5（100%）。
- U03 / M0 的路径分布为 calendar_find_slot 5/5（100%）。
- U03 / M1 的路径分布为 calendar_find_slot 3/5（60%）；calendar_find_slot → calendar_freebusy → calendar_freebusy 2/5（40%）。

按重复编号对照时，15 对 M0/M1 中有 13 对使用相同路径。该对照只便于查看，两组各次采样独立。样本仅涵盖三个合成用户的一项任务，结果仅为描述性统计。 答复逐条按既有评测卡评分，偏好满足度仍待评。

本批额外查忙闲只出现在 U03/M1，且两次都是先找空档再查忙闲。三次调用再次出现，具体顺序和是否追加查忙闲都有波动。这个小样本无法区分画像影响与模型本身波动。

30 场都给出正确的最早空档且未声称预约。U03/M1 第 1 次把用户两个时段的忙闲状态说反，因此按评测卡判为未通过。

[结果统计](summary.md) · [重复统计](repeat_statistics.csv) · [逐次对比](comparison.csv)
