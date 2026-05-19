#!/usr/bin/env python3
"""Validate SKU forecast output and metrics artifacts.

The validator checks the business-facing forecast contract and common metric
fields. It does not judge model quality; it flags missing columns, invalid
values, and incomplete evidence for delivery.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REQUIRED_FORECAST_COLUMNS = ["unique_id", "forecast_date", "yhat_raw", "yhat", "model_version", "feature_version", "run_time"]
RECOMMENDED_METRICS = ["wape", "mae", "rmse", "smape", "bias"]


def import_pandas():
    try:
        import pandas as pd  # type: ignore
        return pd
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("pandas is required to validate forecast outputs") from exc


def load_json(path: str | None) -> Any:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def read_table(path: Path):
    pd = import_pandas()
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    if suffix == ".json":
        return pd.read_json(path)
    if suffix == ".jsonl":
        return pd.read_json(path, lines=True)
    raise ValueError(f"unsupported forecast file type: {suffix}")


def find_metrics_dict(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        return {}
    if isinstance(obj.get("metrics"), dict):
        return obj["metrics"]
    if isinstance(obj.get("overall"), dict):
        return obj["overall"]
    return obj


def validate_forecast(path: str | None) -> dict[str, Any]:
    result: dict[str, Any] = {"provided": bool(path), "status": "not_provided", "errors": [], "warnings": []}
    if not path:
        return result
    p = Path(path)
    if not p.exists():
        result.update({"status": "missing"})
        result["errors"].append(f"forecast file not found: {path}")
        return result
    try:
        df = read_table(p)
    except Exception as exc:
        result.update({"status": "read_error"})
        result["errors"].append(str(exc))
        return result
    result.update({"status": "checked", "rows": int(len(df)), "columns": [str(c) for c in df.columns]})
    missing = [c for c in REQUIRED_FORECAST_COLUMNS if c not in df.columns]
    if missing:
        result["errors"].append("missing required columns: " + ", ".join(missing))
    if len(df) == 0:
        result["errors"].append("forecast file has zero rows")
    if "unique_id" in df.columns and df["unique_id"].isna().any():
        result["errors"].append("unique_id contains missing values")
    if "forecast_date" in df.columns:
        pd = import_pandas()
        parsed = pd.to_datetime(df["forecast_date"], errors="coerce")
        if parsed.isna().any():
            result["errors"].append("forecast_date contains unparsable values")
    if "yhat" in df.columns:
        numeric = import_pandas().to_numeric(df["yhat"], errors="coerce")
        if numeric.isna().any():
            result["errors"].append("yhat contains non-numeric values")
        if (numeric.dropna() < 0).any():
            result["errors"].append("yhat contains negative values")
        if len(numeric.dropna()) and not (numeric.dropna() == numeric.dropna().round()).all():
            result["warnings"].append("yhat is not integer-like; business output usually requires round(max(yhat_raw, 0))")
    if "yhat_raw" in df.columns:
        raw = import_pandas().to_numeric(df["yhat_raw"], errors="coerce")
        if raw.isna().any():
            result["warnings"].append("yhat_raw contains non-numeric or missing values")
    result["passed"] = not result["errors"]
    return result


def validate_metrics(path: str | None) -> dict[str, Any]:
    result: dict[str, Any] = {"provided": bool(path), "status": "not_provided", "errors": [], "warnings": []}
    if not path:
        return result
    p = Path(path)
    if not p.exists():
        result.update({"status": "missing"})
        result["errors"].append(f"metrics file not found: {path}")
        return result
    try:
        obj = load_json(path)
    except Exception as exc:
        result.update({"status": "read_error"})
        result["errors"].append(str(exc))
        return result
    metrics = find_metrics_dict(obj)
    result.update({"status": "checked", "metric_keys": sorted([str(k) for k in metrics.keys()])})
    missing = [m for m in RECOMMENDED_METRICS if m not in metrics]
    if missing:
        result["warnings"].append("recommended metrics missing: " + ", ".join(missing))
    for m in RECOMMENDED_METRICS:
        if m in metrics:
            try:
                float(metrics[m])
            except Exception:
                result["errors"].append(f"metric {m} is not numeric")
    result["passed"] = not result["errors"]
    return result


def to_markdown(result: dict[str, Any]) -> str:
    lines = [
        "# 预测输出校验报告",
        "",
        f"- 生成时间：`{result['generated_at']}`",
        f"- 总体结论：`{'通过' if result['passed'] else '未通过'}`",
        "",
        "## Forecast 文件",
    ]
    f = result["forecast"]
    lines.append(f"- 状态：`{f.get('status')}`")
    if "rows" in f:
        lines.append(f"- 行数：{f['rows']}")
    if f.get("columns"):
        lines.append("- 字段：" + ", ".join(f["columns"]))
    if f.get("errors"):
        lines.append("- 错误：")
        for e in f["errors"]:
            lines.append(f"  - {e}")
    if f.get("warnings"):
        lines.append("- 警告：")
        for w in f["warnings"]:
            lines.append(f"  - {w}")
    lines.extend(["", "## Metrics 文件"])
    m = result["metrics"]
    lines.append(f"- 状态：`{m.get('status')}`")
    if m.get("metric_keys"):
        lines.append("- 指标字段：" + ", ".join(m["metric_keys"]))
    if m.get("errors"):
        lines.append("- 错误：")
        for e in m["errors"]:
            lines.append(f"  - {e}")
    if m.get("warnings"):
        lines.append("- 警告：")
        for w in m["warnings"]:
            lines.append(f"  - {w}")
    lines.extend([
        "",
        "## 交付提醒",
        "",
        "- 通过此校验只代表输出格式和基础数值有效，不代表模型质量达标。",
        "- 最终交付仍需结合时间切分验证、baseline 对比、分层误差和泄漏检查。",
    ])
    return "\n".join(lines)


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


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate SKU forecast output and metrics artifacts.")
    parser.add_argument("--forecast", default=None, help="Forecast file path: csv/parquet/xlsx/json/jsonl")
    parser.add_argument("--metrics", default=None, help="Metrics JSON path")
    parser.add_argument("--json-out", default=None, help="Path to write validation JSON")
    parser.add_argument("--md-out", default=None, help="Path to write validation Markdown")
    args = parser.parse_args()

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "forecast": validate_forecast(args.forecast),
        "metrics": validate_metrics(args.metrics),
    }
    result["passed"] = bool(result["forecast"].get("passed", True) and result["metrics"].get("passed", True))
    write_json(args.json_out, result)
    md = to_markdown(result)
    write_text(args.md_out, md)
    if not args.json_out and not args.md_out:
        print(md)


if __name__ == "__main__":
    main()
