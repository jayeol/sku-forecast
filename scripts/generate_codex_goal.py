#!/usr/bin/env python3
"""Generate a Codex Goals-ready objective for SKU sales forecasting.

This script is intentionally lightweight: it does not train models. It creates a
copy-pasteable goal document with project/data paths, strong constraints,
artifacts, stage plan, and acceptance criteria.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict


def read_json(path: str | None) -> Dict[str, Any]:
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        return {"_missing": str(p)}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - defensive CLI behavior
        return {"_error": f"failed to read {p}: {exc}"}


def _field(item: Any) -> str | None:
    if isinstance(item, dict):
        return item.get("column") or item.get("name") or item.get("field")
    if item:
        return str(item)
    return None


def summarize_schema(schema: Dict[str, Any]) -> str:
    if not schema:
        return "- Schema evidence: not provided yet. Codex must detect candidates before training."
    if schema.get("_missing"):
        return f"- Schema evidence: file missing: {schema['_missing']}"
    if schema.get("_error"):
        return f"- Schema evidence: {schema['_error']}"

    # Support this skill's detector output.
    if isinstance(schema.get("files"), list):
        lines = []
        for f in schema.get("files", [])[:5]:
            if f.get("status") != "ok":
                continue
            uid = _field((f.get("candidate_unique_id") or [None])[0])
            ds = _field((f.get("candidate_ds") or [None])[0])
            y = _field((f.get("candidate_y") or [None])[0])
            status = f.get("schema_status")
            gate = f.get("modeling_gate_hint")
            graph = f.get("graph_array_schema") or {}
            rec = graph.get("recommended_conversion") or {}
            graph_target = graph.get("target_graph_column") or {}
            graph_profile = graph_target.get("graph_profile") or {}
            non_missing = graph_profile.get("non_missing_value_rate_inside_sequence")
            bits = [f"file={f.get('path')}", f"status={status}"]
            if graph.get("detected") and rec.get("target_graph"):
                bits.append(f"recommended_graph_mapping=unique_id:{rec.get('unique_id')}, month:{rec.get('month')}, y:{rec.get('target_graph')}[day_index]")
                bits.append("dynamic_graph_default=none; derive shifted/point-in-time-safe features only")
            else:
                if uid:
                    bits.append(f"unique_id_candidate={uid}")
                if ds:
                    bits.append(f"ds_candidate={ds}")
                if y:
                    bits.append(f"y_candidate={y}")
            if rec.get("target_graph"):
                bits.append(f"target_graph={rec.get('target_graph')}")
            if non_missing is not None:
                bits.append(f"target_graph_non_missing={float(non_missing):.1%}")
            if gate:
                bits.append(f"gate={gate}")
            lines.append("- Schema evidence: " + ", ".join(bits))
        if lines:
            return "\n".join(lines)

    # Support user-authored schema summaries.
    parts = []
    for key in ["unique_id", "ds", "y"]:
        value = _field(schema.get(key))
        if value:
            parts.append(f"{key}={value}")
    if parts:
        return "- Schema evidence: " + ", ".join(parts)

    candidate_bits = []
    for key in ["unique_id_candidates", "ds_candidates", "y_candidates", "target_candidates"]:
        value = schema.get(key)
        if isinstance(value, list) and value:
            names = []
            for item in value[:3]:
                names.append(str(_field(item) or item))
            candidate_bits.append(f"{key}: {', '.join(names)}")
    if candidate_bits:
        return "- Schema candidates: " + "; ".join(candidate_bits)
    return "- Schema evidence: provided, but canonical fields still need confirmation."


def summarize_next_plan(plan: Dict[str, Any]) -> str:
    if not plan:
        return "- Next iteration hint: not provided. Codex must infer it from audit and metrics."
    for key in ["recommended_version", "next_version", "version"]:
        if plan.get(key):
            return f"- Next iteration hint: {plan[key]}"
    if plan.get("_missing"):
        return f"- Next iteration hint: plan file missing: {plan['_missing']}"
    return "- Next iteration hint: plan artifact provided; Codex should read it before choosing features."


def render_goal(args: argparse.Namespace) -> str:
    schema = read_json(args.schema_json)
    plan = read_json(args.next_plan_json)

    return f"""# Codex Goal: Build reproducible SKU D+1 sales forecasting pipeline with feature-version iteration

Repository: `{args.project_dir}`
Raw data path: `{args.data_path}`
Forecast target: SKU-level next-day sales, D+1.
Mode: {args.mode}

## Context already known

{summarize_schema(schema)}
{summarize_next_plan(plan)}

## Role

You are the engineering executor and experiment recorder. Inspect the repository and data, implement missing pieces, run safe experiments, record evidence, and stop only when the project is deliverable or when a minimal human confirmation is required.

## Non-negotiable rules

1. Never overwrite raw data.
2. Do not train before data audit and schema mapping are complete.
3. If the target graph or `y` is empty, fully missing, or not sales quantity, stop with `暂不可建模`.
4. Use `unique_id`, `ds`, `y` as the canonical modeling contract.
5. Use time-based validation only; random splits are forbidden.
6. Establish baselines before MLForecast + CatBoost.
7. Iterate by feature versions and hypotheses; do not blindly switch models.
8. Every feature must pass forecast-time availability review.
9. Record failed and rolled-back experiments; do not hide them.
10. Change at most one major feature family per experiment round.
11. Preserve the previous reproducible result before starting the next round. Do not overwrite prior metrics, predictions, models, configs, or experiment docs.
12. If any important overall or segment metric gets worse, explain whether to keep, roll back, or partially keep the change.
13. Never delete historical experiment documents. Supersede them with a new versioned document if needed.
14. Do not judge model quality by a single overall metric. Use overall metrics, segment metrics, bias, leakage review, and reproducibility.
15. Final documentation must be based on real artifacts and metrics, not templates.
16. Treat user-provided data and `data/raw/` as read-only. Write cleaned data, converted panels, caches, samples, and feature matrices only to derived paths.
17. Generate a data snapshot/lineage manifest before training.
18. Do not silently filter, impute, aggregate, deduplicate, cap outliers, or drop rows/SKUs/dates without documenting the rule, count, and impact.
19. All joins, lag/rolling features, encoders, target statistics, and preprocessing must be point-in-time safe.


## Data usage rules

- Raw source data is read-only. Do not modify, move, rename, overwrite, or delete files under `{args.data_path}` or `data/raw/`.
- Write all cleaned data, long-format panels, caches, samples, and feature matrices to derived paths such as `data/processed/`, `data/interim/`, or `outputs/`.
- Before training, write `outputs/audit/data_snapshot_manifest.json` or an equivalent lineage artifact with source files, row/column counts, date range, SKU count, conversion rules, filters, aggregation, cutoff dates, and derived outputs.
- Confirm `y` is sales quantity. Do not use revenue, GMV, stock, price, clicks, impressions, order amount, or cumulative sales as the target unless explicitly defined.
- Preserve zero sales as valid observations unless an audited rule says otherwise.
- Do not silently drop negative sales, duplicate keys, missing dates, all-zero SKUs, short-history SKUs, outliers, or unparsed columns. Document every decision.
- Use point-in-time logic for every time-dependent feature and join. No target-day or future values may enter training features.
- Classify every feature as `static_known`, `history_derived`, `future_known`, `future_observed`, or `unknown_availability`.
- Exclude `future_observed` features. Exclude or ask about `unknown_availability` features.
- Do not paste large raw-data samples into docs or logs. Use aggregate statistics and small anonymized examples.

## Stage plan

### Stage 0 - Project inventory

Read `README`, `AGENTS.md`, dependency files, configs, `src/`, `scripts/`, `docs/`, existing metrics, and existing predictions.
Write:

- `docs/iterations/v0_project_inventory.md`

### Stage 1 - Data profiling and schema detection

Inspect `{args.data_path}`. Identify candidate sales tables, long/wide/graph-array layout, `unique_id`, `ds`, `y`, static features, dynamic known features, and leakage-prone fields. If the data is WB-style `id + month + sales_graph`, treat it as a graph-array candidate and confirm the array-index-to-date rule before training.
Write:

- `docs/iterations/v0_data_profile.md`
- `docs/iterations/v0_schema_candidates.md`

If `unique_id`, `ds`, or `y` cannot be confirmed, stop and ask the smallest necessary question.

### Stage 2 - Modeling contract

Create or update:

- `configs/data_schema.yaml`
- `data/processed/daily_panel.parquet`
- `outputs/audit/data_snapshot_manifest.json`
- `docs/iterations/v0_schema_mapping.md`

For wide tables, document the exact wide-to-long conversion rule. For WB-style graph-array tables, document `unique_id = id`, `ds = first_day(month) + day_index`, and `y = sales_graph[day_index]` unless the audit proves a different mapping. Keep raw data read-only. Record source files, filters, aggregation, cutoff dates, missing-target policy, graph length mismatches, and derived outputs in the data snapshot manifest.

### Stage 3 - Baseline

Implement and run baselines: naive, seasonal naive if enough history exists, moving average, and zero/median baseline for long-tail SKUs when relevant.
Write:

- `outputs/metrics/v1_baseline_metrics.json`
- `outputs/predictions/v1_baseline_predictions.parquet`
- `docs/iterations/v1_baseline.md`

### Stage 4 - Standardized feature-version training loop

Implement or repair config-driven training:

- `configs/model_config.yaml`
- `configs/feature_config.yaml`
- `scripts/run_train.py`
- `scripts/run_predict.py`
- reusable modules under `src/forecast/`

Feature version sequence:

1. `v2_lag_rolling`: shifted lag and rolling sales features.
2. `v3_model_benchmark`: fixed v2 feature set, compare feasible model families with MLForecast + CatBoost as the primary candidate when feasible.
3. `v4_calendar`: weekday, weekend, month, known holidays/events.
4. `v5_product_static`: category, brand, shop, platform, lifecycle, supplier if available.
5. `v6_price_stock`: price, discount, stock only if proven known at forecast time; otherwise use shifted history only.
6. `v7_promo_ads`: planned promotion/ad features only if known before forecast date.
7. `v8_long_tail`: intermittent-demand branch, SKU segmentation, or specialist handling only if error analysis justifies it.

Do not add a later feature group unless audit or error analysis justifies it. Each experiment round may change at most one major feature family. Before starting a new version, confirm the previous version's metrics, predictions, model files, configs, and experiment document still exist and remain reproducible. Compare every candidate against the current champion, not only against the immediately previous run.

### Stage 5 - Standardized experiment loop

Run the loop as a sequence of controlled versions. Each version tests one explicit hypothesis and one major feature family while keeping the data snapshot, validation split, metric definitions, and candidate model set comparable.

Required version ladder:

- `v1_baseline`: naive, moving average, zero/median/intermittent baselines.
- `v2_lag_rolling`: shifted lag and rolling sales features.
- `v3_model_benchmark`: same features as v2, compare candidate models allowed by project dependencies, with MLForecast + CatBoost as the primary model when feasible.
- `v4_calendar`: add only forecast-known calendar features.
- `v5_product_static`: add only static SKU/product/shop attributes.
- `v6_price_stock`: add only price/stock features that are shifted or confirmed known before forecast time.
- `v7_promo_ads`: add only planned promo/ad/search features known before forecast time.
- `v8_long_tail`: segmentation, intermittent-demand strategy, or specialist branch only if prior error analysis justifies it.

Each version must write:

- `outputs/metrics/<version>_metrics.json`
- `outputs/predictions/<version>_validation_predictions.parquet`
- `outputs/models/<version>/` when a model is trained
- `configs/feature_versions/<version>.yaml` or equivalent feature manifest
- `docs/iterations/<version>_experiment.md`

Maintain:

- `outputs/metrics/experiment_registry.json`

Each experiment doc must include hypothesis, the single main feature family changed, model candidates compared, validation design, overall metrics, segment errors, leakage review, previous-artifact preservation check, decision, rollback reasoning when needed, and next action. If metrics decline, document keep/rollback/partial-keep reasoning before moving on. Do not delete old experiment docs; write a new superseding doc when a conclusion changes.

### Stage 6 - Final forecast and delivery docs

Select the best acceptable version based on WAPE and segment stability. Generate:

- `outputs/predictions/latest_forecast.parquet`
- `outputs/metrics/latest_metrics.json`
- `docs/final_delivery_plan.md`
- `reports/model_research_report.html`

`latest_forecast.parquet` must contain:

- `unique_id`
- `forecast_date`
- `yhat_raw`
- `yhat`
- `model_version`
- `feature_version`
- `run_time`

## Acceptance criteria

- `configs/data_schema.yaml` exists and maps `unique_id`, `ds`, `y`.
- `data/processed/daily_panel.parquet`
- `outputs/audit/data_snapshot_manifest.json` exists or a blocked document explains why it cannot be created.
- Baseline is completed before MLForecast + CatBoost.
- At least `v1_baseline`, `v2_lag_rolling`, and a same-feature model benchmark are evaluated when data allows.
- Each version has a feature manifest and explicitly lists candidate models compared or explains why only one model was feasible.
- Time-based validation is used everywhere.
- Metrics include WAPE, MAE, RMSE, sMAPE, Bias.
- Segment analysis covers SKU volume tiers and long-tail/intermittent SKUs when applicable.
- Leakage review is documented for every feature version.
- `outputs/metrics/experiment_registry.json` records all versions and decisions.
- Every experiment records the single main feature family changed, previous-artifact preservation, segment metrics, and rollback decision when needed.
- `latest_forecast.parquet` follows the prediction contract.
- Final status is one of: `可交付`, `有条件可交付`, `暂不可交付`.

## Blocking rule

When blocked, do not guess silently. Write a blocked document under `docs/iterations/` with evidence and ask the smallest necessary human question. Continue any independent audit or documentation work that remains safe.
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a Codex Goals-ready SKU forecasting objective.")
    parser.add_argument("--project-dir", default=".", help="Repository/project directory shown in the Codex goal.")
    parser.add_argument("--data-path", required=True, help="Raw data path to include in the Codex goal.")
    parser.add_argument("--mode", choices=["full", "audit", "train", "iterate", "finalize"], default="full")
    parser.add_argument("--schema-json", help="Optional schema_candidates.json or data_schema-like JSON.")
    parser.add_argument("--profile-json", help="Optional data_profile.json. Accepted for workflow compatibility; Codex should read it directly when present.")
    parser.add_argument("--next-plan-json", help="Optional next_iteration_plan.json.")
    parser.add_argument("--md-out", required=True, help="Output Markdown goal path.")
    args = parser.parse_args()

    out = Path(args.md_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_goal(args), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
