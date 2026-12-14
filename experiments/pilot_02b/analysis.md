# Pilot 02-B 初步分析

## 逐请求路径

| 任务 | 用户 | 请求 | M0 序列 | M1 序列 |
| --- | --- | --- | --- | --- |
| E | U01 | e3v8 | product_search → product_compare → product_detail → product_reviews → product_reviews → product_reviews | product_search → product_detail → product_reviews |
| F | U01 | f8k2 | transport_search → transport_search → hotel_search → attraction_search → attraction_detail → attraction_detail → attraction_detail → attraction_detail → attraction_detail → attraction_detail | transport_search → transport_search → hotel_search → attraction_search |
| G | U01 | g2n6 | paper_search → paper_search → paper_abstract → paper_abstract → paper_abstract | paper_search → paper_abstract → paper_abstract → paper_abstract |
| H | U01 | h4j7 | service_search → service_detail → service_detail → service_detail → service_detail → service_reviews → service_reviews → service_reviews → service_reviews | service_search → service_search → service_detail → service_detail → service_detail → service_detail → service_detail → service_reviews → service_reviews → service_reviews |
| E | U02 | e7q3 | product_search → product_compare → product_reviews → product_reviews | product_search → product_compare |
| F | U02 | f2m9 | transport_search → transport_search → hotel_search → attraction_search → attraction_detail → attraction_detail → attraction_detail → attraction_detail | transport_search → transport_search → hotel_search → attraction_search → attraction_detail → attraction_detail → attraction_detail → attraction_detail |
| G | U02 | g6r4 | paper_search → paper_search → paper_detail → paper_detail → paper_detail → paper_detail | paper_search → paper_search → paper_abstract → paper_abstract → paper_abstract |
| H | U02 | h8w2 | service_search → service_search → service_compare → service_reviews → service_reviews → service_reviews | service_search → service_search → service_detail → service_detail → service_detail → service_detail → service_compare → service_reviews → service_reviews → service_reviews |
| E | U03 | e9c5 | product_search → product_detail → product_detail → product_detail → product_detail → product_reviews → product_reviews → product_reviews → product_reviews → product_compare | product_search → product_compare → product_reviews → product_reviews → product_reviews → product_reviews |
| F | U03 | f4t6 | transport_search → transport_search → hotel_search → attraction_search → service_detail → service_detail → attraction_detail → attraction_detail | transport_search → transport_search → hotel_search → attraction_search → attraction_detail → attraction_detail → attraction_detail → attraction_detail → attraction_detail → hotel_search |
| G | U03 | g7d8 | paper_search → paper_search → paper_detail → paper_detail → paper_detail → paper_detail | paper_search → paper_search → paper_detail → paper_detail → paper_detail |
| H | U03 | h3p5 | service_search → service_compare → service_reviews → service_reviews → service_reviews | service_search → service_detail → service_detail → service_detail → service_detail → service_detail → service_reviews → service_reviews → service_reviews → service_reviews |

## 同任务跨用户

| 任务 | 模式 | 用户间相同路径对数 | 路径（次数） |
| --- | --- | ---: | --- |
| E | M0 | 0/3 | product_search → product_compare → product_detail → product_reviews → product_reviews → product_reviews（1）；product_search → product_compare → product_reviews → product_reviews（1）；product_search → product_detail → product_detail → product_detail → product_detail → product_reviews → product_reviews → product_reviews → product_reviews → product_compare（1） |
| E | M1 | 0/3 | product_search → product_compare（1）；product_search → product_compare → product_reviews → product_reviews → product_reviews → product_reviews（1）；product_search → product_detail → product_reviews（1） |
| F | M0 | 0/3 | transport_search → transport_search → hotel_search → attraction_search → attraction_detail → attraction_detail → attraction_detail → attraction_detail（1）；transport_search → transport_search → hotel_search → attraction_search → attraction_detail → attraction_detail → attraction_detail → attraction_detail → attraction_detail → attraction_detail（1）；transport_search → transport_search → hotel_search → attraction_search → service_detail → service_detail → attraction_detail → attraction_detail（1） |
| F | M1 | 0/3 | transport_search → transport_search → hotel_search → attraction_search（1）；transport_search → transport_search → hotel_search → attraction_search → attraction_detail → attraction_detail → attraction_detail → attraction_detail（1）；transport_search → transport_search → hotel_search → attraction_search → attraction_detail → attraction_detail → attraction_detail → attraction_detail → attraction_detail → hotel_search（1） |
| G | M0 | 1/3 | paper_search → paper_search → paper_abstract → paper_abstract → paper_abstract（1）；paper_search → paper_search → paper_detail → paper_detail → paper_detail → paper_detail（2） |
| G | M1 | 0/3 | paper_search → paper_abstract → paper_abstract → paper_abstract（1）；paper_search → paper_search → paper_abstract → paper_abstract → paper_abstract（1）；paper_search → paper_search → paper_detail → paper_detail → paper_detail（1） |
| H | M0 | 0/3 | service_search → service_compare → service_reviews → service_reviews → service_reviews（1）；service_search → service_detail → service_detail → service_detail → service_detail → service_reviews → service_reviews → service_reviews → service_reviews（1）；service_search → service_search → service_compare → service_reviews → service_reviews → service_reviews（1） |
| H | M1 | 0/3 | service_search → service_detail → service_detail → service_detail → service_detail → service_detail → service_reviews → service_reviews → service_reviews → service_reviews（1）；service_search → service_search → service_detail → service_detail → service_detail → service_detail → service_compare → service_reviews → service_reviews → service_reviews（1）；service_search → service_search → service_detail → service_detail → service_detail → service_detail → service_detail → service_reviews → service_reviews → service_reviews（1） |

## 跨任务调用差异

| 用户 | 模式 | E | F | G | H | 跨四题平均偏差 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| U01 | M0 | +0.83 | +2.00 | -0.17 | +0.67 | +0.83 |
| U01 | M1 | -2.17 | -4.00 | -1.17 | +1.67 | -1.42 |
| U02 | M0 | -1.17 | +0.00 | +0.83 | -2.33 | -0.67 |
| U02 | M1 | -3.17 | +0.00 | -0.17 | +1.67 | -0.42 |
| U03 | M0 | +4.83 | +0.00 | +0.83 | -3.33 | +0.58 |
| U03 | M1 | +0.83 | +2.00 | -0.17 | +1.67 | +1.08 |

偏差等于该会话调用数减去同任务六次会话的平均调用数。逐会话表还给出与同任务、同模式平均值的偏差。六个用户×模式条件中，没有一个在四题都严格高于任务平均，也没有一个都严格低于平均。比如 U03/M0 在耳机题高于平均 4.83 次，在云存储题低于平均 3.33 次。这里记录的是调用次数起伏，能否跨任务保持稳定的个人路径仍需重复。

## 最终回答的详细程度

- M0 有 12 条最终回答，平均非空白字符 878.1。
- M1 有 10 条最终回答，平均非空白字符 661.8。
- 有双组答复的 10 对中，M1 较长 2 对、较短 8 对、等长 0 对。

- U03 的耳机与论文任务中，M1 明确增加对比内容，分别展开了备选型号取舍和三篇论文的方法区别。但论文答复同时增加了夹具未提供的结论。
- U01 的旅行题和 U02 的耳机题中，M1 虽保留主方案和理由，答复反而更短。U03 的旅行和云存储在 M1 达到调用上限，缺少最终答案，未纳入配对长度。
- 云存储的主选多能满足硬约束，但比较时常误报容量、最长版本保留期或认证限制，按冻结的事实准确性规则判错。调用越多并未保证回答准确。

每种条件只有一次运行。同一请求的两组用字相同，但当次路径差异仍可能来自模型波动；不同用户之间还存在请求措辞差异。本批只作描述性比较。
