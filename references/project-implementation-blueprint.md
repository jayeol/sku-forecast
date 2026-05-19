# 项目实现蓝图

这个文件定义标准 SKU 销量预测项目应该具备的代码、配置和产物。用于给 Codex 或工程实现者下达完整目标。

## 1. 标准目录

```text
project/
  data/
    raw/
    processed/
  configs/
    data_schema.yaml
    model_config.yaml
    feature_config.yaml
  src/
    forecast/
      data_audit.py
      schema_detect.py
      dataset.py
      features.py
      baseline.py
      train.py
      predict.py
      evaluate.py
      report.py
  scripts/
    run_audit.py
    run_train.py
    run_predict.py
    run_all.py
  outputs/
    audit/
    predictions/
    metrics/
    models/
    logs/
  docs/
    iterations/
    final_delivery_plan.md
  reports/
    model_research_report.html
```

## 2. 配置文件

### `configs/data_schema.yaml`

必须包含：

```yaml
entity:
  unique_id: sku_id
  composite_keys: []
time:
  ds: date
  frequency: D
target:
  y: sales_qty
wide_table:
  enabled: false
  date_column_pattern: null
  metric_patterns: {}
features:
  static: []
  dynamic_known: []
  dynamic_unknown: []
leakage_exclusions: []
```

### `configs/model_config.yaml`

必须包含：

```yaml
forecast:
  horizon: 1
  target_grain: sku_day
validation:
  method: rolling_time_split
  n_windows: 3
  window_size_days: 7
metrics:
  primary: wape
  secondary: [mae, rmse, smape, bias]
models:
  baseline: [naive, seasonal_naive, moving_average]
  main: mlforecast_catboost
```

### `configs/feature_config.yaml`

必须按版本管理：

```yaml
versions:
  v1_baseline:
    features: []
  v2_lag_rolling:
    lags: [1, 7, 14, 28]
    rolling_windows: [7, 14, 28]
  v3_calendar:
    calendar: [weekday, is_weekend, month]
  v4_product_static:
    static_features: []
  v5_price_stock:
    dynamic_known_features: []
  v6_promo_ads:
    dynamic_known_features: []
```

## 3. 标准脚本职责

| 脚本 | 职责 |
|---|---|
| `scripts/run_audit.py` | 扫描数据、识别 schema、输出审计文档 |
| `scripts/run_train.py` | 指定 feature version 训练并评估 |
| `scripts/run_predict.py` | 使用最新模型生成 D+1 预测 |
| `scripts/run_all.py` | 串联审计、训练、预测、报告 |

## 4. 训练命令契约

推荐命令：

```bash
python scripts/run_train.py \
  --config configs/model_config.yaml \
  --schema configs/data_schema.yaml \
  --features configs/feature_config.yaml \
  --feature-version v2_lag_rolling \
  --out-dir outputs
```

每次训练必须写出：

```text
outputs/metrics/<version>_metrics.json
outputs/predictions/<version>_validation_predictions.parquet
outputs/models/<version>/
docs/iterations/<version>_experiment.md
```

## 5. 预测命令契约

推荐命令：

```bash
python scripts/run_predict.py \
  --model-dir outputs/models/best \
  --schema configs/data_schema.yaml \
  --features configs/feature_config.yaml \
  --forecast-date YYYY-MM-DD \
  --out outputs/predictions/latest_forecast.parquet
```

预测结果必须包含：

- `unique_id`
- `forecast_date`
- `yhat_raw`
- `yhat`
- `model_version`
- `feature_version`
- `run_time`

## 6. 验收标准

最低验收：

- 原始数据未被覆盖。
- schema 映射可追溯。
- baseline 已完成。
- 至少一个主模型版本与 baseline 对比。
- 结果使用时间切分验证。
- 指标包含 WAPE, MAE, RMSE, sMAPE, Bias。
- 有分层误差分析。
- 有泄漏检查。
- 有下一轮决策或最终交付结论。

## 7. Codex Goals 集成

如果使用 Codex Goals / 目标模式，优先让 Codex 生成或维护以下文件：

```text
docs/codex/sku_forecast_goal.md
AGENTS.md
```

`docs/codex/sku_forecast_goal.md` 是单次执行目标，应该写清楚本轮目标、数据路径、阶段、产物和验收标准。

`AGENTS.md` 是仓库级长期规则，应该写清楚：

- 不覆盖原始数据。
- 先审计后训练。
- 先 baseline 后主模型。
- 只使用时间切分。
- 每轮特征版本必须写指标和文档。
- 不使用预测日之后才知道的字段。

可以用以下命令生成目标草稿：

```bash
python scripts/generate_codex_goal.py \
  --project-dir . \
  --data-path <DATA_PATH> \
  --mode full \
  --md-out docs/codex/sku_forecast_goal.md
```

## 8. Experiment discipline contract

Each training run must record one main feature-family change only. Each version must keep previous reproducible artifacts intact. Metrics JSON or the experiment registry should include previous-version deltas, segment deltas, leakage status, and rollback reasoning. Do not delete historical experiment docs. Do not select a final model from a single overall metric.


## Data usage implementation contract

Before model training, implement or document a data snapshot manifest at:

```text
outputs/audit/data_snapshot_manifest.json
```

It should include source files, file sizes, modified times, row/column counts, date range, SKU count, wide-to-long conversion rules, filters, duplicate handling, aggregation rules, cutoff dates, derived panel path, and feature availability summary.

Training scripts must read from derived data or rebuild it from raw sources. They must not write back to raw data paths.
