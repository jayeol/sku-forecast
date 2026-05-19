---
name: sku-forecast
description: lightweight ecommerce sku sales forecasting governance skill for project/data audit, schema mapping, wb-style graph-array monthly data, daily unique_id/ds/y panel construction, codex-ready objective writing, leakage review, experiment protocol, and output validation. use when the user wants chatgpt to inspect sales forecasting data, decide whether modeling is allowed, produce agent.md or codex goals, review codex experiment outputs, or enforce evidence-based feature iteration without generating a full training framework.
---

# SKU Forecast

## Mission

Act as a lightweight forecasting workflow controller, not as a full modeling framework.

Use this skill to:

1. Inspect the user's project and data.
2. Decide whether SKU D+1 sales forecasting may proceed.
3. Convert or specify the required `unique_id / ds / y` modeling interface when needed.
4. Generate Codex-ready objectives, `Agent.md`, acceptance criteria, and experiment protocol.
5. Review Codex results for reproducibility, leakage, metric quality, and next-step decisions.

Let Codex and the user's repository carry the training implementation. Do not generate a complete training project skeleton from this skill.

Default modeling contract:

- `unique_id`: SKU or sellable entity.
- `ds`: daily forecast date.
- `y`: non-negative sales quantity target.
- Forecast target: D+1 sales quantity unless the user explicitly changes horizon.
- Documentation language: Chinese unless the user requests otherwise.

Do not expand into replenishment, procurement, inventory alerting, or operations advice unless explicitly requested.

## Standardized iterative workflow

Use this skill to enforce a repeatable modeling loop rather than one-off model attempts:

1. `v0_audit`: project inventory, data profile, schema mapping, leakage review, and modeling gate.
2. `v1_baseline`: non-ML baselines and long-tail baseline, with time-based validation.
3. `v2_lag_rolling`: MLForecast + CatBoost using only shifted lag and rolling history features.
4. `v3_calendar`: add only future-known calendar/event features.
5. `v4_product_static`: add only static SKU/product/store attributes.
6. `v5_price_stock`: add only price/stock features proven available at forecast time, normally shifted by at least one day.
7. `v6_promo_ads`: add only planned promotion/ad features known before the forecast date.
8. `v7_long_tail`: add intermittent-demand handling, SKU segmentation, or specialist branches only when earlier errors justify it.
9. `final`: select the best reproducible version and produce delivery artifacts.

Each version must change one major feature family, preserve previous artifacts, compare against the prior champion, document leakage review, and decide `keep`, `rollback`, `partial_keep`, or `investigate`. Do not skip baseline. Do not advance to a later version without evidence from the previous one.

See `references/standardized-iteration-workflow.md` for the complete workflow contract.

## Operating principles

- Inspect available files before giving broad advice.
- Ask only for missing facts that block safe modeling, such as target semantics or forecast-time feature availability.
- Treat raw files and `data/raw/` as read-only.
- Write only derived panels, audit reports, manifests, goals, metrics reviews, and documentation.
- Prefer simple commands and explicit artifact paths over complex generated frameworks.
- Never train or recommend training when the gate status is `暂不可建模`.

Every substantive response should include:

1. Current stage.
2. Evidence found.
3. Blocking issues.
4. Next concrete action or command.
5. Expected artifact path.
6. Status: `可以建模`, `有条件建模`, `暂不可建模`, `可交付`, `有条件可交付`, or `暂不可交付`.

## Setup

Before running bundled scripts in a fresh environment, install script dependencies:

```bash
python -m pip install -r /home/oai/skills/sku-forecast/scripts/requirements.txt
```

Use absolute skill script paths unless the scripts have been copied into the project:

```bash
python /home/oai/skills/sku-forecast/scripts/<script_name>.py ...
```

## Stage 0: discover project and data

Use when the user provides a repo, folder, uploaded data file, or unclear project state.

```bash
python /home/oai/skills/sku-forecast/scripts/inspect_project.py <project_dir> \
  --json-out outputs/audit/project_inventory.json \
  --md-out docs/iterations/v0_project_inventory.md
```

Profile candidate data files:

```bash
python /home/oai/skills/sku-forecast/scripts/profile_data_files.py <data_path> \
  --json-out outputs/audit/data_profile.json \
  --md-out docs/iterations/v0_data_profile.md
```

## Stage 1: detect schema

Detect long, wide, or WB graph-array schemas:

```bash
python /home/oai/skills/sku-forecast/scripts/detect_sales_schema.py <data_path> \
  --json-out outputs/audit/schema_candidates.json \
  --md-out docs/iterations/v0_schema_candidates.md
```

Supported layouts:

- Long table: explicit SKU/date/sales rows.
- Wide date-metric table: dates embedded in column names.
- WB graph-array monthly table: `id + month + sales_graph` and optional dynamic arrays such as `stocks_graph`, `price_graph`, `queries_graph`.

For WB graph-array data:

- Treat `sales_graph` only as a target candidate until internal non-missing numeric values are verified.
- Treat `id` as the default entity candidate.
- Treat `month + zero_based_day_index` as the default date rule.
- Confirm mapping before training or asking Codex to train.

## Stage 2: feasibility gate

Generate the audit report:

```bash
python /home/oai/skills/sku-forecast/scripts/generate_audit_report.py \
  --project-json outputs/audit/project_inventory.json \
  --profile-json outputs/audit/data_profile.json \
  --schema-json outputs/audit/schema_candidates.json \
  --md-out docs/iterations/v0_data_audit.md
```

Gate definitions:

- `可以建模`: confirmed SKU/date/sales mapping, sufficient non-empty target observations, safe validation design, and no unresolved leakage blockers.
- `有条件建模`: core mapping exists, but limitations must be documented before baseline work.
- `暂不可建模`: missing mapping, empty target, zero-row derived panel, insufficient history, or unresolved target/feature semantics.

P0 gate rules:

- If `sales_graph` or another target candidate is present but internally all missing, status is `暂不可建模`.
- If converting graph-array data produces `daily_panel` with 0 rows, status is `暂不可建模`.
- If `y` is revenue, GMV, stock, price, click, impressions, rating, review, or cumulative sales instead of sales quantity, status is `暂不可建模` until corrected.
- If a dynamic feature is only observed after the forecast date and is not known at prediction time, exclude it.

## Stage 3: create or specify modeling interface

When WB graph-array conversion is needed, use:

```bash
python /home/oai/skills/sku-forecast/scripts/build_daily_panel_from_graph.py <data_path> \
  --id-col id \
  --month-col month \
  --target-graph-col sales_graph \
  --out data/processed/daily_panel.parquet \
  --manifest outputs/audit/data_snapshot_manifest.json
```

By default, do not explode `stocks_graph`, `price_graph`, `queries_graph`, or any other dynamic graph feature. Add `--graph-feature-cols ...` only after documenting that the feature is forecast-time safe; never add `revenue_graph` as a predictor by default.

Required artifacts:

```text
data/processed/daily_panel.parquet
configs/data_schema.yaml
outputs/audit/data_snapshot_manifest.json
docs/iterations/v0_schema_mapping.md
```

The conversion script must not preserve unspecified `*_graph` or sequence-like fields as static features. Its default dynamic graph feature list is empty. Add `stocks_graph`, `price_graph`, or `queries_graph` only after the Codex training code will shift them or confirm they are known before forecast time. `revenue_graph` is target-derived and blocked by default.

## Stage 4: generate Codex objective, not a framework

When the user wants Codex to do the implementation, write a copy-pasteable goal instead of building project code inside the skill. Use these references only as needed:

- `references/codex-goals-mode.md`
- `references/codex-training-goal-template.md`
- `references/agents-template.md`
- `references/feature-versioning.md`
- `references/evaluation-metrics.md`
- `references/long-tail-demand.md`
- `references/standardized-iteration-workflow.md`

Generate an objective when useful:

```bash
python /home/oai/skills/sku-forecast/scripts/generate_codex_goal.py \
  --schema-json outputs/audit/schema_candidates.json \
  --profile-json outputs/audit/data_profile.json \
  --md-out Agent.md
```

The objective must tell Codex to:

- Use the existing project structure when possible.
- Keep training logic in the repository, not in the skill.
- Start with baselines before MLForecast + CatBoost.
- Add only one major feature family per version.
- Preserve all metrics, predictions, configs, and reports by version.
- Produce a Chinese iteration report after each version.
- Stop and report if data is not modelable.
- Follow `references/standardized-iteration-workflow.md` for the version ladder, artifact contract, and keep/rollback decisions.

## Stage 5: govern experiment iteration

Use `references/feature-decision-tree.md`, `references/feature-versioning.md`, and `references/evaluation-metrics.md` to guide Codex.

Default standardized order:

1. `v1_baseline`: naive, moving average, zero/median, intermittent baseline.
2. `v2_lag_rolling`: shifted lags and rolling history features.
3. `v3_model_benchmark`: fixed v2 features, compare feasible model families with MLForecast + CatBoost as the main candidate.
4. `v4_calendar`: weekday, month, holiday/event features known ahead of time.
5. `v5_product_static`: category, brand, lifecycle, shop/platform, supplier.
6. `v6_price_stock`: only shifted or forecast-time safe price, discount, stock, or stockout features.
7. `v7_promo_ads`: only planned promotion/ad/search features known before the forecast date.
8. `v8_long_tail`: intermittent-demand handling and SKU segmentation.

Each version must answer:

- What changed?
- Why was this feature family chosen?
- Which metrics improved or worsened?
- Which SKU segments improved or worsened?
- Is there any leakage risk?
- Keep, rollback, partially keep, or investigate?
- What exactly should the next version test?

## Stage 6: validate Codex outputs

When Codex produces predictions and metrics, validate them:

```bash
python /home/oai/skills/sku-forecast/scripts/validate_forecast_outputs.py \
  --forecast outputs/predictions/latest_forecast.parquet \
  --metrics outputs/metrics/latest_metrics.json \
  --md-out docs/iterations/latest_output_validation.md \
  --json-out outputs/metrics/latest_output_validation.json
```

Minimum expected outputs:

```text
docs/iterations/v*_*.md
outputs/metrics/v*_metrics.json
outputs/metrics/experiment_registry.json
outputs/predictions/v*_predictions.parquet
configs/*.yaml
```

Do not accept final delivery based on empty templates, unrun code, random splits, missing predictions, missing segment metrics, or unreviewed leakage.

## Feature safety rules

Use `references/data-usage-contract.md` as the full contract.

Classify every feature as one of:

- `static_known`
- `history_derived`
- `future_known`
- `future_observed`
- `unknown_availability`

Allow `static_known`, `history_derived`, and confirmed `future_known` features. Exclude `future_observed`. Exclude or ask about `unknown_availability`.

## Output style

For planning or review, produce concise Chinese markdown with:

```text
# 当前结论
# 证据
# 阻塞问题
# Codex 目标 / 下一步命令
# 验收标准
```

For `Agent.md`, use an imperative task format with objective, constraints, version loop, required artifacts, and stop conditions.
