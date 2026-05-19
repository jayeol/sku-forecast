#!/usr/bin/env python3
"""Generate a first-pass Markdown audit report from project/profile/schema JSON."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def load_json(path: str | None) -> dict[str, Any] | None:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(path)
    return json.loads(p.read_text(encoding="utf-8"))


def best_candidate(file_result: dict[str, Any], key: str) -> dict[str, Any] | None:
    candidates = file_result.get(key) or []
    return candidates[0] if candidates else None


def generate(project: dict[str, Any] | None, profile: dict[str, Any] | None, schema: dict[str, Any] | None) -> str:
    lines = []
    lines.append("# v0 数据审计与建模可行性报告")
    lines.append("")
    lines.append(f"- 生成时间：`{datetime.now(timezone.utc).isoformat()}`")
    lines.append("- 目标：判断电商 SKU D+1 销量预测是否可以进入建模。")
    lines.append("")

    lines.append("## 1. 项目结构结论")
    if project:
        s = project.get("summary", {})
        lines.append(f"- 项目目录：`{project.get('root')}`")
        lines.append(f"- 文件数量：{s.get('file_count_scanned')}")
        lines.append(f"- 重要目录：{', '.join(s.get('important_dirs') or []) or '未发现'}")
        lines.append(f"- 阶段线索：{', '.join(s.get('stage_hints') or []) or '未发现'}")
        if project.get("data_files"):
            lines.append("- 发现数据文件：")
            for f in project["data_files"][:20]:
                lines.append(f"  - `{f.get('path')}` ({f.get('size')})")
    else:
        lines.append("- 未提供项目结构扫描结果。")
    lines.append("")

    lines.append("## 2. 数据文件画像")
    if profile:
        ok_files = [f for f in profile.get("files", []) if f.get("status") == "ok"]
        error_files = [f for f in profile.get("files", []) if f.get("status") != "ok"]
        lines.append(f"- 成功读取文件数：{len(ok_files)}")
        lines.append(f"- 读取失败文件数：{len(error_files)}")
        for f in ok_files[:10]:
            lines.append(f"- `{f.get('relative_path') or f.get('path')}`：{f.get('rows')} 行，{f.get('columns')} 列")
    else:
        lines.append("- 未提供数据画像结果。")
    lines.append("")

    lines.append("## 3. Schema 识别结果")
    has_core = False
    if schema:
        for f in schema.get("files", []):
            if f.get("status") != "ok":
                continue
            lines.append(f"### `{f.get('path')}`")
            lines.append(f"- Schema 状态：`{f.get('schema_status')}`")
            uid = best_candidate(f, "candidate_unique_id")
            ds = best_candidate(f, "candidate_ds")
            y = best_candidate(f, "candidate_y")
            wide_count = f.get("wide_date_column_count", 0)
            lines.append(f"- 最可能 unique_id：`{uid.get('field') if uid else '待确认'}`，置信度：{uid.get('confidence') if uid else 'NA'}")
            lines.append(f"- 最可能 ds：`{ds.get('field') if ds else '待确认'}`，置信度：{ds.get('confidence') if ds else 'NA'}")
            lines.append(f"- 最可能 y：`{y.get('field') if y else '待确认'}`，置信度：{y.get('confidence') if y else 'NA'}")
            lines.append(f"- 宽表日期列数量：{wide_count}")
            if uid and y and (ds or wide_count >= 2):
                has_core = True
    else:
        lines.append("- 未提供 schema 识别结果。")
    lines.append("")

    lines.append("## 4. 建模可行性初判")
    if has_core:
        lines.append("- 状态：`有条件建模`")
        lines.append("- 原因：已发现核心字段候选或宽表日期列，但进入训练前仍需人工确认字段映射、时间跨度、历史长度、泄漏风险和验证窗口。")
    else:
        lines.append("- 状态：`暂不可建模`")
        lines.append("- 原因：尚未可靠确认 `unique_id`、`ds`、`y` 或宽表转换规则。")
    lines.append("")

    lines.append("## 5. 下一步")
    if has_core:
        lines.append("1. 确认 `configs/data_schema.yaml` 中的字段映射。")
        lines.append("2. 检查原始数据只读和训练期宽表转长表规则。")
        lines.append("3. 设定 D+1 时间序列验证窗口。")
        lines.append("4. 建立 baseline。")
        lines.append("5. 进入 MLForecast + CatBoost 主流程。")
    else:
        lines.append("1. 补充或确认 SKU 字段、日期字段和销量字段。")
        lines.append("2. 如果是宽表，提供日期列和销量指标列命名规则。")
        lines.append("3. 重新运行 schema 识别。")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a first-pass SKU forecasting data audit report.")
    parser.add_argument("--project-json", default=None)
    parser.add_argument("--profile-json", default=None)
    parser.add_argument("--schema-json", default=None)
    parser.add_argument("--md-out", required=True)
    args = parser.parse_args()

    text = generate(load_json(args.project_json), load_json(args.profile_json), load_json(args.schema_json))
    out = Path(args.md_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
