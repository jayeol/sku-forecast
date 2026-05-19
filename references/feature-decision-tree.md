# 特征决策树

这个文件用于判断“下一轮是否应该增加某类特征”。核心原则：必要特征来自数据证据和误差模式，而不是为了堆特征。

## 1. 必要特征判定

一个特征进入下一轮，必须同时满足：

1. 预测时可用：在 forecast_date 前已知，或由历史数据安全派生。
2. 有业务或统计理由：能解释当前误差模式。
3. 能被验证：本轮实验能与上一版本比较。
4. 可回退：如果整体或关键分层变差，可以删除或降权。

## 2. 默认决策顺序

### 2.1 没有可靠 schema

动作：不要训练。回到字段确认。

需要确认：

- 哪个字段是 SKU / 商品唯一标识？
- 哪个字段或列名模式是日期？
- 哪个字段或列名模式是销量？
- 宽表日期列是否代表日销量、库存、价格或销售额？

### 2.2 有 schema，但没有 baseline

动作：先做 `v1_baseline`。

原因：没有 baseline 就无法判断数据是否可预测，也无法证明复杂模型有价值。

### 2.3 baseline 很差，且存在短期自相关

动作：做 `v2_lag_rolling`。

候选特征：

- `lag_1`, `lag_2`, `lag_3`, `lag_7`, `lag_14`, `lag_28`
- `rolling_mean_7`, `rolling_mean_14`, `rolling_mean_28`
- `rolling_std_7`, `rolling_max_28`, `rolling_min_28`

注意：rolling 必须先 shift，再 rolling，不能用到预测日真实销量。

### 2.4 存在星期、月初月末、节假日或活动周期

动作：做 `v3_calendar`。

候选特征：

- weekday, is_weekend, day_of_month, week_of_year, month
- holiday, days_to_holiday, days_after_holiday
- known event calendar

### 2.5 SKU 间差异大，且有商品静态字段

动作：做 `v4_product_static`。

候选特征：

- category, sub_category, brand, shop, platform, supplier
- lifecycle_stage, listing_age, product_status

注意：高基数字段需要 CatBoost 类别特征或合理编码，不要随意 one-hot 超高维字段。

### 2.6 价格、折扣、库存对误差有明显影响

动作：只有当这些字段预测时可用时，才做 `v5_price_stock`。

候选特征：

- price, discount, original_price
- stock, in_stock, stockout_flag

必须确认：这些字段是计划值/预测日前已知值，还是事后真实值。事后真实值不能用于 D+1 预测。

### 2.7 大促、广告、流量导致异常波动

动作：只有当活动/广告计划在预测日前已知时，才做 `v6_promo_ads`。

候选特征：

- promo_flag, promo_type, campaign_id
- planned_ad_spend, planned_impressions
- known traffic plan

禁止默认使用未来真实点击、曝光、转化、GMV。

### 2.8 长尾 SKU 多，低销量预测不稳定

动作：做 `v7_long_tail` 分支。

候选策略：

- zero baseline
- median baseline
- intermittent demand method
- 分层模型或分层后处理
- 对长尾 SKU 单独设置保守预测策略

长尾分支不能只看整体 WAPE，必须看零销量命中、低销量 SKU Bias 和过度高估情况。

## 3. 下一轮选择规则

优先级从高到低：

1. 修复 schema 或泄漏问题。
2. 完成缺失 baseline。
3. 处理最大误差来源。
4. 增加预测时可用且能解释误差的特征。
5. 做模型参数和算法比较。
6. 生成最终交付文档。

如果一个特征版本整体变好但关键业务分层明显变差，不能直接保留。应记录为“部分保留”或进入分层处理。
