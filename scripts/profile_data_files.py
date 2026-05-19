#!/usr/bin/env python3
"""Profile common ecommerce data files without modifying raw data."""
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


def import_pandas():
    try:
        import pandas as pd  # type: ignore
        return pd
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("pandas is required to profile data files") from exc


def safe_number(value: Any) -> Any:
    try:
        if value is None:
            return None
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        if hasattr(value, "item"):
            value = value.item()
        if isinstance(value, (datetime,)):
            return value.isoformat()
        return value
    except Exception:
        return str(value)


def find_data_files(root: Path) -> list[Path]:
    if root.is_file():
        return [root] if root.suffix.lower() in SUPPORTED_SUFFIXES else []
    files = []
    skip = {".git", ".venv", "venv", "__pycache__", "node_modules"}
    for current, dirnames, filenames in os.walk(root):
        cur = Path(current)
        dirnames[:] = [d for d in dirnames if d not in skip]
        for name in filenames:
            p = cur / name
            if p.suffix.lower() in SUPPORTED_SUFFIXES:
                files.append(p)
    return sorted(files)


def read_sample(path: Path, max_rows: int, sheet: str | None = None):
    pd = import_pandas()
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path, nrows=max_rows)
    if suffix == ".tsv":
        return pd.read_csv(path, sep="\t", nrows=max_rows)
    if suffix == ".txt":
        # Try comma first, then tab.
        try:
            return pd.read_csv(path, nrows=max_rows)
        except Exception:
            return pd.read_csv(path, sep="\t", nrows=max_rows)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path, sheet_name=sheet or 0, nrows=max_rows)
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


def get_shape(path: Path, sample_df, sheet: str | None = None) -> tuple[int | None, int | None]:
    pd = import_pandas()
    suffix = path.suffix.lower()
    try:
        if suffix in {".parquet", ".feather", ".pkl", ".json"}:
            df = read_sample(path, 10_000_000, sheet=sheet)
            return int(len(df)), int(len(df.columns))
        if suffix == ".jsonl":
            # Cheap line count.
            with path.open("rb") as fh:
                rows = sum(1 for _ in fh)
            return rows, int(len(sample_df.columns))
        if suffix in {".csv", ".tsv", ".txt"}:
            with path.open("rb") as fh:
                rows = max(sum(1 for _ in fh) - 1, 0)
            return rows, int(len(sample_df.columns))
        if suffix in {".xlsx", ".xls"}:
            df = pd.read_excel(path, sheet_name=sheet or 0)
            return int(len(df)), int(len(df.columns))
    except Exception:
        return None, int(len(sample_df.columns))
    return None, int(len(sample_df.columns))


def column_profile(df, max_examples: int = 5) -> list[dict[str, Any]]:
    pd = import_pandas()
    out = []
    for col in df.columns:
        s = df[col]
        non_null = s.dropna()
        examples = [safe_number(x) for x in non_null.head(max_examples).tolist()]
        missing_rate = float(s.isna().mean()) if len(s) else None
        numeric_rate = None
        negative_rate = None
        zero_rate = None
        date_parse_rate = None
        unique_count = None
        try:
            unique_count = int(s.nunique(dropna=True))
        except Exception:
            pass
        try:
            numeric = pd.to_numeric(s, errors="coerce")
            numeric_rate = float(numeric.notna().mean()) if len(s) else None
            if numeric.notna().any():
                negative_rate = float((numeric.dropna() < 0).mean())
                zero_rate = float((numeric.dropna() == 0).mean())
        except Exception:
            pass
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parsed = pd.to_datetime(s, errors="coerce")
            date_parse_rate = float(parsed.notna().mean()) if len(s) else None
        except Exception:
            pass
        out.append({
            "name": str(col),
            "dtype": str(s.dtype),
            "missing_rate": missing_rate,
            "unique_count_sample": unique_count,
            "numeric_rate_sample": numeric_rate,
            "negative_rate_sample": negative_rate,
            "zero_rate_sample": zero_rate,
            "date_parse_rate_sample": date_parse_rate,
            "examples": examples,
        })
    return out


def profile_file(path: Path, root: Path, max_rows: int) -> dict[str, Any]:
    try:
        df = read_sample(path, max_rows=max_rows)
        rows, cols = get_shape(path, df)
        return {
            "path": str(path.resolve()),
            "relative_path": str(path.resolve().relative_to(root.resolve())) if root.resolve() in path.resolve().parents or path.resolve() == root.resolve() else str(path),
            "suffix": path.suffix.lower(),
            "size_bytes": path.stat().st_size,
            "status": "ok",
            "rows": rows,
            "columns": cols,
            "sample_rows_profiled": int(len(df)),
            "column_profiles": column_profile(df),
        }
    except Exception as exc:
        return {
            "path": str(path.resolve()),
            "relative_path": str(path),
            "suffix": path.suffix.lower(),
            "size_bytes": path.stat().st_size if path.exists() else None,
            "status": "error",
            "error": str(exc),
        }


def to_markdown(result: dict[str, Any]) -> str:
    lines = ["# 数据文件画像报告", "", f"- 生成时间：`{result['generated_at']}`", f"- 扫描路径：`{result['root']}`", ""]
    for f in result["files"]:
        lines.append(f"## `{f.get('relative_path', f.get('path'))}`")
        if f["status"] != "ok":
            lines.append(f"- 状态：读取失败")
            lines.append(f"- 错误：`{f.get('error')}`")
            lines.append("")
            continue
        lines.append(f"- 格式：`{f['suffix']}`")
        lines.append(f"- 行数：{f.get('rows')}")
        lines.append(f"- 列数：{f.get('columns')}")
        lines.append("")
        lines.append("| 字段 | 类型 | 缺失率 | 唯一值 | 数值率 | 零值率 | 日期解析率 | 示例 |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---|")
        for c in f.get("column_profiles", []):
            ex = ", ".join([repr(x) for x in c.get("examples", [])])
            def pct(v):
                return "" if v is None else f"{v:.1%}"
            lines.append(
                f"| `{c['name']}` | `{c['dtype']}` | {pct(c.get('missing_rate'))} | {c.get('unique_count_sample') or ''} | {pct(c.get('numeric_rate_sample'))} | {pct(c.get('zero_rate_sample'))} | {pct(c.get('date_parse_rate_sample'))} | {ex} |"
            )
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Profile common data files for SKU forecasting.")
    parser.add_argument("path", help="File or directory to profile")
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--md-out", default=None)
    parser.add_argument("--max-rows", type=int, default=5000, help="Rows to sample per file")
    parser.add_argument("--max-files", type=int, default=100, help="Maximum number of files to profile")
    args = parser.parse_args()

    root = Path(args.path).resolve()
    files = find_data_files(root)[: args.max_files]
    result = {
        "root": str(root),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files_found": len(files),
        "files": [profile_file(p, root if root.is_dir() else root.parent, args.max_rows) for p in files],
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
