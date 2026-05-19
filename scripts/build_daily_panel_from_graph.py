#!/usr/bin/env python3
"""Convert WB-style monthly graph-array data into a daily long-format panel.

Example:
  python scripts/build_daily_panel_from_graph.py raw.parquet \
    --id-col id --month-col month --target-graph-col sales_graph \
    --out data/processed/daily_panel.parquet \
    --manifest outputs/audit/data_snapshot_manifest.json

The script writes derived outputs only and never modifies the source file.
"""
from __future__ import annotations

import argparse
import calendar
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SAFE_STATIC_NAME_ALLOWLIST = {
    "id", "itemid", "sku", "sku_id", "product_id", "goods_id", "name", "sku_name", "product_name",
    "brand", "seller", "shop", "store", "category", "category_id", "subject", "subject_id",
    "color", "size", "gender", "season", "barcode", "vendor", "supplier",
    "sku_first_date", "first_sale_date", "launch_date", "days_in_site", "days_since_launch",
}

LEAKY_GRAPH_FEATURE_PATTERNS = (
    "revenue", "gmv", "amount", "turnover", "sales_amount", "sale_amount",
    "sales_graph", "sale_graph", "orders_graph", "order_graph", "销售额", "金额", "收入",
)


def is_leaky_graph_feature_name(col: str) -> bool:
    lower = str(col).lower()
    return any(p in lower for p in LEAKY_GRAPH_FEATURE_PATTERNS)


def import_pandas():
    try:
        import pandas as pd  # type: ignore
        return pd
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("pandas is required to build a daily panel") from exc


def read_df(path: Path):
    pd = import_pandas()
    suffix = path.suffix.lower()
    if suffix == ".parquet":
        return pd.read_parquet(path)
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix == ".tsv":
        return pd.read_csv(path, sep="\t")
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    if suffix == ".json":
        return pd.read_json(path)
    if suffix == ".jsonl":
        return pd.read_json(path, lines=True)
    if suffix == ".feather":
        return pd.read_feather(path)
    if suffix == ".pkl":
        return pd.read_pickle(path)
    raise ValueError(f"unsupported file type: {suffix}")


def write_df(df, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()
    if suffix == ".parquet":
        df.to_parquet(path, index=False)
    elif suffix == ".csv":
        df.to_csv(path, index=False)
    else:
        raise ValueError("output must end with .parquet or .csv")


def is_missing(value: Any) -> bool:
    try:
        if value is None:
            return True
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return True
        return False
    except Exception:
        return False


def to_sequence(value: Any) -> list[Any]:
    if value is None:
        return []
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, tuple):
        value = list(value)
    if isinstance(value, list):
        return value
    return []


def is_sequence_like(value: Any) -> bool:
    if value is None or isinstance(value, (str, bytes, bytearray, dict)):
        return False
    return isinstance(value, (list, tuple)) or (hasattr(value, "shape") and hasattr(value, "tolist"))


def column_has_sequence_values(series) -> bool:
    try:
        sample = series.dropna().head(50).tolist()
    except Exception:
        sample = series.head(50).tolist()
    return any(is_sequence_like(v) for v in sample)


def coerce_month(value: Any):
    pd = import_pandas()
    ts = pd.to_datetime(value, errors="coerce")
    if pd.isna(ts):
        raise ValueError(f"cannot parse month value: {value!r}")
    return pd.Timestamp(year=int(ts.year), month=int(ts.month), day=1)


def month_days(ts) -> int:
    return int(calendar.monthrange(int(ts.year), int(ts.month))[1])


def infer_static_columns(df, id_col: str, month_col: str, target_graph_col: str, graph_feature_cols: list[str], days_col: str | None) -> list[str]:
    """Infer a conservative static feature set.

    Default behavior intentionally keeps only low-risk identity/product descriptor
    fields. It must not carry all scalar columns forward because many WB export
    scalar fields are target-window aggregates, ranks, balances, comments, ratings,
    or current-state variables that are unsafe for forecast-time training.
    """
    excluded = {id_col, month_col, target_graph_col, *graph_feature_cols}
    if days_col:
        excluded.add(days_col)
    static_cols = []
    for c in df.columns:
        c_str = str(c)
        if c_str in excluded:
            continue
        if c_str.endswith("_graph") or column_has_sequence_values(df[c]):
            continue
        if c_str.lower() in SAFE_STATIC_NAME_ALLOWLIST:
            static_cols.append(c_str)
    return static_cols


def scalarize(value: Any) -> Any:
    if hasattr(value, "item"):
        try:
            value = value.item()
        except Exception:
            pass
    if is_missing(value):
        return None
    return value


def build_panel(
    df,
    id_col: str,
    month_col: str,
    target_graph_col: str,
    graph_feature_cols: list[str],
    static_cols: list[str],
    days_col: str | None,
    keep_missing_target: bool,
):
    pd = import_pandas()
    records: list[dict[str, Any]] = []
    source_rows = len(df)
    skipped_empty_target = 0
    skipped_bad_month = 0
    skipped_missing_target_cells = 0
    truncated_or_padded = 0
    for _, row in df.iterrows():
        try:
            month_start = coerce_month(row[month_col])
        except Exception:
            skipped_bad_month += 1
            continue
        target_values = to_sequence(row[target_graph_col])
        if not target_values:
            skipped_empty_target += 1
            continue
        expected_days = None
        if days_col and days_col in row.index and not is_missing(row[days_col]):
            try:
                expected_days = int(row[days_col])
            except Exception:
                expected_days = None
        if expected_days is None:
            expected_days = month_days(month_start)
        n = min(len(target_values), expected_days)
        if len(target_values) != expected_days:
            truncated_or_padded += 1
        feature_values = {c: to_sequence(row[c]) for c in graph_feature_cols if c in row.index}
        for day_idx in range(n):
            y = scalarize(target_values[day_idx])
            if y is None and not keep_missing_target:
                skipped_missing_target_cells += 1
                continue
            rec = {
                "unique_id": str(scalarize(row[id_col])),
                "ds": month_start + pd.Timedelta(days=day_idx),
                "y": y,
                "source_month": str(row[month_col]),
                "source_day_index": day_idx,
            }
            for c in static_cols:
                rec[c] = scalarize(row[c]) if c in row.index else None
            for c, values in feature_values.items():
                out_name = c[:-6] if c.endswith("_graph") else c
                rec[out_name] = scalarize(values[day_idx]) if day_idx < len(values) else None
            records.append(rec)
    expected_columns = ["unique_id", "ds", "y", "source_month", "source_day_index", *static_cols, *[(c[:-6] if c.endswith("_graph") else c) for c in graph_feature_cols]]
    # Preserve the output schema even when all target values are missing and are dropped.
    panel = pd.DataFrame.from_records(records, columns=list(dict.fromkeys(expected_columns)))
    if not panel.empty:
        panel["ds"] = pd.to_datetime(panel["ds"])
        if "y" in panel.columns:
            panel["y"] = pd.to_numeric(panel["y"], errors="coerce")
        panel = panel.sort_values(["unique_id", "ds"]).reset_index(drop=True)
    stats = {
        "source_rows": int(source_rows),
        "output_rows": int(len(panel)),
        "unique_id_count": int(panel["unique_id"].nunique()) if not panel.empty else 0,
        "date_min": None if panel.empty else str(panel["ds"].min().date()),
        "date_max": None if panel.empty else str(panel["ds"].max().date()),
        "target_missing_rows": int(panel["y"].isna().sum()) if not panel.empty and "y" in panel else 0,
        "target_negative_rows": int((panel["y"].dropna() < 0).sum()) if not panel.empty and "y" in panel else 0,
        "skipped_empty_target_rows": int(skipped_empty_target),
        "skipped_bad_month_rows": int(skipped_bad_month),
        "skipped_missing_target_cells": int(skipped_missing_target_cells),
        "source_rows_with_length_mismatch": int(truncated_or_padded),
    }
    return panel, stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Build daily unique_id/ds/y panel from monthly graph-array data.")
    parser.add_argument("input", help="Source data file")
    parser.add_argument("--id-col", default="id")
    parser.add_argument("--month-col", default="month")
    parser.add_argument("--target-graph-col", default="sales_graph")
    parser.add_argument("--graph-feature-cols", nargs="*", default=None, help="Dynamic graph columns to explode as daily features. Defaults to none; declare forecast-time safe columns explicitly.")
    parser.add_argument("--static-cols", nargs="*", default=None, help="Static columns to preserve. Defaults to a conservative safe whitelist when present.")
    parser.add_argument("--days-col", default="days_in_month")
    parser.add_argument("--keep-missing-target", action="store_true")
    parser.add_argument("--allow-empty-output", action="store_true", help="Write an empty panel instead of failing when all target cells are missing")
    parser.add_argument("--allow-leaky-graph-features", action="store_true", help="Allow target-derived graph features such as revenue_graph only after documented approval")
    parser.add_argument("--out", required=True, help="Derived panel path, .parquet or .csv")
    parser.add_argument("--manifest", default=None, help="Optional JSON lineage manifest path")
    args = parser.parse_args()

    source = Path(args.input).resolve()
    df = read_df(source)
    missing = [c for c in [args.id_col, args.month_col, args.target_graph_col] if c not in df.columns]
    if missing:
        raise ValueError(f"missing required columns: {missing}")
    # Dynamic graph arrays are not forecast-time safe by default. The caller must
    # explicitly declare allowed graph features after reviewing availability.
    graph_feature_cols = args.graph_feature_cols if args.graph_feature_cols is not None else []
    dangerous_graphs = [c for c in graph_feature_cols if is_leaky_graph_feature_name(c)]
    if dangerous_graphs and not args.allow_leaky_graph_features:
        raise ValueError(
            "refusing target-derived or leakage-prone graph features by default: "
            f"{dangerous_graphs}. Remove them or pass --allow-leaky-graph-features only after documented approval."
        )
    days_col = args.days_col if args.days_col in df.columns else None
    if args.static_cols is not None:
        static_cols = args.static_cols
    else:
        safe_static_priority = [
            "itemid", "item_id", "sku", "sku_id", "nm_id", "subject_id", "category", "category_name",
            "brand", "brand_name", "seller", "seller_name", "supplier", "color", "size",
            "name", "title", "sku_first_date", "days_in_site", "days_on_site", "month"
        ]
        inferred = infer_static_columns(df, args.id_col, args.month_col, args.target_graph_col, graph_feature_cols, days_col)
        static_cols = [c for c in safe_static_priority if c in inferred and c not in {args.id_col, args.month_col}]
    panel, stats = build_panel(
        df=df,
        id_col=args.id_col,
        month_col=args.month_col,
        target_graph_col=args.target_graph_col,
        graph_feature_cols=graph_feature_cols,
        static_cols=static_cols,
        days_col=days_col,
        keep_missing_target=args.keep_missing_target,
    )
    if panel.empty and not args.allow_empty_output:
        raise ValueError(
            "derived daily panel has 0 rows; target graph may be empty or fully missing. "
            f"stats={json.dumps(stats, ensure_ascii=False)}"
        )
    out = Path(args.out).resolve()
    write_df(panel, out)
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_file": str(source),
        "source_size_bytes": source.stat().st_size,
        "derived_output": str(out),
        "conversion_rule": {
            "layout": "graph_array_monthly_panel",
            "unique_id": args.id_col,
            "month": args.month_col,
            "target_graph": args.target_graph_col,
            "graph_feature_cols": graph_feature_cols,
            "static_cols": static_cols,
            "feature_availability_default": "same-day graph features are unknown_availability unless shifted or confirmed future_known",
            "blocked_by_default_graph_features": list(LEAKY_GRAPH_FEATURE_PATTERNS),
            "ds": "first_day(month) + zero_based_day_index",
            "y": "target_graph[zero_based_day_index]",
            "missing_target_policy": "keep" if args.keep_missing_target else "drop rows with missing y",
        },
        "stats": stats,
    }
    if args.manifest:
        m = Path(args.manifest).resolve()
        m.parent.mkdir(parents=True, exist_ok=True)
        m.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
