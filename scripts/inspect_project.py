#!/usr/bin/env python3
"""Inventory an ecommerce forecasting project directory.

This script is intentionally lightweight. It does not modify files. It scans a
project tree, summarizes important directories/files, and writes JSON plus an
optional Markdown report.
"""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

IMPORTANT_NAMES = {
    "README", "README.md", "AGENTS.md", "pyproject.toml", "requirements.txt",
    "environment.yml", "setup.py", "Makefile", "Dockerfile",
}
IMPORTANT_DIRS = {
    "data", "raw", "processed", "src", "scripts", "notebooks", "configs",
    "docs", "reports", "outputs", "models", "logs",
}
DATA_SUFFIXES = {".csv", ".xlsx", ".xls", ".parquet", ".json", ".jsonl", ".feather", ".pkl", ".tsv", ".txt"}
CODE_SUFFIXES = {".py", ".sql", ".ipynb", ".yaml", ".yml", ".toml", ".json"}
DOC_SUFFIXES = {".md", ".html", ".pdf", ".docx", ".txt"}


def human_size(n: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(n)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def should_skip(path: Path) -> bool:
    skip_names = {".git", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", "node_modules"}
    return any(part in skip_names for part in path.parts)


def scan_project(root: Path, max_files: int = 5000) -> dict[str, Any]:
    root = root.resolve()
    files: list[dict[str, Any]] = []
    dirs = set()
    suffix_counts: Counter[str] = Counter()
    top_level: Counter[str] = Counter()
    important_files: list[str] = []
    data_files: list[dict[str, Any]] = []
    code_files: list[str] = []
    doc_files: list[str] = []
    total_size = 0
    truncated = False

    for current, dirnames, filenames in os.walk(root):
        cur = Path(current)
        dirnames[:] = [d for d in dirnames if not should_skip(cur / d)]
        if should_skip(cur):
            continue
        rel_dir = cur.relative_to(root) if cur != root else Path(".")
        if rel_dir != Path("."):
            dirs.add(str(rel_dir))
            top_level[str(rel_dir.parts[0])] += 1

        for name in filenames:
            path = cur / name
            if should_skip(path):
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            rel = path.relative_to(root)
            suffix = path.suffix.lower()
            suffix_counts[suffix or "[no suffix]"] += 1
            total_size += stat.st_size
            record = {
                "path": str(rel),
                "suffix": suffix,
                "size_bytes": stat.st_size,
                "size": human_size(stat.st_size),
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            }
            if len(files) < max_files:
                files.append(record)
            else:
                truncated = True
            if name in IMPORTANT_NAMES or name.upper() in IMPORTANT_NAMES:
                important_files.append(str(rel))
            if suffix in DATA_SUFFIXES:
                data_files.append(record)
            if suffix in CODE_SUFFIXES:
                code_files.append(str(rel))
            if suffix in DOC_SUFFIXES:
                doc_files.append(str(rel))

    existing_important_dirs = sorted({d.split(os.sep)[0] for d in dirs if d.split(os.sep)[0] in IMPORTANT_DIRS})
    stage_hints = []
    dir_names = {p.replace("\\", "/") for p in dirs}
    file_names = {f["path"].replace("\\", "/") for f in files}
    if any(p.startswith("data/raw") or p == "data" for p in dir_names) or data_files:
        stage_hints.append("data_available")
    if any("data_schema" in p or "schema" in p for p in file_names):
        stage_hints.append("schema_mapping_present")
    if any(p.startswith("docs/iterations") for p in dir_names):
        stage_hints.append("iteration_docs_present")
    if any("train" in p.lower() for p in file_names):
        stage_hints.append("training_code_present")
    if any("predict" in p.lower() or "forecast" in p.lower() for p in file_names):
        stage_hints.append("prediction_code_present")
    if any(p.startswith("reports") for p in dir_names):
        stage_hints.append("reports_present")

    return {
        "root": str(root),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "file_count_scanned": sum(suffix_counts.values()),
            "file_list_truncated": truncated,
            "directory_count": len(dirs),
            "total_size_bytes": total_size,
            "total_size": human_size(total_size),
            "suffix_counts": dict(suffix_counts.most_common()),
            "important_dirs": existing_important_dirs,
            "stage_hints": stage_hints,
        },
        "important_files": sorted(important_files),
        "data_files": data_files,
        "code_files_sample": sorted(code_files)[:200],
        "doc_files_sample": sorted(doc_files)[:200],
        "files_sample": files,
    }


def to_markdown(result: dict[str, Any]) -> str:
    lines = []
    lines.append("# 项目结构扫描报告")
    lines.append("")
    lines.append(f"- 项目目录：`{result['root']}`")
    lines.append(f"- 生成时间：`{result['generated_at']}`")
    s = result["summary"]
    lines.append(f"- 文件数量：{s['file_count_scanned']}")
    lines.append(f"- 目录数量：{s['directory_count']}")
    lines.append(f"- 总大小：{s['total_size']}")
    lines.append("")
    lines.append("## 阶段线索")
    if s["stage_hints"]:
        for hint in s["stage_hints"]:
            lines.append(f"- {hint}")
    else:
        lines.append("- 未发现明确阶段线索。")
    lines.append("")
    lines.append("## 重要目录")
    if s["important_dirs"]:
        for d in s["important_dirs"]:
            lines.append(f"- `{d}/`")
    else:
        lines.append("- 未发现常见工程目录。")
    lines.append("")
    lines.append("## 重要文件")
    if result["important_files"]:
        for p in result["important_files"]:
            lines.append(f"- `{p}`")
    else:
        lines.append("- 未发现 README、AGENTS、依赖或构建文件。")
    lines.append("")
    lines.append("## 数据文件")
    if result["data_files"]:
        for f in result["data_files"][:200]:
            lines.append(f"- `{f['path']}` ({f['size']})")
    else:
        lines.append("- 未发现常见数据文件。")
    lines.append("")
    lines.append("## 文件类型统计")
    for suffix, count in s["suffix_counts"].items():
        lines.append(f"- `{suffix}`: {count}")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Scan a project directory for SKU forecasting readiness.")
    parser.add_argument("project_dir", help="Project directory to scan")
    parser.add_argument("--json-out", default=None, help="Path to write JSON output")
    parser.add_argument("--md-out", default=None, help="Path to write Markdown output")
    parser.add_argument("--max-files", type=int, default=5000, help="Maximum file records to store in JSON sample")
    args = parser.parse_args()

    result = scan_project(Path(args.project_dir), max_files=args.max_files)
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
