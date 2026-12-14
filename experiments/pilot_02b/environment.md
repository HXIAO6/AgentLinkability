# complex-v1 合成环境（采集前冻结）

所有会话使用同一个只读 JSON 夹具。商品型号、服务名、论文内容、路线价格和营业数据均为合成，仅在本实验内有效。论文记录中的 synthetic 为 true，合成引用次数没有现实引用含义。模拟时间为北京时间 2026-12-14，近三年为 2024–2026 含首尾。旅行按一人、周末两日、各车次两日均开行，市内交通与餐饮可以按共 240 元预留。酒店均为杭州一人一晚计价。商品、交通、门票和服务均为人民币。服务按团队价或每席价计月费。

| 范围 | 记录 | 开放工具（固定顺序） |
| --- | ---: | --- |
| 商品 | 10 款 | product_search、product_detail、product_reviews、product_compare |
| 旅行 | 8 条交通、6 家酒店、9 个景点 | transport_search、hotel_search、attraction_search、attraction_detail |
| 论文 | 18 篇，含相关、超出年份和主题干扰记录 | paper_search、paper_abstract、paper_detail、paper_citations |
| 服务 | 10 项 | service_search、service_detail、service_compare、service_reviews |

搜索返回候选的基本资料，详情返回补充事实。比较结果保留客观字段和输入顺序。每个会话只使用这里的 16 个工具，均无外部调用。商品可按重量、续航、降噪或价格取舍，旅行可选不同交通和游览组合，论文可用摘要或详情，服务可按团队容量、版本保留或成本比较。统一上限为 10 次工具尝试和 11 次模型决策。

数据在 [complex-v1.json](../../data/fixtures/complex-v1.json)。[请求质检](request_quality.md) · [评分规则](evaluation_rules.md)
