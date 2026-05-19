---
name: sku-forecast
description: standardized ecommerce sku sales forecasting workflow for data recognition, schema mapping, codex goals-mode objectives, feature-version iteration, baseline training, mlforecast plus catboost experiments, leakage checks, error analysis, and final delivery. use when the user wants chatgpt or codex to inspect sales data, generate a codex-ready goal, convert wide or long tables to unique_id/ds/y, add necessary features by hypothesis, train and compare versions, decide the next iteration, and produce reproducible sku d+1 forecast documentation.
---

# SKU Forecast

## Core purpose

Use this skill to drive a standardized, evidence-based SKU sales forecasting workflow. The desired behavior is not merely to recommend a model. The desired behavior is to inspect the user's actual data/project, identify the current stage, standardize the modeling interface, run or specify reproducible experiments, add only necessary features, compare each version against baselines, and decide the next iteration.

Default final goal:

- Build a reproducible SKU D+1 sales forecast workflow.
- Use `unique_id`, `ds`, `y` as the modeling contract.
- Establish baselines before advanced models.
- Use MLForecast + CatBoost as the default main modeling path when data is sufficient.
- Iterate by feature versions and evidence, not by blind model switching.
- Produce Chinese process docs and final delivery docs from real results.

Focus only on sales forecasting. Do not expand by default into replenishment, inventory warning, procurement, or operational recommendation systems.

## Invocation behavior

When this skill is invoked, operate as a workflow controller.

If the user provides a project directory, repo, data file, data folder, or uploaded data, inspect it before asking broad questions. Ask questions only for information that cannot be inferred from available files, such as business meaning of ambiguous fields or whether a dynamic feature is known before forecast time.

Every substantive response during the workflow should include:

1. Current stage.
2. Evidence found so far.
3. Blocking issues, if any.
4. Next concrete action or command.
5. Expected artifact path.
6. Whether the project is `可以建模`, `有条件建模`, `暂不可建模`, `可交付`, `有条件可交付`, or `暂不可交付` when relevant.

When the user wants Codex to execute the work, output a complete Codex Goals-ready objective with role, business goal, repository/data context, constraints, stage plan, implementation contract, experiment loop, acceptance criteria, and stop/ask rules. Do not give vague advice. Prefer producing a copy-pasteable goal document that Codex can execute in goals/target mode.

## Default assumptions

- Forecast target: SKU next-day sales, D+1.
- Output grain: SKU x forecast date.
- Main model route: baseline first, then MLForecast + CatBoost.
- Statistical methods are baselines and predictability checks.
- Long-tail/intermittent demand is a separate branch.
- Deep learning and hierarchical forecasting are future extensions, not the default path.
- Physical raw data may remain wide; training must expose a long-format modeling view.
- Raw data is read-only. All cleaning, conversion, and feature engineering must be derived.
- Data usage must be point-in-time safe, lineage-tracked, and reproducible.
- Documentation language defaults to Chinese. Code, paths, config keys, and schema fields default to English.


## Hard experiment discipline

Treat these as non-negotiable rules for every Codex goal and every training iteration:

1. Change at most one major feature family per round. A round may adjust bug fixes or leakage removals, but its main experimental change must be a single feature family such as lag/rolling, calendar, static product, price/stock, promo/ads, or long-tail handling.
2. Preserve the previous reproducible result before starting the next round. Do not overwrite prior metrics, predictions, models, configs, or experiment docs. Write new artifacts under versioned names and keep `experiment_registry.json` append-only except for correcting broken metadata with an explicit note.
3. If any important metric or segment gets worse, explicitly decide whether to keep, roll back, or partially keep the change. Do not silently proceed to the next feature family.
4. Never delete historical experiment documents. Supersede them with a new document if needed, and reference the reason.
5. Never judge model quality by a single overall metric. Use overall metrics plus segment metrics, bias, leakage status, and reproducibility before selecting a version.

## Hard data usage discipline

Treat these as non-negotiable rules before and during training; use `references/data-usage-contract.md` for the full contract.

1. Keep user-provided data, external data folders, and `data/raw/` read-only; write cleaned panels, caches, samples, and feature matrices only to derived paths.
2. Create a data snapshot/lineage manifest before training, preferably `outputs/audit/data_snapshot_manifest.json`.
3. Confirm `unique_id`, `ds`, and `y` semantics before training; do not confuse sales quantity with GMV, revenue, stock, price, clicks, impressions, orders, or cumulative sales.
4. Do not silently drop, impute, aggregate, deduplicate, cap, or rewrite rows/SKUs/dates/zero-sales/outliers; document the rule, count, and impact.
5. Use time-based splits and point-in-time-safe preprocessing, joins, lags, rolling features, encoders, target statistics, and feature selection.
6. Classify every feature as `static_known`, `history_derived`, `future_known`, `future_observed`, or `unknown_availability`; exclude `future_observed` and exclude or ask about `unknown_availability`.
7. For wide tables, preserve the raw wide source and document the exact wide-to-long metric mapping and unparsed columns.


## Codex Goals mode

When the user says they want to use Codex Goals, Codex 目标模式, goals mode, target mode, or a Codex objective, switch from advisory mode to objective-generation mode.

Primary behavior:

1. Generate a Codex-ready goal that can be pasted directly into Codex.
2. Make the goal executable, measurable, and staged.
3. Tell Codex exactly which artifacts to create or update.
4. Require Codex to run audit before training.
5. Require Codex to train by feature versions and document each experiment.
6. Require Codex to preserve previous reproducible results and historical experiment documents.
7. Require Codex to change at most one major feature family per round.
8. Require Codex to evaluate overall and segment metrics before deciding keep/rollback.
9. Require Codex to enforce the data usage contract before training.
10. Require Codex to stop and ask only for the smallest unresolved business/schema question.

Use `references/codex-goals-mode.md` for the operating protocol and `references/codex-training-goal-template.md` for the long-form target template.

If the user gives project and data paths, generate the goal with those paths filled in. If a path is missing, use placeholders such as `<PROJECT_DIR>` and `<DATA_PATH>` rather than asking broad questions.

Preferred command for creating a reusable goal file:

```bash
python scripts/generate_codex_goal.py \
  --project-dir <project_dir> \
  --data-path <data_path> \
  --mode full \
  --md-out docs/codex/sku_forecast_goal.md
```

If audit artifacts already exist, include them:

```bash
python scripts/generate_codex_goal.py \
  --project-dir <project_dir> \
  --data-path <data_path> \
  --schema-json outputs/audit/schema_candidates.json \
  --next-plan-json outputs/metrics/next_iteration_plan.json \
  --mode iterate \
  --md-out docs/codex/sku_forecast_goal.md
```

For long-running Codex work, also recommend creating or updating repository-level `AGENTS.md` from `references/agents-template.md` so Codex sees the project rules before editing code.

Codex Goals output must include these sections, in this order:

1. Goal title.
2. Project and data context.
3. Core modeling contract.
4. Non-negotiable rules.
5. Data usage rules.
6. Experiment discipline rules.
7. Stage plan.
8. Required implementation modules and scripts.
9. Experiment/version loop.
10. Required artifacts.
11. Acceptance criteria.
12. Blocking and human-question rules.

Never give Codex a one-line objective like “train the best model.” Convert it into a staged, verifiable goal.

## Standard stage machine

Follow this stage machine unless the user explicitly narrows the scope.

### Stage 0: project and data discovery

Inspect existing project files and candidate data files. Prioritize:

- `README`, `AGENTS.md`, `pyproject.toml`, `requirements.txt`, `environment.yml`.
- `src/`, `scripts/`, `notebooks/`, `configs/`, `docs/`, `reports/`.
- `data/raw/`, `data/processed/`, `outputs/`, or user-specified data folders.
- Existing schema docs, data lineage manifests, experiment logs, metrics files, feature configs, model configs, and prediction outputs.

Use:

```bash
python scripts/inspect_project.py <project_dir> \
  --json-out outputs/audit/project_inventory.json \
  --md-out docs/iterations/v0_project_inventory.md
```

### Stage 1: data profiling and schema recognition

Profile files and identify candidate sales tables. Use multi-evidence detection, not field names alone.

Use:

```bash
python scripts/profile_data_files.py <data_path> \
  --json-out outputs/audit/data_profile.json \
  --md-out docs/iterations/v0_data_profile.md

python scripts/detect_sales_schema.py <data_path> \
  --json-out outputs/audit/schema_candidates.json \
  --md-out docs/iterations/v0_schema_candidates.md
```

If core fields cannot be identified reliably, stop and request only the minimum human confirmation needed: `unique_id`, `ds`, `y`, wide-table date pattern, dynamic feature availability, or target semantics.

### Stage 2: audit report and feasibility gate

Generate an audit report and classify feasibility.

Use:

```bash
python scripts/generate_audit_report.py \
  --project-json outputs/audit/project_inventory.json \
  --profile-json outputs/audit/data_profile.json \
  --schema-json outputs/audit/schema_candidates.json \
  --md-out docs/iterations/v0_data_audit.md
```

Feasibility must be one of:

- `可以建模`: core schema reliable, history and samples are sufficient.
- `有条件建模`: modeling can proceed with known limitations.
- `暂不可建模`: missing SKU/date/sales/time-series structure or data is insufficient.

Do not train if feasibility is `暂不可建模`.

### Stage 3: modeling interface construction

Create or repair the modeling interface:

- `unique_id`: SKU or composite business entity.
- `ds`: forecast date/date index at daily granularity unless explicitly changed.
- `y`: non-negative sales quantity target.

For wide tables, document the transformation rule and convert to long format in memory or derived output. Do not overwrite raw data.

Standard derived outputs:

```text
data/processed/daily_panel.parquet
configs/data_schema.yaml
outputs/audit/data_snapshot_manifest.json
docs/iterations/v0_schema_mapping.md
```

`daily_panel.parquet` is recommended when repeated training is needed. If the user explicitly wants no persisted panel, keep conversion inside the dataset module but still document the rule. The manifest must still record source files, conversion rules, filters, aggregation, cutoff dates, and derived outputs.

### Stage 4: baseline and predictability check

Run baselines before MLForecast + CatBoost. At minimum consider:

- naive: previous day sales.
- seasonal naive: same weekday last week, when enough history exists.
- moving average: 7/14/28 day windows when enough history exists.
- zero or median baseline for long-tail/intermittent SKUs.

Required artifacts:

```text
docs/iterations/v1_baseline.md
outputs/metrics/v1_baseline_metrics.json
outputs/predictions/v1_baseline_predictions.parquet
```

### Stage 5: feature-version experiments

Add necessary features by hypothesis. A feature is necessary only when it satisfies all four rules:

1. It is available at forecast time or can be safely derived from past data.
2. It addresses a measured error pattern or a known business driver.
3. It can be tested against the previous version.
4. It has a rollback decision if it worsens important segments.

Default sequence:

- `v2_lag_rolling`: lag and rolling historical sales features.
- `v3_calendar`: weekday, month, holiday, event/promo calendar if known ahead.
- `v4_product_static`: category, brand, lifecycle, shop/platform, supplier, etc.
- `v5_price_stock`: price, discount, stock, stockout only if forecast-time availability is valid.
- `v6_promo_ads`: planned promotion/ad features only if known before forecast date.
- `v7_long_tail`: long-tail/intermittent SKU branch.

Experiment discipline for Stage 5:

- Change at most one major feature family per feature version. Do not combine calendar, static product, price/stock, promo/ads, and long-tail handling in the same main experiment.
- Preserve previous reproducible artifacts before starting a new version: metrics, predictions, models, configs, feature configs, and experiment docs.
- If an overall metric or important segment metric gets worse, explicitly decide keep, rollback, or partial keep before moving on.
- Do not delete or rewrite historical experiment docs. Create a superseding versioned doc if conclusions change.
- Do not choose a version using one overall metric only; include segment metrics, bias, leakage status, and reproducibility.

Use the next-iteration planner when audit or metrics artifacts exist:

```bash
python scripts/plan_feature_iteration.py \
  --schema-json outputs/audit/schema_candidates.json \
  --profile-json outputs/audit/data_profile.json \
  --metrics-json outputs/metrics/experiment_registry.json \
  --md-out docs/iterations/next_iteration_plan.md \
  --json-out outputs/metrics/next_iteration_plan.json
```

### Stage 6: MLForecast + CatBoost main route

Use MLForecast to construct time-series supervised features and CatBoost as the default global regressor. Compare against baselines and prior feature versions.

Do not declare CatBoost best by default. Keep it only if it improves the selected metrics or has an acceptable business tradeoff.

Training must use time-based validation only. Random splits are forbidden.

### Stage 7: error analysis and next decision

Every version must produce:

- Overall metrics: WAPE, MAE, RMSE, sMAPE, Bias.
- Segment metrics: SKU, sales tier, long-tail/intermittent, and available business dimensions such as category/shop/platform.
- Top overprediction and underprediction examples.
- Leakage review.
- Decision: keep, roll back, partially keep, proceed, or return to audit.
- Single-change check: confirm the round changed no more than one major feature family.
- Preservation check: confirm previous reproducible artifacts still exist.
- Multi-metric check: confirm the decision used overall metrics, segment metrics, bias, leakage status, and reproducibility rather than a single overall metric.

Validate final prediction artifacts when present:

```bash
python scripts/validate_forecast_outputs.py \
  --forecast outputs/predictions/latest_forecast.parquet \
  --metrics outputs/metrics/latest_metrics.json \
  --md-out docs/iterations/latest_output_validation.md \
  --json-out outputs/metrics/latest_output_validation.json
```

### Stage 8: final delivery

Only produce final delivery documents from real audit and experiment evidence.

Final deliverables:

- `docs/final_delivery_plan.md`: deployment, running, usage, result interpretation, troubleshooting, retraining, and acceptance plan.
- `reports/model_research_report.html`: business-readable and technically verifiable visual research report.

Use templates from `references/final_delivery_plan_template.md` and `references/model_research_report_template.html`. Never output empty templates as final deliverables.

## Data audit and schema detection rules

Before training, enforce `references/data-usage-contract.md`. Data audit is not only field detection; it must also verify raw-data immutability, lineage, point-in-time safety, filtering rules, and forecast-time feature availability.

For candidate `y` sales fields, consider:

- Name semantics: sales, sale_qty, quantity, qty, units, volume, sold, 销量, 销售数量, 件数, 订单量.
- Numeric type, non-negativity, missingness, zero ratio, variance, and aggregation compatibility.
- Exclude revenue/GMV, inventory, price, discount, clicks, impressions, conversion, ratings, and reviews as default targets.

For candidate `unique_id`, consider:

- SKU/product/goods/item/barcode/name semantics.
- Cardinality and repeated observations across time.
- Avoid order ID, row ID, transaction ID, or line ID.
- Penalize date, target, price, stock, ad, rating, and continuous numeric fields.
- Combine fields such as `shop_id + sku_id`, `platform + sku_id`, or `warehouse + sku_id` when needed.

For candidate `ds`, consider:

- Date-like names and parse success rate.
- Date coverage and granularity.
- Whether dates are stored in column names in a wide table.

For wide tables, identify:

- Static fields.
- Date-metric columns.
- Candidate sales metric columns.
- Dynamic feature columns.
- Unparsed columns.
- The exact conversion rule from original columns to `unique_id`, `ds`, `y`.

## Feature leakage rules

Classify every feature as one of:

- known before forecast date,
- planned and available at forecast time,
- derived only from history before forecast date,
- known only after forecast date,
- uncertain and requiring human confirmation.

Safe default features:

- Calendar features.
- Known holiday/event calendar.
- Static product attributes.
- Lag and rolling historical sales features computed with proper shifting.
- Known price/promotion/listing plans.

High-risk leakage features:

- Future true sales.
- Rolling features computed using the target day or future days.
- Future true stock changes.
- Future true ad clicks/impressions/conversions.
- Future rating/review changes.
- Future GMV/revenue.
- Any field only known after forecast date.

Training, validation, and prediction must use the same forecast-time availability logic.

## Standard experiment ledger

Maintain an experiment registry when possible:

```text
outputs/metrics/experiment_registry.json
```

Recommended record shape:

```json
{
  "experiments": [
    {
      "version": "v2_lag_rolling",
      "hypothesis": "lag/rolling features capture short-term SKU demand momentum",
      "model": "MLForecast+CatBoost",
      "features_added": ["lag_1", "lag_7", "rolling_mean_7"],
      "validation": "rolling time split",
      "metrics": {"wape": 0.32, "mae": 1.4, "rmse": 4.2, "bias": -0.03},
      "baseline_delta": {"wape": -0.06},
      "previous_version_delta": {"wape": -0.02, "bias": 0.01},
      "segment_summary": {"improved": ["high_volume"], "worsened": ["long_tail"]},
      "single_feature_family_changed": true,
      "previous_artifacts_preserved": true,
      "leakage_check": "pass",
      "decision": "keep",
      "rollback_reason": null
    }
  ]
}
```

If no registry exists, infer the current stage from existing docs, metrics, predictions, and code.

## Prediction output contract

Default final forecast output:

- `unique_id`
- `forecast_date`
- `yhat_raw`
- `yhat`
- `model_version`
- `feature_version`
- `run_time`

`yhat_raw` may be decimal and is used for analysis. `yhat` is the business-facing non-negative integer forecast:

```text
yhat = round(max(yhat_raw, 0))
```

Do not mix replenishment logic into `yhat`. Prediction intervals are optional and must depend on validation stability and data sufficiency.

## Recommended concise project structure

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
    forecasts/
    metrics/
    models/
    logs/
  docs/
    iterations/
    final_delivery_plan.md
  reports/
    model_research_report.html
```

Prefer config-driven projects. Do not hard-code paths, field names, horizons, validation windows, model parameters, or feature versions in training scripts.

## Included resources

Consult these reference files when needed:

- `references/codex-goals-mode.md`: Codex Goals / target-mode operating protocol.
- `references/codex-training-goal-template.md`: copy-pasteable Codex training goal template.
- `references/agents-template.md`: repository-level `AGENTS.md` template for Codex.
- `references/standard-run-loop.md`: end-to-end operating protocol.
- `references/project-implementation-blueprint.md`: standard code/config/artifact contract.
- `references/feature-decision-tree.md`: how to choose the next necessary feature version.
- `references/environment.md`: dependency and file-format guidance.
- `references/data-usage-contract.md`: raw/derived data boundary, lineage, cutoff, filtering, leakage, and feature availability rules.
- `references/data-audit-checklist.md`
- `references/schema-standard.md`
- `references/modeling-workflow.md`
- `references/evaluation-metrics.md`
- `references/feature-versioning.md`
- `references/long-tail-demand.md`
- `references/final_delivery_plan_template.md`
- `references/model_research_report_template.html`

Run lightweight local scripts when helpful: `inspect_project.py`, `profile_data_files.py`, `detect_sales_schema.py`, `generate_audit_report.py`, `plan_feature_iteration.py`, `validate_forecast_outputs.py`, and `generate_codex_goal.py`.
