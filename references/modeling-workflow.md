# 建模工作流

## 目标

默认目标是 SKU 未来 1 天销量预测，即 D+1 SKU sales forecast。

标准输出至少包含：

- `unique_id`
- `forecast_date`
- `yhat_raw`
- `yhat`
- `model_version`
- `feature_version`
- `run_time`

其中 `yhat = round(max(yhat_raw, 0))`。

## 默认路线

1. 数据审计和字段确认。
2. 建模可行性判断。
3. baseline 可预测性验证。
4. MLForecast + CatBoost 主流程。
5. 按特征版本逐步迭代。
6. 长尾 SKU / 间歇需求分支。
7. 误差分析和交付验收。

## Baseline

至少考虑：

- naive：上一期销量。
- seasonal naive：上周同日销量，数据支持时使用。
- moving average：近 7 / 14 / 28 天均值，数据支持时使用。
- median / zero baseline：长尾或低销量 SKU 的参考。

baseline 的作用是判断数据是否可预测，以及主模型是否真正优于简单方法。

## MLForecast + CatBoost

默认主流程是将 SKU 销量数据构造成全局监督学习问题：

- `unique_id`：SKU。
- `ds`：历史日期。
- `y`：销量。
- lag / rolling / calendar / static / valid dynamic features：模型特征。
- D+1 horizon：下一天销量。

CatBoost 不等于永远最优，但作为默认主实现路线必须与 baseline 比较，不能只输出模型分数。

## 外部特征缺失

只有历史销量数据时不阻塞推进。可以使用：

- 历史销量 lag。
- rolling 统计。
- 日期特征。
- baseline。
- MLForecast + CatBoost。

但必须说明限制：无法解释促销、价格变化、断货、广告投放和突发波动。

## 部署形态

默认离线批处理：

- 每日运行一次。
- 读取最新可用数据。
- 预测下一天 SKU 销量。
- 输出预测、指标、日志和异常检查。

不默认构建在线 API。若用户明确需要 API，应优先设计为查询已生成预测结果，而不是在线实时训练。

## 标准训练迭代产物

每轮训练建议输出：

```text
outputs/metrics/<version>_metrics.json
outputs/predictions/<version>_validation_predictions.parquet
outputs/models/<version>/
docs/iterations/<version>_experiment.md
```

训练命令建议保持稳定，只改变 `--feature-version`：

```bash
python scripts/run_train.py \
  --config configs/model_config.yaml \
  --schema configs/data_schema.yaml \
  --features configs/feature_config.yaml \
  --feature-version v2_lag_rolling \
  --out-dir outputs
```

## 模型迭代原则

先固定验证方式和指标，再比较模型或特征。每次只能让主要变化足够清晰，否则无法判断收益来自哪里。

推荐顺序：

1. `v1_baseline`：判断可预测性。
2. `v2_lag_rolling`：历史销量特征。
3. `v3_calendar`：日期和节假日。
4. `v4_product_static`：商品静态属性。
5. `v5_price_stock`：预测时已知的价格/库存/断货。
6. `v6_promo_ads`：预测时已知的活动/广告计划。
7. `v7_long_tail`：长尾和间歇需求分支。

如果某一轮变差，优先分析分层误差和泄漏，不要直接继续堆下一轮特征。

## Experiment discipline addendum

Keep model iteration interpretable: change at most one major feature family per round, preserve previous reproducible artifacts, decide rollback when metrics decline, never delete experiment docs, and never choose from one overall metric alone.
