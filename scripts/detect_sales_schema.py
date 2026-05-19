#!/usr/bin/env python3
"""Detect candidate unique_id, ds, and y fields for SKU sales forecasting.

The detector uses heuristics and confidence scoring. It does not modify raw data
and should be treated as an audit assistant, not an infallible schema mapper.
It supports both ordinary long/wide tables and WB-style monthly graph-array
schemas such as id + month + sales_graph.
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
DATE_PATTERNS = [r"date", r"day", r"dt", r"time", r"month", r"year", r"日期", r"统计日期", r"销售日期", r"月份", r"年月"]
ID_PATTERNS = [
    r"^id$", r"sku", r"sku[_\s-]?id", r"product[_\s-]?id", r"item[_\s-]?id", r"goods[_\s-]?id",
    r"itemid", r"barcode", r"nm[_\s-]?id", r"商品", r"货号", r"品名", r"name", r"product[_\s-]?name", r"goods[_\s-]?name",
]
EXCLUDE_TARGET_PATTERNS = [
    r"amount", r"revenue", r"gmv", r"price", r"stock", r"inventory", r"click", r"impression", r"query", r"queries",
    r"rate", r"ratio", r"rating", r"review", r"金额", r"销售额", r"收入", r"价格", r"库存", r"点击", r"曝光", r"搜索",
    r"转化", r"评分", r"评论",
]
ORDER_ID_PATTERNS = [r"order[_\s-]?id", r"transaction", r"流水", r"订单号", r"row[_\s-]?id", r"line[_\s-]?id"]
DATE_IN_NAME_PATTERNS = [
    r"\b20\d{2}[-_/\.](0?[1-9]|1[0-2])[-_/\.](0?[1-9]|[12]\d|3[01])\b",
    r"\b(0?[1-9]|[12]\d|3[01])[-_/\.](0?[1-9]|1[0-2])[-_/\.]20\d{2}\b",
    r"\b20\d{6}\b",
]
GRAPH_PATTERNS = [r"_graph$", r"graph$", r"daily[_\s-]?series", r"series", r"日序列", r"趋势"]
GRAPH_DYNAMIC_HINTS = [r"stock", r"price", r"queries", r"query", r"revenue", r"库存", r"价格", r"搜索", r"销售额"]
DURATION_OR_COUNT_PATTERNS = [r"days[_\s-]?in", r"day[_\s-]?count", r"days[_\s-]?count", r"count", r"length", r"age", r"天数", r"数量"]
STRONG_DATE_NAME_PATTERNS = [r"^date$", r"date$", r"^dt$", r"month", r"year", r"日期", r"统计日期", r"销售日期", r"月份", r"年月"]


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


def safe_nunique(series) -> int:
    try:
        return int(series.nunique(dropna=True))
    except Exception:
        try:
            return len({safe_hashable(x) for x in series.dropna().tolist()})
        except Exception:
            return 0


def safe_hashable(value: Any) -> str:
    if is_sequence_like(value):
        return repr(sequence_to_list(value)[:10])
    try:
        hash(value)
        return repr(value)
    except Exception:
        return repr(value)


def is_sequence_like(value: Any) -> bool:
    if value is None or isinstance(value, (str, bytes, bytearray, dict)):
        return False
    return isinstance(value, (list, tuple)) or hasattr(value, "shape") and hasattr(value, "tolist")


def sequence_to_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, tuple):
        value = list(value)
    if not isinstance(value, list):
        return []
    return value


def sequence_profile(s) -> dict[str, Any]:
    pd = import_pandas()
    seq_values = []
    lengths = []
    flat = []
    for v in s.dropna().head(1000).tolist():
        if is_sequence_like(v):
            arr = sequence_to_list(v)
            seq_values.append(arr)
            lengths.append(len(arr))
            flat.extend(arr[:64])
    seq_rate = len(seq_values) / len(s) if len(s) else 0.0
    median_len = int(pd.Series(lengths).median()) if lengths else 0
    length_consistency = float((pd.Series(lengths) == median_len).mean()) if lengths else 0.0
    numeric = pd.to_numeric(pd.Series(flat), errors="coerce") if flat else pd.Series([], dtype="float64")
    numeric_rate = float(numeric.notna().mean()) if len(numeric) else 0.0
    non_missing_numeric = numeric.dropna()
    non_missing_value_rate = float(numeric.notna().mean()) if len(numeric) else 0.0
    zero_rate = float((non_missing_numeric == 0).mean()) if len(non_missing_numeric) else None
    non_negative_rate = float((non_missing_numeric >= 0).mean()) if len(non_missing_numeric) else None
    return {
        "sequence_rate": round(seq_rate, 3),
        "sequence_rows_sample": len(seq_values),
        "median_length": median_len,
        "length_consistency": round(length_consistency, 3),
        "numeric_rate_inside_sequence": round(numeric_rate, 3),
        "non_missing_value_rate_inside_sequence": round(non_missing_value_rate, 3),
        "zero_rate_inside_sequence": None if zero_rate is None else round(zero_rate, 3),
        "non_negative_rate_inside_sequence": None if non_negative_rate is None else round(non_negative_rate, 3),
    }


def score_graph_array_column(df, col: str) -> dict[str, Any] | None:
    s = df[col]
    prof = sequence_profile(s)
    if prof["sequence_rate"] < 0.2:
        return None
    name_score = 0.35 if match_any(col, GRAPH_PATTERNS) else 0.0
    sales_score = 0.35 if match_any(col, SALES_PATTERNS) else 0.0
    exclude_penalty = 0.35 if match_any(col, EXCLUDE_TARGET_PATTERNS) and not match_any(col, SALES_PATTERNS) else 0.0
    length_score = 0.15 if 7 <= prof["median_length"] <= 366 and prof["length_consistency"] >= 0.7 else 0.0
    numeric_score = 0.15 * float(prof["numeric_rate_inside_sequence"])
    non_missing_rate = float(prof.get("non_missing_value_rate_inside_sequence") or 0.0)
    non_missing_score = 0.20 * non_missing_rate
    confidence = clamp(name_score + sales_score + length_score + numeric_score + non_missing_score - exclude_penalty)
    if non_missing_rate <= 0.0:
        # A graph column whose arrays are present but all internal values are missing
        # is not a usable target or dynamic feature. Keep it visible as evidence,
        # but prevent it from passing the modeling gate.
        confidence = min(confidence, 0.20)
    elif sales_score and non_missing_rate < 0.05:
        confidence = min(confidence, 0.40)
    evidence = [
        f"字段是数组/序列，样本序列率约 {prof['sequence_rate']:.1%}",
        f"样本序列中位长度 {prof['median_length']}",
        f"序列内部非缺失数值率约 {non_missing_rate:.1%}",
    ]
    if sales_score:
        if non_missing_rate <= 0.0:
            evidence.append("字段名包含销量语义，但序列内部全为空，不能作为可训练目标")
        else:
            evidence.append("字段名包含销量语义，适合作为 graph-array 目标候选")
    if exclude_penalty:
        evidence.append("字段名更像库存/价格/收入/流量等动态特征，不应默认作为 y")
    if length_score:
        evidence.append("序列长度像日级或周期内观测值")
    return {
        "field": str(col),
        "kind": "graph_array",
        "confidence": round(confidence, 3),
        "graph_profile": prof,
        "availability_hint": "target_candidate" if sales_score and not exclude_penalty and non_missing_rate > 0.0 else "dynamic_feature_or_auxiliary",
        "evidence": evidence,
    }


def score_sales_column(df, col: str) -> dict[str, Any]:
    pd = import_pandas()
    graph_score = score_graph_array_column(df, col)
    if graph_score:
        return graph_score
    s = df[col]
    numeric = pd.to_numeric(s, errors="coerce")
    numeric_rate = float(numeric.notna().mean()) if len(s) else 0.0
    non_null = numeric.dropna()
    name_score = 0.35 if match_any(col, SALES_PATTERNS) else 0.0
    exclude_penalty = 0.45 if match_any(col, EXCLUDE_TARGET_PATTERNS) else 0.0
    duration_penalty = 0.35 if match_any(col, DURATION_OR_COUNT_PATTERNS) and not match_any(col, SALES_PATTERNS) else 0.0
    id_penalty = 0.35 if match_any(col, ID_PATTERNS + ORDER_ID_PATTERNS) else 0.0
    bool_penalty = 0.2 if str(s.dtype).lower() in {"bool", "boolean"} else 0.0
    numeric_score = 0.25 * numeric_rate
    non_negative_score = 0.15 if len(non_null) and float((non_null >= 0).mean()) >= 0.98 else 0.0
    non_empty_score = 0.1 if numeric_rate > 0.3 else 0.0
    zero_rate = float((non_null == 0).mean()) if len(non_null) else None
    zero_score = 0.1 if zero_rate is not None and zero_rate < 0.95 else 0.0
    variance_score = 0.05 if len(non_null) and safe_nunique(non_null) > 1 else 0.0
    confidence = clamp(name_score + numeric_score + non_negative_score + non_empty_score + zero_score + variance_score - exclude_penalty - duration_penalty - id_penalty - bool_penalty)
    if not name_score and confidence > 0.35:
        confidence = 0.35
    evidence = []
    if name_score:
        evidence.append("字段名包含销量语义")
    if exclude_penalty:
        evidence.append("字段名疑似金额/库存/价格/广告/评价等非销量字段")
    if duration_penalty:
        evidence.append("字段名疑似天数/计数字段，不应默认作为销量目标")
    if id_penalty:
        evidence.append("字段名疑似实体/订单标识，不应默认作为销量目标")
    if bool_penalty:
        evidence.append("布尔字段不应默认作为销量目标")
    if numeric_rate >= 0.8:
        evidence.append("大部分值可解析为数值")
    if len(non_null) and float((non_null >= 0).mean()) >= 0.98:
        evidence.append("数值基本非负")
    if zero_rate is not None:
        evidence.append(f"零值比例约 {zero_rate:.1%}")
    return {
        "field": str(col),
        "kind": "scalar",
        "confidence": round(confidence, 3),
        "numeric_rate": round(numeric_rate, 3),
        "zero_rate": None if zero_rate is None else round(zero_rate, 3),
        "missing_rate": round(float(s.isna().mean()), 3) if len(s) else None,
        "evidence": evidence,
    }


def score_date_column(df, col: str) -> dict[str, Any]:
    pd = import_pandas()
    s = df[col]
    duration_or_count = match_any(col, DURATION_OR_COUNT_PATTERNS)
    strong_date_name = match_any(col, STRONG_DATE_NAME_PATTERNS) and not duration_or_count
    name_score = 0.3 if strong_date_name else (0.12 if match_any(col, DATE_PATTERNS) and not duration_or_count else 0.0)
    if any(is_sequence_like(x) for x in s.dropna().head(20).tolist()):
        return {"field": str(col), "confidence": 0.0, "date_parse_rate": 0.0, "unique_dates_sample": 0, "evidence": ["字段是数组/序列，不适合作为 ds 标量字段"]}
    numeric = pd.to_numeric(s, errors="coerce")
    numeric_rate = float(numeric.notna().mean()) if len(s) else 0.0
    if numeric_rate > 0.9 and not strong_date_name:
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
    # A single month column can still be a valid anchor for graph-array rows.
    month_anchor_score = 0.12 if match_any(col, [r"month", r"月份", r"年月"]) and parse_rate >= 0.8 else 0.0
    confidence = clamp(name_score + parse_score + coverage_score + month_anchor_score)
    evidence = []
    if name_score:
        evidence.append("字段名包含日期/月度语义")
    evidence.append(f"日期解析率约 {parse_rate:.1%}")
    evidence.append(f"样本中唯一日期数 {unique_dates}")
    if month_anchor_score:
        evidence.append("可作为 graph-array 的月度起点字段")
    return {"field": str(col), "kind": "scalar_date", "confidence": round(confidence, 3), "date_parse_rate": round(parse_rate, 3), "unique_dates_sample": int(unique_dates), "evidence": evidence}


def score_id_column(df, col: str, graph_array_present: bool = False) -> dict[str, Any]:
    pd = import_pandas()
    s = df[col]
    if any(is_sequence_like(x) for x in s.dropna().head(20).tolist()):
        return {"field": str(col), "confidence": 0.0, "unique_count_sample": 0, "unique_ratio_sample": 0.0, "numeric_rate": 0.0, "evidence": ["字段是数组/序列，不适合作为 unique_id"]}
    n = len(s)
    nunique = safe_nunique(s) if n else 0
    unique_ratio = nunique / n if n else 0.0
    name_score = 0.45 if match_any(col, ID_PATTERNS) else 0.0
    order_penalty = 0.45 if match_any(col, ORDER_ID_PATTERNS) else 0.0
    date_penalty = 0.35 if match_any(col, DATE_PATTERNS) else 0.0
    target_penalty = 0.35 if match_any(col, SALES_PATTERNS + EXCLUDE_TARGET_PATTERNS) else 0.0

    numeric = pd.to_numeric(s, errors="coerce")
    numeric_rate = float(numeric.notna().mean()) if n else 0.0
    continuous_penalty = 0.2 if numeric_rate > 0.9 and unique_ratio > 0.7 and not name_score else 0.0
    if graph_array_present and name_score and unique_ratio >= 0.9 and nunique > 1:
        cardinality_score = 0.25
        repeat_score = 0.1
    else:
        cardinality_score = (0.2 if name_score else 0.12) if 1 < nunique < max(n * 0.98, 2) else 0.0
        repeat_score = (0.2 if name_score else 0.1) if unique_ratio < 0.9 and nunique > 1 else 0.0
    non_null_score = (0.1 if name_score else 0.05) if float(s.notna().mean()) > 0.9 else 0.0
    non_null_values = s.dropna()
    string_like_score = 0.05 if len(non_null_values) and non_null_values.astype(str).str.len().median() >= 2 else 0.0
    confidence = clamp(name_score + cardinality_score + repeat_score + non_null_score + string_like_score - order_penalty - date_penalty - target_penalty - continuous_penalty)
    evidence = []
    if name_score:
        evidence.append("字段名包含 SKU/商品/实体语义")
    if graph_array_present and unique_ratio >= 0.9:
        evidence.append("检测到 graph-array，每行可代表一个 SKU/月实体，因此高唯一率可接受")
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
        "kind": "scalar_id",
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


def _prefer_named_candidate(candidates: list[dict[str, Any]], preferred_names: list[str], min_confidence: float = 0.0) -> dict[str, Any] | None:
    lower_to_candidate = {str(c.get("field") or "").lower(): c for c in candidates}
    for name in preferred_names:
        c = lower_to_candidate.get(name.lower())
        if c and float(c.get("confidence") or 0.0) >= min_confidence:
            return c
    for c in candidates:
        if float(c.get("confidence") or 0.0) >= min_confidence:
            return c
    return None



def get_candidate_by_field(candidates: list[dict[str, Any]], field: str, min_confidence: float = 0.0) -> dict[str, Any] | None:
    wanted = str(field).lower()
    for c in candidates:
        if str(c.get("field", "")).lower() == wanted and float(c.get("confidence") or 0.0) >= min_confidence:
            return c
    return None


def choose_graph_unique_id(id_candidates: list[dict[str, Any]]) -> str | None:
    for preferred in ["id", "sku_id", "sku", "nm_id", "product_id", "goods_id"]:
        c = get_candidate_by_field(id_candidates, preferred, 0.45)
        if c:
            return str(c["field"])
    return id_candidates[0]["field"] if id_candidates and id_candidates[0].get("confidence", 0) >= 0.45 else None


def choose_graph_month_anchor(month_candidates: list[dict[str, Any]]) -> str | None:
    # For monthly graph-array exports, a literal month column is the period anchor.
    # Product launch/first-sale dates parse well but must not anchor graph arrays.
    for preferred in ["month", "月份", "年月", "stat_month", "data_month"]:
        c = get_candidate_by_field(month_candidates, preferred, 0.45)
        if c:
            return str(c["field"])
    for c in month_candidates:
        name = str(c.get("field", "")).lower()
        if any(bad in name for bad in ["first", "launch", "create", "created", "sku_first"]):
            continue
        if float(c.get("confidence") or 0.0) >= 0.45:
            return str(c["field"])
    return None


def choose_graph_target(graph_columns: list[dict[str, Any]]) -> dict[str, Any] | None:
    valid_targets = [
        c for c in graph_columns
        if c.get("availability_hint") == "target_candidate"
        and float((c.get("graph_profile") or {}).get("non_missing_value_rate_inside_sequence") or 0.0) > 0.0
        and float(c.get("confidence") or 0.0) >= 0.45
    ]
    for preferred in ["sales_graph", "sale_graph", "qty_graph", "quantity_graph", "销量_graph"]:
        c = get_candidate_by_field(valid_targets, preferred, 0.45)
        if c:
            return c
    return valid_targets[0] if valid_targets else None

def detect_graph_array_schema(df) -> dict[str, Any]:
    graph_columns = []
    for c in df.columns:
        candidate = score_graph_array_column(df, c)
        if candidate:
            graph_columns.append(candidate)
    graph_columns = sorted(graph_columns, key=lambda x: x["confidence"], reverse=True)
    target_candidates = [c for c in graph_columns if c.get("availability_hint") == "target_candidate" and c.get("confidence", 0) >= 0.45]
    target = _prefer_named_candidate(target_candidates, ["sales_graph", "sale_graph", "qty_graph", "orders_graph"], 0.45)
    month_candidates = sorted([score_date_column(df, c) for c in df.columns], key=lambda x: x["confidence"], reverse=True)
    id_candidates = sorted([score_id_column(df, c, graph_array_present=bool(graph_columns)) for c in df.columns], key=lambda x: x["confidence"], reverse=True)
    recommended_id = _prefer_named_candidate(id_candidates, ["id", "sku_id", "nm_id", "unique_id", "sku"], 0.45)
    recommended_month = _prefer_named_candidate(month_candidates, ["month", "月份", "年月"], 0.45)
    dynamic_graphs = [c for c in graph_columns if c.get("field") != (target or {}).get("field")]
    recommended = {
        "layout": "graph_array_monthly_panel" if graph_columns else None,
        "unique_id": recommended_id.get("field") if recommended_id else None,
        "month": recommended_month.get("field") if recommended_month else None,
        "target_graph": (target or {}).get("field"),
        "ds_rule": "ds = first_day(month) + zero_based_day_index",
        "y_rule": "y = target_graph[zero_based_day_index]",
        "feature_policy": "dynamic graph features default to excluded; only explicitly allow forecast-time safe, usually shifted, features",
    }
    return {
        "detected": bool(graph_columns),
        "target_graph_column": target,
        "graph_columns": graph_columns[:20],
        "dynamic_graph_columns": dynamic_graphs[:20],
        "month_anchor_candidates": month_candidates[:10],
        "id_candidates": id_candidates[:10],
        "recommended_conversion": recommended,
    }


def analyze_file(path: Path, max_rows: int) -> dict[str, Any]:
    try:
        df = read_df(path, max_rows=max_rows)
        graph_schema = detect_graph_array_schema(df)
        graph_present = bool(graph_schema.get("detected"))
        sales = sorted([score_sales_column(df, c) for c in df.columns], key=lambda x: x["confidence"], reverse=True)
        # In graph-array layouts, the validated sales_graph target is the primary
        # day-level y even when scalar monthly/current-state sales-like fields have
        # high heuristic scores.
        graph_target_for_y = (graph_schema.get("target_graph_column") or {}).get("field")
        if graph_target_for_y:
            sales = sorted(
                sales,
                key=lambda x: (str(x.get("field")) != str(graph_target_for_y), -float(x.get("confidence") or 0.0)),
            )
        dates = sorted([score_date_column(df, c) for c in df.columns], key=lambda x: x["confidence"], reverse=True)
        ids = sorted([score_id_column(df, c, graph_array_present=graph_present) for c in df.columns], key=lambda x: x["confidence"], reverse=True)
        wide_cols = detect_wide_date_columns([str(c) for c in df.columns])
        graph_conv = graph_schema.get("recommended_conversion") or {}
        graph_target = graph_schema.get("target_graph_column") or {}
        def promote_field(candidates, field_name):
            if not field_name:
                return candidates
            field_name = str(field_name)
            return [c for c in candidates if c.get("field") == field_name] + [c for c in candidates if c.get("field") != field_name]

        ids = promote_field(ids, graph_conv.get("unique_id"))
        dates = promote_field(dates, graph_conv.get("month"))
        if graph_target and graph_target.get("field"):
            # In graph-array monthly panels the daily target is the array value, so
            # expose it ahead of scalar sales-like totals such as basic_sale.
            sales = [graph_target] + [c for c in sales if c.get("field") != graph_target.get("field")]
        graph_target_profile = graph_target.get("graph_profile") or {}
        graph_target_non_missing = float(graph_target_profile.get("non_missing_value_rate_inside_sequence") or 0.0)
        sales_like_graph_columns = [
            c for c in (graph_schema.get("graph_columns") or [])
            if match_any(c.get("field", ""), SALES_PATTERNS)
        ]
        sales_like_graph_all_empty = bool(
            sales_like_graph_columns
            and all(float((c.get("graph_profile") or {}).get("non_missing_value_rate_inside_sequence") or 0.0) <= 0.0 for c in sales_like_graph_columns)
        )
        graph_core = bool(
            graph_present
            and graph_conv.get("unique_id")
            and graph_conv.get("month")
            and graph_conv.get("target_graph")
            and graph_target_non_missing > 0.0
            and float(graph_target.get("confidence") or 0.0) >= 0.45
        )
        feasible_core = bool(
            graph_core or (
                (ids and ids[0]["confidence"] >= 0.45)
                and ((dates and dates[0]["confidence"] >= 0.45) or len(wide_cols) >= 2)
                and ((sales and sales[0]["confidence"] >= 0.45) or any(c["metric_hint"] == "sales_candidate" for c in wide_cols))
            )
        )
        if graph_core:
            status = "graph_array_schema_candidates_found"
        elif feasible_core:
            status = "core_schema_candidates_found"
        elif wide_cols:
            status = "wide_table_needs_confirmation"
        elif graph_present:
            if sales_like_graph_all_empty or (graph_target and graph_target_non_missing <= 0.0):
                status = "graph_array_target_empty"
            else:
                status = "graph_array_needs_confirmation"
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
            "graph_array_schema": graph_schema,
            "modeling_gate_hint": "可以继续字段确认" if feasible_core or wide_cols else ("暂不可进入训练，target graph 内部为空" if status == "graph_array_target_empty" else "暂不可进入训练，需补充字段映射或数据"),
        }
    except Exception as exc:
        return {"path": str(path), "status": "error", "error": str(exc)}


def to_markdown(result: dict[str, Any]) -> str:
    lines = ["# 销量预测 Schema 识别报告", "", f"- 生成时间：`{result['generated_at']}`", f"- 扫描路径：`{result['root']}`", ""]
    for f in result["files"]:
        lines.append(f"## `{f['path']}`")
        if f["status"] != "ok":
            lines.append("- 状态：读取失败")
            lines.append(f"- 错误：`{f.get('error')}`")
            lines.append("")
            continue
        lines.append(f"- Schema 状态：`{f['schema_status']}`")
        lines.append(f"- 建模门禁提示：{f['modeling_gate_hint']}")
        lines.append(f"- 宽表日期列数量：{f['wide_date_column_count']}")
        graph = f.get("graph_array_schema") or {}
        if graph.get("detected"):
            rec = graph.get("recommended_conversion") or {}
            lines.append(f"- Graph-array：已检测到 `{len(graph.get('graph_columns') or [])}` 个序列字段")
            lines.append(f"- 推荐转换：unique_id=`{rec.get('unique_id') or '待确认'}`，month=`{rec.get('month') or '待确认'}`，target_graph=`{rec.get('target_graph') or '待确认'}`")
        lines.append("")
        for title, key in [("候选 unique_id", "candidate_unique_id"), ("候选 ds", "candidate_ds"), ("候选 y", "candidate_y")]:
            lines.append(f"### {title}")
            lines.append("| 字段 | 类型 | 置信度 | 证据 |")
            lines.append("|---|---|---:|---|")
            for c in f.get(key, [])[:5]:
                lines.append(f"| `{c['field']}` | {c.get('kind', '')} | {c['confidence']} | {'；'.join(c.get('evidence', []))} |")
            lines.append("")
        if graph.get("detected"):
            lines.append("### Graph-array 字段样例")
            lines.append("| 字段 | 置信度 | 中位长度 | 用途提示 |")
            lines.append("|---|---:|---:|---|")
            for c in graph.get("graph_columns", [])[:10]:
                gp = c.get("graph_profile") or {}
                lines.append(f"| `{c['field']}` | {c['confidence']} | {gp.get('median_length')} | {c.get('availability_hint')} |")
            lines.append("")
        if f.get("wide_date_columns_sample"):
            lines.append("### 宽表日期列样例")
            for c in f["wide_date_columns_sample"][:30]:
                lines.append(f"- `{c['column']}`：{c['metric_hint']}")
            lines.append("")
    lines.append("## 注意")
    lines.append("此报告是启发式识别结果。进入训练前必须确认 `unique_id`、`ds`、`y` 映射和未来信息泄漏风险。")
    lines.append("对于 graph-array 数据，必须明确数组下标与业务日期的对应关系，并将原始数组只读地转换为派生 long-format 面板。")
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
