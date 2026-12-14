# Pilot 01 初步分析

## 每次会话的工具顺序

| 任务 | 合成用户 | 请求 | M0 路径 | 次数 | M1 路径 | 次数 |
| --- | --- | --- | --- | ---: | --- | ---: |
| A | U01 | v7m4 | calendar_search | 1 | calendar_search | 1 |
| A | U02 | k2q9 | calendar_search | 1 | calendar_search | 1 |
| A | U03 | t6h8 | calendar_search | 1 | calendar_search | 1 |
| B | U01 | w3f6 | calendar_find_slot | 1 | calendar_find_slot | 1 |
| B | U02 | r4j7 | calendar_find_slot | 1 | calendar_find_slot | 1 |
| B | U03 | n9z2 | calendar_find_slot | 1 | calendar_freebusy → calendar_freebusy → calendar_find_slot | 3 |
| C | U01 | g8v3 | document_search → document_read | 2 | document_search → document_read | 2 |
| C | U02 | j6n4 | document_search → document_read | 2 | document_search → document_read | 2 |
| C | U03 | x5p8 | document_search → document_read | 2 | document_search → document_read | 2 |
| D | U01 | z7r9 | document_search → document_compare | 2 | document_search → document_compare | 2 |
| D | U02 | h2w5 | document_search → document_compare | 2 | document_search → document_compare | 2 |
| D | U03 | q4x6 | document_search → document_compare | 2 | document_search → document_compare | 2 |

## 同任务的用户差异

- A 查日程的 6 次均只调用 calendar_search。C 查周报的 6 次均先搜再读，D 对比周报的 6 次均先搜再比较。三项任务各自在两组、三个用户中均未出现工具顺序差异。
- B 找共同空档的 6 次中，5 次直接调用 calendar_find_slot。只有 U03 的 n9z2 在 M1 下多调用两次 calendar_freebusy，再查空档。其余两个用户的 B 请求在 M0 和 M1 均只调用一次。

## 同一请求的两组比较

- 12 对中 11 对工具顺序一致。n9z2 从 M0 的 calendar_find_slot 变为 M1 的 calendar_freebusy → calendar_freebusy → calendar_find_slot，两次均答对。M1 最终答复列出了忙闲依据。多出的两次工具尝试全部来自这一个会话。
- 这是一个与画像内容一致的现象。U03 在 M1 提示中有一份偏好详细依据的共享摘要，不过每个条件只执行一次，模型自身波动和另外两个用户的个体差异尚无法区分。不能从这批数据估计画像效应或作显著性判断。
- 三条未通过评分的答复集中在会议重叠解释和周报版本表述。它们都正常结束，且各自配对使用相同工具顺序。逐条依据记录在 review.jsonl。

## 用量

- M0 共 51,255 Token，平均每会话 4,271.2。
- M1 共 52,748 Token，平均每会话 4,395.7。
- M1 总用量比 M0 多 1,493 Token。用量差包含提示、工具往返和答复长度的共同变化，这里未拆分各项贡献。

本批只报告描述性统计。评分只检查答案正确性，偏好满足度仍为 pending。
