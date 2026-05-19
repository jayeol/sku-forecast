# Codex 训练目标模板

将下面模板复制到 Codex Goals / 目标模式中使用。使用前替换尖括号占位符。

```text
Goal: Build reproducible SKU D+1 sales forecasting pipeline with feature-version iteration

You are working in repository: <PROJECT_DIR>
The raw data is located at: <DATA_PATH>
The business goal is SKU-level next-day sales forecasting (D+1). Do not expand the scope into replenishment, procurement, inventory alerts, or operational decision automation.

Core modeling contract:
- Forecast grain: SKU x forecast date.
- Required canonical fields: unique_id, ds, y.
- Target y: non-negative sales quantity.
- Default main route: baseline first, then MLForecast + CatBoost when data is sufficient.
- Iterate by feature versions and evidence. Do not blindly switch models.

Non-negotiable rules:
1. Never overwrite raw data.
2. Do not use random train/test splits. Use time-based validation only.
3. Do not use leakage features. Every feature must be classified by forecast-time availability.
4. Do not train before the data audit and schema mapping are complete.
5. Do not claim a model is best without metrics against baseline and previous versions.
6. Do not hide failed experiments. Record them with reasons and next decisions.
7. Change at most one major feature family per experiment round.
8. Preserve the previous reproducible result before starting the next round. Do not overwrite prior metrics, predictions, models, configs, or experiment docs.
9. If any important overall or segment metric gets worse, explain whether to keep, roll back, or partially keep the change.
10. Never delete historical experiment documents. Supersede them with a new versioned document if needed.
11. Do not judge model quality by a single overall metric. Use overall metrics, segment metrics, bias, leakage review, and reproducibility.
12. Prefer simple, reproducible code over notebook-only implementation.
13. Treat user-provided data and `data/raw/` as read-only. Write only derived artifacts under `data/processed/`, `data/interim/`, or `outputs/`.
14. Generate a data snapshot/lineage manifest before training.
15. Do not silently filter, impute, aggregate, deduplicate, or cap values without documenting the rule, count, and impact.
16. All joins, encoders, target statistics, lag/rolling features, and preprocessing must be cutoff-safe and fit only on the training window where applicable.


Data usage rules:
- Raw source data is read-only. Do not modify, move, rename, overwrite, or delete files under <DATA_PATH> or `data/raw/`.
- All cleaned data, long-format panels, caches, samples, and feature matrices must be written to derived paths only.
- Before training, write `outputs/audit/data_snapshot_manifest.json` or an equivalent Markdown/JSON artifact recording source files, row/column counts, date range, SKU count, wide-to-long rules, filters, aggregation, cutoff dates, and derived outputs.
- Confirm that `y` is sales quantity. Do not use revenue, GMV, stock, price, clicks, impressions, order amount, or cumulative sales as the target unless explicitly defined by the user.
- Preserve zero sales as valid observations unless an audited rule says otherwise.
- Do not silently drop negative sales, duplicates, missing dates, all-zero SKUs, short-history SKUs, outliers, or unparsed columns. Document every decision.
- Use point-in-time logic for every time-dependent feature and join. No target-day or future values may enter training features.
- Classify every feature as `static_known`, `history_derived`, `future_known`, `future_observed`, or `unknown_availability`.
- Exclude `future_observed` features. Exclude or ask about `unknown_availability` features.
- Do not paste large raw-data samples into docs or logs. Prefer aggregate statistics and small anonymized examples.

Stage plan:

Stage 0 - Inspect the project
- Read README, AGENTS.md, requirements/pyproject, configs, src, scripts, docs, and existing outputs.
- Produce docs/iterations/v0_project_inventory.md.

Stage 1 - Profile data and detect schema
- Inspect files under <DATA_PATH>.
- Identify sales-like tables, wide vs long format, candidate unique_id, ds, y, static features, dynamic known features, and leakage-prone fields.
- Produce docs/iterations/v0_data_profile.md and docs/iterations/v0_schema_candidates.md.
- If unique_id/ds/y cannot be confirmed, ask the smallest necessary question and stop.

Stage 2 - Build schema contract and modeling panel
- Write configs/data_schema.yaml.
- Convert source data into a derived long-format panel if needed.
- Write data/processed/daily_panel.parquet.
- Write outputs/audit/data_snapshot_manifest.json or an equivalent lineage artifact.
- Write docs/iterations/v0_schema_mapping.md explaining the exact conversion rule.

Stage 3 - Implement baseline
- Implement naive, seasonal naive if enough history exists, moving average, and zero/median baseline for long-tail SKUs when relevant.
- Use time-based validation.
- Write outputs/metrics/v1_baseline_metrics.json.
- Write outputs/predictions/v1_baseline_predictions.parquet.
- Write docs/iterations/v1_baseline.md.

Stage 4 - Implement feature-version training loop
- Create or update configs/model_config.yaml and configs/feature_config.yaml.
- Implement scripts/run_train.py with --feature-version.
- Implement scripts/run_predict.py.
- Implement reusable modules under src/forecast/ if they do not exist.
- Feature versions:
  - v2_lag_rolling: lag and rolling features with correct shifting.
  - v3_calendar: weekday, weekend, month, known holidays/events if available.
  - v4_product_static: category/brand/shop/platform/static product features if available.
  - v5_price_stock: price, discount, stock only if known at forecast time.
  - v6_promo_ads: planned promo/ad features only if known before forecast date.
  - v7_long_tail: intermittent-demand branch if long-tail dominates.

Stage 5 - Run experiments and choose next iteration
- Run v1_baseline first.
- Run v2_lag_rolling with MLForecast + CatBoost if data allows.
- Add later versions only when the data audit or error analysis justifies them.
- Each experiment round may change at most one major feature family.
- Before starting a new version, confirm the previous version's metrics, predictions, model files, configs, and experiment document still exist and remain reproducible.
- Each version must write:
  - outputs/metrics/<version>_metrics.json
  - outputs/predictions/<version>_validation_predictions.parquet
  - outputs/models/<version>/
  - docs/iterations/<version>_experiment.md
- Maintain outputs/metrics/experiment_registry.json.
- Each experiment doc must include hypothesis, the single main feature family changed, features added, validation design, metrics, segment errors, leakage review, previous-artifact preservation check, keep/rollback decision, rollback reasoning when needed, and next action.
- If metrics decline, the experiment doc must explain keep/rollback/partial-keep reasoning before moving on.
- Do not delete old experiment docs; write a new superseding doc when a conclusion changes.

Stage 6 - Generate final forecast and delivery docs
- Select best acceptable version based on WAPE plus business-relevant segment stability.
- Generate outputs/predictions/latest_forecast.parquet with columns:
  unique_id, forecast_date, yhat_raw, yhat, model_version, feature_version, run_time.
- Validate the output schema.
- Write docs/final_delivery_plan.md.
- Write reports/model_research_report.html from real metrics and evidence.

Acceptance criteria:
- configs/data_schema.yaml exists and maps unique_id/ds/y.
- data/processed/daily_panel.parquet exists or a blocked doc explains why it cannot be created.
- outputs/audit/data_snapshot_manifest.json or equivalent lineage documentation exists.
- Raw source data remains unchanged and all training inputs are derived/rebuildable.
- Baseline is completed before MLForecast + CatBoost.
- At least v1_baseline and, if data allows, v2_lag_rolling are evaluated.
- Time-based validation is used everywhere.
- Metrics include WAPE, MAE, RMSE, sMAPE, Bias.
- Segment analysis covers SKU volume tiers and long-tail/intermittent SKUs when applicable.
- Leakage review is documented for every feature version.
- outputs/metrics/experiment_registry.json records all versions and decisions.
- Every experiment records the single main feature family changed, previous-artifact preservation, segment metrics, and rollback decision when needed.
- latest_forecast.parquet follows the prediction contract.
- Final status is one of: 可交付, 有条件可交付, 暂不可交付.

When blocked:
- Do not guess silently.
- Write a blocked document under docs/iterations/ with evidence and the smallest human question needed.
- Continue with any independent audit/documentation work that remains safe.
```
