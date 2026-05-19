# 标准化销量预测迭代工作流

## 目标边界

Skill 只负责方法论、审计、门禁、Codex 目标和结果验收。Codex 在项目代码中实现训练、预测、特征工程和实验记录。

## 固定建模接口

所有训练代码必须围绕同一接口：

- `unique_id`: 可销售实体。WB graph-array 默认用 `id`；`itemid` 只能作为父商品字段或聚合后实体。
- `ds`: 日级预测日期。WB graph-array 默认用 `first_day(month) + day_index`。
- `y`: 日销量数量。WB graph-array 默认用 `sales_graph[day_index]`。

## 版本循环

每个版本必须先写假设，再改代码，再跑实验，再写结论。禁止一次加入多个主要特征族。

1. `v0_audit`: 数据画像、schema 映射、lineage manifest、可建模门禁。
2. `v1_baseline`: naive / moving average / zero-median / intermittent baseline。
3. `v2_lag_rolling`: 只加入 shifted lag 与 rolling 历史特征。
4. `v3_model_benchmark`: 固定 v2 特征，对比可用模型；MLForecast + CatBoost 是主线。
5. `v4_calendar`: 只加入预测日前已知的日历特征。
6. `v5_product_static`: 只加入静态商品、类目、品牌、店铺、生命周期特征。
7. `v6_price_stock`: 只加入 shift 后或预测日前已知的价格/库存特征。
8. `v7_promo_ads`: 只加入计划型促销/广告/搜索特征。
9. `v8_long_tail`: 针对长尾、零膨胀、间歇需求做分段策略。

## 每个版本的必交付物

- `configs/feature_versions/<version>.yaml`：特征清单、可用性分类、泄漏判断。
- `outputs/metrics/<version>_metrics.json`：整体指标和分段指标。
- `outputs/predictions/<version>_validation_predictions.parquet`：验证集预测。
- `docs/iterations/<version>_experiment.md`：假设、代码变更、指标、错误分析、决策。
- `outputs/metrics/experiment_registry.json`：版本索引、最佳版本、回滚记录。

## 指标标准

至少记录：WAPE、MAE、RMSE、sMAPE、Bias。必须增加分段指标：销量层级、零销量 SKU、短历史 SKU、高销量 SKU。

## 决策标准

每个版本结尾必须给出一个决策：

- `keep`: 整体和关键分段明显改善，且无泄漏。
- `partial_keep`: 部分分段改善，需限制适用范围。
- `rollback`: 指标恶化或泄漏风险不可接受。
- `investigate`: 指标矛盾，需要继续诊断。

## graph-array 安全规则

- 默认 `graph_feature_cols` 为空。
- `revenue_graph`、GMV、销售额、订单额默认禁止作为特征。
- `stocks_graph`、`price_graph`、`queries_graph` 只能 shift(1) 后使用，除非有证据证明预测日前已知。
- 不得用同日 `y`、同日收入、同日排名、同日点击、同日评价等未来观测字段预测同日或次日目标。
