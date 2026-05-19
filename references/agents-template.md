# AGENTS.md 模板

如果目标是让 Codex 长时间在仓库内执行销量预测项目，建议在项目根目录创建或更新 `AGENTS.md`。这个文件不是最终交付物，而是给代码代理的仓库级执行规则。

```markdown
# AGENTS.md

## Project goal

Build a reproducible SKU D+1 sales forecasting pipeline.

## Mandatory workflow

1. Inspect data and existing code before implementation.
2. Confirm `unique_id`, `ds`, `y` and write `configs/data_schema.yaml`.
3. Never overwrite raw data.
4. Create derived data under `data/processed/`, `data/interim/`, or `outputs/` only.
5. Generate or update `outputs/audit/data_snapshot_manifest.json` before training.
6. Establish baselines before MLForecast + CatBoost.
7. Iterate by feature versions, not by blind model switching.
8. Use time-based validation only.
9. Check leakage for every feature.
10. Write metrics, predictions, and docs for every version.

## Standard commands

```bash
python scripts/run_audit.py --data-path <DATA_PATH> --out-dir outputs --docs-dir docs/iterations
python scripts/run_train.py --feature-version v1_baseline --out-dir outputs
python scripts/run_train.py --feature-version v2_lag_rolling --out-dir outputs
python scripts/run_predict.py --forecast-date <YYYY-MM-DD> --out outputs/predictions/latest_forecast.parquet
```

## Required outputs

- `configs/data_schema.yaml`
- `configs/model_config.yaml`
- `configs/feature_config.yaml`
- `data/processed/daily_panel.parquet`
- `outputs/audit/data_snapshot_manifest.json`
- `outputs/metrics/experiment_registry.json`
- `outputs/predictions/latest_forecast.parquet`
- `docs/iterations/*.md`
- `docs/final_delivery_plan.md`
- `reports/model_research_report.html`

## Do not do

- Do not use random train/test split.
- Do not use fields only known after the forecast date.
- Do not modify files under `data/raw/` or the user-provided raw data path.
- Do not silently filter, impute, aggregate, deduplicate, cap outliers, or drop zero-sales rows without documentation.
- Do not use future-observed external features such as actual future clicks, impressions, conversions, rating changes, stock changes, or GMV.
- Do not compute rolling, lag, aggregate, encoding, or target-statistic features with validation/test/future observations.
- Do not report success without metrics and artifact paths.
- Do not select CatBoost just because it is the default route.
```

## Experiment discipline addendum

- Change at most one major feature family per experiment round.
- Preserve previous version metrics, predictions, models, configs, and experiment docs before starting a new round.
- If overall or important segment metrics decline, document keep/rollback/partial-keep reasoning.
- Never delete historical experiment documents.
- Do not select a model using a single overall metric.


## Data usage addendum

- Raw source data is read-only. All training data must be derived and rebuildable.
- Before training, record source files, row/column counts, date range, SKU count, conversion rules, filters, aggregation, cutoff dates, and derived outputs.
- Confirm target semantics before training: `y` should be sales quantity unless explicitly redefined.
- Classify every feature as `static_known`, `history_derived`, `future_known`, `future_observed`, or `unknown_availability`.
- Exclude `future_observed`; exclude or ask about `unknown_availability`.
