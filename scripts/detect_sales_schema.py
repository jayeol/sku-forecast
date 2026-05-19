#!/usr/bin/env python3
"""Detect candidate unique_id, ds, and y fields for SKU sales forecasting.

The detector uses heuristics and confidence scoring. It does not modify raw data
and should be treated as an audit assistant, not an infallible schema mapper.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SUPPORTED_SUFFIXES = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".parquet", ".json", ".jsonl", ".feather", ".pkl"}
SALES_PATTERNS = [
    r"sales?", r"sale[_\s-]?qty", r"qty", r"quantity", r"units?", r"volume", r"sold", r"order[_\s-]?qty",
    r"销量", r"销售数量", r"售出", r"件数", r"订单量",
]
DATE_PATTERNS = [r"date", r"day", r"dt", r"time", r"日期", r"统计日期", r"销售日期"]
ID_PATTERNS = [r"sku", r"sku[_\s-]?id", r"product[_\s-]?id", r"item[_\s-]?id", r"goods[_\s-]?id", r"barcode", r"nm[_\s-]?id", r"商品", r"货号", r"品名", r"name", r"product[_\s-]?name", r"goods[_\s-]?name"]
EXCLUDE_TARGET_PATTERNS = [
    r"amount", r"revenue", r"gmv", r"price", r"stock", r"inventory", r"click", r"impression", r"rate", r"ratio", r"rating", r"review",
    r"金额", r"销售额", r"收入", r"价格", r"库存", r"点击", r"曝光", r"转化", r"评分", r"评论",
]
ORDER_ID_PATTERNS = [r"order[_\s-]?id", r"transaction", r"流水", r"订单号", r"row[_\s-]?id", r"line[_\s-]?id"]
DATE_IN_NAME_PATTERNS = [
    r"\b20\d{2}[-_/\.](0?[1-9]|1[0-2])[-_/\.](0?[1-9]|[12]\d|3[01])\b",
    r"\b(0?[1-9]|[12]\d|3[01])[-_/\.](0?[1-9]|1[0-2])[-_/\.]20\d{2}\b",
    r"\b20\d{6}\b",
]


def import_pandas():
    try:
        import pandas as pd  # type: ignore
        return pd
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("pandas is required to detect schema") from exc


def match_any(text: str, patterns: list[str]) -> bool:
    t = str(text).lower()
    return any(re.search(p, t, flags=re.IGNORECASE) for p in patterns)


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def find_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path] if path.suffix.lower() in SUPPORTED_SUFFIXES else []
    out = []
    skip = {".git", ".venv", "venv", "__pycache__", "node_modules"}
    for current, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames if d not in skip]
        cur = Path(current)
        for name in filenames:
            p = cur / name
            if p.suffix.lower() in SUPPORTED_SUFFIXES:
                out.append(p)
    return sorted(out)


def read_df(path: Path, max_rows: int):
    pd = import_pandas()
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path, nrows=max_rows)
    if suffix == ".tsv":
        return pd.read_csv(path, sep="\t", nrows=max_rows)
    if suffix == ".txt":
        try:
            return pd.read_csv(path, nrows=max_rows)
        except Exception:
            return pd.read_csv(path, sep="\t", nrows=max_rows)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path, nrows=max_rows)
    if suffix == ".parquet":
        return pd.read_parquet(path).head(max_rows)
    if suffix == ".json":
        return pd.read_json(path).head(max_rows)
    if suffix == ".jsonl":
        return pd.read_json(path, lines=True, nrows=max_rows)
    if suffix == ".feather":
        return pd.read_feather(path).head(max_rows)
    if suffix == ".pkl":
        return pd.read_pickle(path).head(max_rows)
    raise ValueError(f"unsupported file type: {suffix}")


def score_sales_column(df, col: str) -> dict[str, Any]:
    pd = import_pandas()
    s = df[col]
    numeric = pd.to_numeric(s, errors="coerce")
    numeric_rate = float(numeric.notna().mean()) if len(s) else 0.0
    non_null = numeric.dropna()
    name_score = 0.35 if match_any(col, SALES_PATTERNS) else 0.0
    exclude_penalty = 0.45 if match_any(col, EXCLUDE_TARGET_PATTERNS) else 0.0
    numeric_score = 0.25 * numeric_rate
    non_negative_score = 0.15 if len(non_null) and float((non_null >= 0).mean()) >= 0.98 else 0.0
    non_empty_score = 0.1 if numeric_rate > 0.3 else 0.0
    zero_rate = float((non_null == 0).mean()) if len(non_null) else None
    zero_score = 0.1 if zero_rate is not None and zero_rate < 0.95 else 0.0
    variance_score = 0.05 if len(non_null) and non_null.nunique(dropna=True) > 1 else 0.0
    confidence = clamp(name_score + numeric_score + non_negative_score + non_empty_score + zero_score + variance_score - exclude_penalty)
    evidence = []
    if name_score:
        evidence.append("字段名包含销量语义")
    if exclude_penalty:
        evidence.append("字段名疑似金额/库存/价格/广告/评价等非销量字段")
    if numeric_rate >= 0.8:
        evidence.append("大部分值可解析为数值")
    if len(non_null) and float((non_null >= 0).mean()) >= 0.98:
        evidence.append("数值基本非负")
    if zero_rate is not None:
        evidence.append(f"零值比例约 {zero_rate:.1%}")
    return {
        "field": str(col),
        "confidence": round(confidence, 3),
        "numeric_rate": round(numeric_rate, 3),
        "zero_rate": None if zero_rate is None else round(zero_rate, 3),
        "missing_rate": round(float(s.isna().mean()), 3) if len(s) else None,
        "evidence": evidence,
    }


def score_date_column(df, col: str) -> dict[str, Any]:
    pd = import_pandas()
    s = df[col]
    name_score = 0.3 if match_any(col, DATE_PATTERNS) else 0.0
    # Pure numeric columns are often IDs, sales, stock, or prices. Do not treat
    # them as dates unless the field name itself carries date semantics.
    numeric = pd.to_numeric(s, errors="coerce")
    numeric_rate = float(numeric.notna().mean()) if len(s) else 0.0
    if numeric_rate > 0.9 and not name_score:
        parse_rate = 0.0
        unique_dates = 0
    else:
        with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parsed = pd.to_datetime(s, errors="coerce")
        parse_rate = float(parsed.notna().mean()) if len(s) else 0.0
        unique_dates = parsed.dropna().dt.date.nunique() if parsed.notna().any() else 0
    parse_score = 0.55 * parse_rate
    coverage_score = 0.15 if unique_dates >= 2 else 0.0
    confidence = clamp(name_score + parse_score + coverage_score)
    evidence = []
    if name_score:
        evidence.append("字段名包含日期语义")
    evidence.append(f"日期解析率约 {parse_rate:.1%}")
    evidence.append(f"样本中唯一日期数 {unique_dates}")
    return {"field": str(col), "confidence": round(confidence, 3), "date_parse_rate": round(parse_rate, 3), "unique_dates_sample": int(unique_dates), "evidence": evidence}


def score_id_column(df, col: str) -> dict[str, Any]:
    pd = import_pandas()
    s = df[col]
    n = len(s)
    nunique = int(s.nunique(dropna=True)) if n else 0
    unique_ratio = nunique / n if n else 0.0
    name_score = 0.45 if match_any(col, ID_PATTERNS) else 0.0
    order_penalty = 0.45 if match_any(col, ORDER_ID_PATTERNS) else 0.0
    date_penalty = 0.35 if match_any(col, DATE_PATTERNS) else 0.0
    target_penalty = 0.35 if match_any(col, SALES_PATTERNS + EXCLUDE_TARGET_PATTERNS) else 0.0

    numeric = pd.to_numeric(s, errors="coerce")
    numeric_rate = float(numeric.notna().mean()) if n else 0.0
    continuous_penalty = 0.2 if numeric_rate > 0.9 and unique_ratio > 0.7 and not name_score else 0.0

    # A forecasting entity should usually repeat across dates. Very high
    # uniqueness often indicates row/order IDs; very low uniqueness may be a
    # category rather than SKU. Keep the score moderate until date/y evidence
    # confirms a usable panel.
    cardinality_score = (0.2 if name_score else 0.12) if 1 < nunique < max(n * 0.98, 2) else 0.0
    repeat_score = (0.2 if name_score else 0.1) if unique_ratio < 0.9 and nunique > 1 else 0.0
    non_null_score = (0.1 if name_score else 0.05) if float(s.notna().mean()) > 0.9 else 0.0
    non_null_values = s.dropna()
    string_like_score = 0.05 if len(non_null_values) and non_null_values.astype(str).str.len().median() >= 2 else 0.0
    confidence = clamp(
        name_score
        + cardinality_score
        + repeat_score
        + non_null_score
        + string_like_score
        - order_penalty
        - date_penalty
        - target_penalty
        - continuous_penalty
    )
    evidence = []
    if name_score:
        evidence.append("字段名包含 SKU/商品语义")
    if order_penalty:
        evidence.append("字段名疑似订单号/流水号，不适合做预测实体")
    if date_penalty:
        evidence.append("字段名疑似日期字段，不适合做预测实体")
    if target_penalty:
        evidence.append("字段名疑似目标/价格/库存/广告等字段，不适合做预测实体")
    if continuous_penalty:
        evidence.append("字段像连续数值，不适合做 SKU 实体")
    evidence.append(f"样本唯一值 {nunique}，唯一率 {unique_ratio:.1%}")
    return {
        "field": str(col),
        "confidence": round(confidence, 3),
        "unique_count_sample": nunique,
        "unique_ratio_sample": round(unique_ratio, 3),
        "numeric_rate": round(numeric_rate, 3),
        "evidence": evidence,
    }


def detect_wide_date_columns(columns: list[str]) -> list[dict[str, Any]]:
    out = []
    for col in columns:
        c = str(col)
        if any(re.search(p, c) for p in DATE_IN_NAME_PATTERNS):
            metric_hint = "unknown"
            if match_any(c, SALES_PATTERNS):
                metric_hint = "sales_candidate"
            elif match_any(c, [r"stock", r"inventory", r"库存"]):
                metric_hint = "stock_candidate"
            elif match_any(c, [r"price", r"金额", r"销售额", r"gmv", r"价格"]):
                metric_hint = "value_or_price_candidate"
            out.append({"column": c, "metric_hint": metric_hint})
    return out


def analyze_file(path: Path, max_rows: int) -> dict[str, Any]:
    try:
        df = read_df(path, max_rows=max_rows)
        sales = sorted([score_sales_column(df, c) for c in df.columns], key=lambda x: x["confidence"], reverse=True)
        dates = sorted([score_date_column(df, c) for c in df.columns], key=lambda x: x["confidence"], reverse=True)
        ids = sorted([score_id_column(df, c) for c in df.columns], key=lambda x: x["confidence"], reverse=True)
        wide_cols = detect_wide_date_columns([str(c) for c in df.columns])
        feasible_core = bool(
            (ids and ids[0]["confidence"] >= 0.45)
            and ((dates and dates[0]["confidence"] >= 0.45) or len(wide_cols) >= 2)
            and ((sales and sales[0]["confidence"] >= 0.45) or any(c["metric_hint"] == "sales_candidate" for c in wide_cols))
        )
        if feasible_core:
            status = "core_schema_candidates_found"
        elif wide_cols:
            status = "wide_table_needs_confirmation"
        else:
            status = "schema_uncertain"
        return {
            "path": str(path),
            "status": "ok",
            "schema_status": status,
            "rows_sampled": int(len(df)),
            "columns": [str(c) for c in df.columns],
            "candidate_unique_id": ids[:10],
            "candidate_ds": dates[:10],
            "candidate_y": sales[:10],
            "wide_date_columns_sample": wide_cols[:100],
            "wide_date_column_count": len(wide_cols),
            "modeling_gate_hint": "可以继续字段确认" if feasible_core or wide_cols else "暂不可进入训练，需补充字段映射或数据",
        }
    except Exception as exc:
        return {"path": str(path), "status": "error", "error": str(exc)}


def to_markdown(result: dict[str, Any]) -> str:
    lines = ["# 销量预测 Schema 识别报告", "", f"- 生成时间：`{result['generated_at']}`", f"- 扫描路径：`{result['root']}`", ""]
    for f in result["files"]:
        lines.append(f"## `{f['path']}`")
        if f["status"] != "ok":
            lines.append(f"- 状态：读取失败")
            lines.append(f"- 错误：`{f.get('error')}`")
            lines.append("")
            continue
        lines.append(f"- Schema 状态：`{f['schema_status']}`")
        lines.append(f"- 建模门禁提示：{f['modeling_gate_hint']}")
        lines.append(f"- 宽表日期列数量：{f['wide_date_column_count']}")
        lines.append("")
        for title, key in [("候选 unique_id", "candidate_unique_id"), ("候选 ds", "candidate_ds"), ("候选 y", "candidate_y")]:
            lines.append(f"### {title}")
            lines.append("| 字段 | 置信度 | 证据 |")
            lines.append("|---|---:|---|")
            for c in f.get(key, [])[:5]:
                lines.append(f"| `{c['field']}` | {c['confidence']} | {'；'.join(c.get('evidence', []))} |")
            lines.append("")
        if f.get("wide_date_columns_sample"):
            lines.append("### 宽表日期列样例")
            for c in f["wide_date_columns_sample"][:30]:
                lines.append(f"- `{c['column']}`：{c['metric_hint']}")
            lines.append("")
    lines.append("## 注意")
    lines.append("此报告是启发式识别结果。进入训练前必须确认 `unique_id`、`ds`、`y` 映射和未来信息泄漏风险。")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Detect candidate SKU forecasting schema fields.")
    parser.add_argument("path", help="File or directory to analyze")
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--md-out", default=None)
    parser.add_argument("--max-rows", type=int, default=5000)
    parser.add_argument("--max-files", type=int, default=50)
    args = parser.parse_args()

    root = Path(args.path).resolve()
    files = find_files(root)[: args.max_files]
    result = {
        "root": str(root),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files_found": len(files),
        "files": [analyze_file(p, args.max_rows) for p in files],
    }
    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.md_out:
        Path(args.md_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md_out).write_text(to_markdown(result), encoding="utf-8")
    if not args.json_out and not args.md_out:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
