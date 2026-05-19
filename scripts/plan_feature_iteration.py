#!/usr/bin/env python3
"""Plan the next SKU forecast feature iteration from audit/profile/schema/metrics artifacts.

This helper is intentionally lightweight. It does not train a model. It reads
existing evidence and creates a hypothesis-driven next-step plan so the workflow
keeps iterating by necessary features rather than blind model swapping.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VERSION_ORDER = [
    "v0_data_audit",
    "v1_baseline",
    "v2_lag_rolling",
    "v3_calendar",
    "v4_product_static",
    "v5_price_stock",
    "v6_promo_ads",
    "v7_long_tail",
]

STATIC_PATTERNS = [
    r"category", r"cat", r"brand", r"shop", r"platform", r"supplier", r"spu", r"product", r"goods",
    r"类目", r"分类", r"品牌", r"店铺", r"平台", r"供应商", r"商品",
]
PRICE_STOCK_PATTERNS = [r"price", r"discount", r"stock", r"inventory", r"in_stock", r"价格", r"折扣", r"库存", r"断货"]
PROMO_AD_PATTERNS = [r"promo", r"campaign", r"ad", r"impression", r"click", r"conversion", r"活动", r"促销", r"广告", r"曝光", r"点击", r"转化"]
DATE_PATTERNS = [r"date", r"day", r"week", r"month", r"holiday", r"日期", r"星期", r"月份", r"节假日"]


def load_json(path: str | None) -> Any:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(path: str | None, obj: Any) -> None:
    if not path:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def write_text(path: str | None, text: str) -> None:
    if not path:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def match_any(text: str, patterns: list[str]) -> bool:
    t = str(text).lower()
    return any(re.search(p, t, flags=re.IGNORECASE) for p in patterns)


def iter_columns_from_profile(profile: Any) -> list[str]:
    cols: list[str] = []
    if not isinstance(profile, dict):
        return cols
    for f in profile.get("files", []):
        for c in f.get("column_profiles", []):
            name = c.get("name")
            if name is not None:
                cols.append(str(name))
    return sorted(set(cols))


def schema_reliable(schema: Any) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if not isinstance(schema, dict):
        return False, ["未提供 schema 检测结果"]
    files = schema.get("files", [])
    if not files:
        return False, ["schema 检测结果中没有文件记录"]
    ok = False
    for f in files:
        status = f.get("schema_status")
        if status == "core_schema_candidates_found":
            ok = True
        top_id = (f.get("candidate_unique_id_fields") or [{}])[0]
        top_ds = (f.get("candidate_date_fields") or [{}])[0]
        top_y = (f.get("candidate_sales_fields") or [{}])[0]
        if top_id.get("confidence", 0) < 0.45:
            reasons.append(f"{f.get('path')}: unique_id 置信度不足")
        if top_ds.get("confidence", 0) < 0.45 and not f.get("wide_date_columns"):
            reasons.append(f"{f.get('path')}: ds 置信度不足且未识别宽表日期列")
        if top_y.get("confidence", 0) < 0.45 and not any(x.get("metric_hint") == "sales_candidate" for x in f.get("wide_date_columns", [])):
            reasons.append(f"{f.get('path')}: y 置信度不足")
    return ok, reasons[:8]


def extract_experiments(metrics: Any) -> list[dict[str, Any]]:
    if not metrics:
        return []
    if isinstance(metrics, dict):
        if isinstance(metrics.get("experiments"), list):
            return [x for x in metrics["experiments"] if isinstance(x, dict)]
        if "version" in metrics:
            return [metrics]
        out = []
        for value in metrics.values():
            if isinstance(value, dict) and "version" in value:
                out.append(value)
            elif isinstance(value, list):
                out.extend([x for x in value if isinstance(x, dict) and "version" in x])
        return out
    if isinstance(metrics, list):
        return [x for x in metrics if isinstance(x, dict)]
    return []


def version_index(version: str) -> int:
    if version in VERSION_ORDER:
        return VERSION_ORDER.index(version)
    for i, name in enumerate(VERSION_ORDER):
        if str(version).startswith(name):
            return i
    return -1


def completed_versions(experiments: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for exp in experiments:
        v = str(exp.get("version") or exp.get("feature_version") or "")
        for known in VERSION_ORDER:
            if v.startswith(known):
                out.add(known)
    return out


def best_experiment(experiments: list[dict[str, Any]]) -> dict[str, Any] | None:
    candidates = []
    for exp in experiments:
        metrics = exp.get("metrics") if isinstance(exp.get("metrics"), dict) else exp
        wape = metrics.get("wape") if isinstance(metrics, dict) else None
        try:
            score = float(wape)
        except Exception:
            score = float("inf")
        candidates.append((score, exp))
    if not candidates:
        return None
    return sorted(candidates, key=lambda x: x[0])[0][1]


def choose_next(schema: Any, profile: Any, experiments: list[dict[str, Any]]) -> tuple[str, list[str], list[str]]:
    reliable, schema_reasons = schema_reliable(schema)
    cols = iter_columns_from_profile(profile)
    done = completed_versions(experiments)
    reasons: list[str] = []
    warnings: list[str] = []

    if not reliable:
        reasons.extend(schema_reasons or ["核心 schema 尚未可靠确认"])
        return "v0_data_audit", reasons, warnings
    if "v1_baseline" not in done:
        return "v1_baseline", ["schema 已有候选，但尚未发现 baseline 实验记录"], warnings
    if "v2_lag_rolling" not in done:
        return "v2_lag_rolling", ["baseline 已存在，下一步应验证历史销量 lag/rolling 特征是否提升 D+1 预测"], warnings
    if "v3_calendar" not in done:
        return "v3_calendar", ["已有历史销量特征后，应验证星期/月度/节假日等日历规律"], warnings

    has_static = any(match_any(c, STATIC_PATTERNS) for c in cols)
    has_price_stock = any(match_any(c, PRICE_STOCK_PATTERNS) for c in cols)
    has_promo_ad = any(match_any(c, PROMO_AD_PATTERNS) for c in cols)

    if "v4_product_static" not in done and has_static:
        return "v4_product_static", ["profile 中存在商品/店铺/平台等静态属性候选列，可验证 SKU 间差异"], warnings
    if "v4_product_static" not in done:
        warnings.append("未明显发现商品静态属性列，v4_product_static 可跳过或等待补充数据")

    if "v5_price_stock" not in done and has_price_stock:
        warnings.append("价格/库存类字段必须确认预测时可用，事后真实值不能直接用于 D+1 预测")
        return "v5_price_stock", ["profile 中存在价格/库存/断货候选列，且这类因素可能解释销量波动"], warnings
    if "v5_price_stock" not in done:
        warnings.append("未明显发现价格/库存字段，v5_price_stock 可跳过或等待补充数据")

    if "v6_promo_ads" not in done and has_promo_ad:
        warnings.append("促销/广告/流量字段必须确认预测日前已知，未来真实点击/曝光/转化属于泄漏")
        return "v6_promo_ads", ["profile 中存在活动/广告/流量候选列，可能解释异常波动"], warnings
    if "v6_promo_ads" not in done:
        warnings.append("未明显发现活动/广告计划字段，v6_promo_ads 可跳过或等待补充数据")

    if "v7_long_tail" not in done:
        return "v7_long_tail", ["主流程特征版本基本完成，建议单独处理长尾/间歇需求 SKU"], warnings

    return "final_delivery", ["已发现主要特征版本记录，下一步应整理最终交付文档和 HTML 研究报告"], warnings


def plan_details(next_version: str) -> dict[str, Any]:
    details = {
        "v0_data_audit": {
            "hypothesis": "核心字段或建模可行性尚不可靠，必须先完成字段确认和数据质量审计。",
            "features": [],
            "actions": ["确认 unique_id/ds/y", "识别宽表日期列", "判断可以建模/有条件建模/暂不可建模"],
            "success": "schema 映射可追溯，且可行性不是暂不可建模。",
        },
        "v1_baseline": {
            "hypothesis": "简单历史规则可以提供可预测性下限，用于判断复杂模型是否有价值。",
            "features": [],
            "actions": ["naive", "seasonal naive", "moving average", "zero/median for long-tail"],
            "success": "产出 baseline metrics 和验证预测，建立后续对比基准。",
        },
        "v2_lag_rolling": {
            "hypothesis": "历史销量惯性和近期趋势能改善 SKU D+1 预测。",
            "features": ["lag_1", "lag_7", "lag_14", "lag_28", "rolling_mean_7", "rolling_mean_14", "rolling_mean_28"],
            "actions": ["使用 MLForecast 构造 lag/rolling", "rolling 前必须 shift", "与 v1_baseline 对比"],
            "success": "WAPE 或关键分层误差优于 baseline，且无泄漏。",
        },
        "v3_calendar": {
            "hypothesis": "星期、月份、节假日和业务日历影响需求周期。",
            "features": ["weekday", "is_weekend", "day_of_month", "month", "holiday/event calendar if known"],
            "actions": ["增加日期特征", "若节假日表不可用则先使用基础 calendar", "与 v2 对比"],
            "success": "周期性 SKU 或整体指标改善，且无未来日历泄漏。",
        },
        "v4_product_static": {
            "hypothesis": "商品、类目、品牌、店铺或平台差异可以提升全局模型泛化。",
            "features": ["category", "brand", "shop", "platform", "supplier", "lifecycle_stage"],
            "actions": ["识别静态字段", "配置 CatBoost categorical features", "分析类目/店铺分层误差"],
            "success": "跨 SKU 泛化或关键业务维度误差改善。",
        },
        "v5_price_stock": {
            "hypothesis": "价格、折扣、库存和断货会影响真实销量与可售销量。",
            "features": ["price", "discount", "stock", "in_stock", "stockout_flag"],
            "actions": ["确认预测时可用性", "排除事后真实库存变化", "分析 stockout 对低销量的影响"],
            "success": "价格/库存敏感 SKU 改善，且泄漏检查通过。",
        },
        "v6_promo_ads": {
            "hypothesis": "预测日前已知的促销和广告计划可以解释活动波动。",
            "features": ["promo_flag", "promo_type", "campaign_id", "planned_ad_spend"],
            "actions": ["确认活动/广告字段是否提前已知", "排除未来真实点击/转化", "分析大促 SKU 误差"],
            "success": "活动期误差和 bias 改善，且无未来信息泄漏。",
        },
        "v7_long_tail": {
            "hypothesis": "长尾和间歇需求 SKU 需要单独评估或分支策略。",
            "features": ["zero_ratio", "nonzero_interval", "sales_tier"],
            "actions": ["划分销量层级", "比较 zero/median/intermittent baseline", "检查低销量高估"],
            "success": "长尾 SKU bias 和零销量命中得到解释或改善。",
        },
        "final_delivery": {
            "hypothesis": "主要实验已完成，可以沉淀交付方案和研究报告。",
            "features": [],
            "actions": ["汇总真实指标", "输出 final_delivery_plan.md", "输出 model_research_report.html"],
            "success": "交付状态、运行方式、结果解释、重训和排错方案完整。",
        },
    }
    return details.get(next_version, details["v0_data_audit"])


def to_markdown(plan: dict[str, Any]) -> str:
    d = plan["details"]
    lines = [
        "# 下一轮特征迭代计划",
        "",
        f"- 生成时间：`{plan['generated_at']}`",
        f"- 建议下一阶段：`{plan['next_version']}`",
        f"- 当前完成版本：{', '.join(plan['completed_versions']) if plan['completed_versions'] else '未发现实验记录'}",
        "",
        "## 推荐原因",
    ]
    for r in plan["reasons"]:
        lines.append(f"- {r}")
    if plan["warnings"]:
        lines.extend(["", "## 风险提醒"])
        for w in plan["warnings"]:
            lines.append(f"- {w}")
    lines.extend(["", "## 本轮假设", "", d["hypothesis"], "", "## 建议新增/检查特征"])
    if d["features"]:
        for f in d["features"]:
            lines.append(f"- `{f}`")
    else:
        lines.append("- 本阶段不以新增模型特征为主。")
    lines.extend(["", "## 执行动作"])
    for a in d["actions"]:
        lines.append(f"- {a}")
    lines.extend([
        "",
        "## 验收标准",
        "",
        d["success"],
        "",
        "## 必须记录",
        "",
        "- 与上一版本和 baseline 的 WAPE/MAE/RMSE/sMAPE/Bias 对比。",
        "- 整体、SKU、销量层级、长尾、可用业务维度的分层误差。",
        "- 泄漏检查结果。",
        "- 决策：保留、回退、部分保留、继续下一轮或返回审计。",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Plan the next feature-version iteration for SKU sales forecasting.")
    parser.add_argument("--schema-json", default=None, help="Path to schema_candidates.json")
    parser.add_argument("--profile-json", default=None, help="Path to data_profile.json")
    parser.add_argument("--metrics-json", default=None, help="Path to experiment registry or metrics JSON")
    parser.add_argument("--history-json", default=None, help="Optional extra experiment history JSON")
    parser.add_argument("--json-out", default=None, help="Path to write plan JSON")
    parser.add_argument("--md-out", default=None, help="Path to write plan Markdown")
    args = parser.parse_args()

    schema = load_json(args.schema_json)
    profile = load_json(args.profile_json)
    metrics = load_json(args.metrics_json)
    history = load_json(args.history_json)
    experiments = extract_experiments(metrics) + extract_experiments(history)
    next_version, reasons, warnings = choose_next(schema, profile, experiments)
    plan = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "next_version": next_version,
        "completed_versions": sorted(completed_versions(experiments), key=version_index),
        "best_experiment": best_experiment(experiments),
        "reasons": reasons,
        "warnings": warnings,
        "details": plan_details(next_version),
    }
    write_json(args.json_out, plan)
    md = to_markdown(plan)
    write_text(args.md_out, md)
    if not args.json_out and not args.md_out:
        print(md)


if __name__ == "__main__":
    main()
