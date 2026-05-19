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



def find_profile_for_path(profile: dict[str, Any] | None, path: str | None) -> dict[str, Any] | None:
    if not profile or not path:
        return None
    target = str(path)
    target_name = Path(target).name
    for f in profile.get("files", []) or []:
        if f.get("status") != "ok":
            continue
        p = str(f.get("path") or f.get("relative_path") or "")
        if p == target or Path(p).name == target_name:
            return f
    return None


def profile_column(file_profile: dict[str, Any] | None, name: str) -> dict[str, Any] | None:
    if not file_profile:
        return None
    for c in file_profile.get("column_profiles", []) or []:
        if str(c.get("name")) == str(name):
            return c
    return None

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
    hard_blockers: list[str] = []
    conditional_notes: list[str] = []
    if schema:
        for f in schema.get("files", []):
            if f.get("status") != "ok":
                continue
            lines.append(f"### `{f.get('path')}`")
            schema_status = f.get('schema_status')
            lines.append(f"- Schema 状态：`{schema_status}`")
            lines.append(f"- 建模门禁提示：{f.get('modeling_gate_hint') or 'NA'}")
            uid = best_candidate(f, "candidate_unique_id")
            ds = best_candidate(f, "candidate_ds")
            y = best_candidate(f, "candidate_y")
            wide_count = f.get("wide_date_column_count", 0)
            graph = f.get("graph_array_schema") or {}
            graph_target = graph.get("target_graph_column") or {}
            graph_profile = graph_target.get("graph_profile") or {}
            graph_non_missing = float(graph_profile.get("non_missing_value_rate_inside_sequence") or 0.0)
            sales_like_empty_graphs = []
            for gc in graph.get("graph_columns") or []:
                name = str(gc.get("field") or "").lower()
                if "sale" in name or "销量" in name or "销售" in name:
                    gp = gc.get("graph_profile") or {}
                    if float(gp.get("non_missing_value_rate_inside_sequence") or 0.0) <= 0.0:
                        sales_like_empty_graphs.append(gc.get("field"))
            lines.append(f"- 最可能 unique_id：`{uid.get('field') if uid else '待确认'}`，置信度：{uid.get('confidence') if uid else 'NA'}")
            lines.append(f"- 最可能 ds：`{ds.get('field') if ds else '待确认'}`，置信度：{ds.get('confidence') if ds else 'NA'}")
            lines.append(f"- 最可能 y：`{y.get('field') if y else '待确认'}`，置信度：{y.get('confidence') if y else 'NA'}")
            lines.append(f"- 宽表日期列数量：{wide_count}")
            if graph.get("detected"):
                rec = graph.get("recommended_conversion") or {}
                lines.append(f"- Graph-array 推荐转换：unique_id=`{rec.get('unique_id') or '待确认'}`，month=`{rec.get('month') or '待确认'}`，target_graph=`{rec.get('target_graph') or '待确认'}`")
                lines.append(f"- target_graph 内部非缺失数值率：{graph_non_missing:.1%}")
                f_profile = find_profile_for_path(profile, f.get('path'))
                target_profile = profile_column(f_profile, rec.get('target_graph') or graph_target.get('field'))
                seq = (target_profile or {}).get('sequence_profile') or {}
                median_len = seq.get('median_sequence_len') or graph_profile.get('median_length')
                zero_rate = seq.get('zero_rate_inside_sequence_sample')
                rows = (f_profile or {}).get('rows')
                if rows and median_len:
                    conditional_notes.append(f"`{f.get('path')}` graph-array 可展开约 {int(rows) * int(median_len)} 个日级观测；真实输出以转换 manifest 为准。")
                if median_len and int(median_len) <= 45:
                    conditional_notes.append(f"`{f.get('path')}` 仅检测到约 {median_len} 天序列长度，适合先做 D+1 baseline/短滞后验证，不宜直接声称长期季节性效果。")
                if zero_rate is not None and float(zero_rate) >= 0.5:
                    conditional_notes.append(f"`{f.get('path')}` 目标零值比例约 {float(zero_rate):.1%}，必须做长尾/间歇需求分段指标。")
                if rec.get('unique_id') == 'id':
                    conditional_notes.append("graph-array 默认推荐 `unique_id=id`；`itemid` 可作为商品父级/静态特征，若要按 itemid 建模必须先定义聚合规则。")
                conditional_notes.append("动态 graph 特征默认不得直接用同日值；`revenue_graph` 禁止作为特征，price/stock/queries 必须 shift(1) 或确认预测日前已知。")
                if schema_status == "graph_array_target_empty" or sales_like_empty_graphs or (graph_target and graph_non_missing <= 0.0):
                    fields = ", ".join(str(x) for x in sales_like_empty_graphs) or str(graph_target.get("field") or "target_graph")
                    hard_blockers.append(f"`{f.get('path')}` 的销量 graph 候选 `{fields}` 内部全为空，不能训练。")
            y_conf = float((y or {}).get("confidence") or 0.0)
            uid_conf = float((uid or {}).get("confidence") or 0.0)
            ds_conf = float((ds or {}).get("confidence") or 0.0)
            graph_ready = bool(graph.get("recommended_conversion", {}).get("target_graph") and graph_non_missing > 0.0)
            scalar_or_wide_ready = bool(uid and uid_conf >= 0.45 and y and y_conf >= 0.45 and ((ds and ds_conf >= 0.45) or wide_count >= 2))
            if graph_ready or scalar_or_wide_ready:
                has_core = True
                conditional_notes.append(f"`{f.get('path')}` 已发现可继续确认的核心字段候选。")
    else:
        lines.append("- 未提供 schema 识别结果。")
    lines.append("")

    lines.append("## 4. 建模可行性初判")
    if hard_blockers:
        lines.append("- 状态：`暂不可建模`")
        lines.append("- 原因：存在 P0 数据门禁阻断。")
        for b in hard_blockers:
            lines.append(f"  - {b}")
    elif has_core:
        lines.append("- 状态：`有条件建模`")
        lines.append("- 原因：已发现核心字段候选或可转换的时间序列结构，但进入训练前仍需人工确认字段映射、时间跨度、历史长度、泄漏风险和验证窗口。")
        for n in conditional_notes[:5]:
            lines.append(f"  - {n}")
    else:
        lines.append("- 状态：`暂不可建模`")
        lines.append("- 原因：尚未可靠确认 `unique_id`、`ds`、`y`、宽表转换规则，或 target 内部有效观测不足。")
    lines.append("")

    lines.append("## 5. 下一步")
    if hard_blockers:
        lines.append("1. 先修复 P0 数据门禁问题，不要启动训练。")
        lines.append("2. 找到真实非空销量数量字段或修复 graph-array 目标列。")
        lines.append("3. 重新运行 schema 识别和审计报告。")
    elif has_core:
        lines.append("1. 确认 `configs/data_schema.yaml` 中的字段映射。")
        lines.append("2. 检查原始数据只读和训练期宽表转长表规则。")
        lines.append("3. 设定 D+1 时间序列验证窗口。")
        lines.append("4. 让 Codex 在现有项目内建立 baseline。")
        lines.append("5. 再按单一特征族进行 MLForecast + CatBoost 版本迭代。")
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
