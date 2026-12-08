"""Recursive Dry-Run scanner for filenames, directory names, and document contents."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from engine.handlers import SUPPORTED_EXTENSIONS, process_document
from engine.protocol import (
    TaskConfig,
    emit_progress,
    emit_warning,
)
from engine.rules import ReplacementEngine, merge_counts

CLOAK_MAP_FILENAME = "cloak_map.json"


def _rel_posix(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _is_excluded(rel_posix: str, exclude_paths: set[str]) -> bool:
    if not exclude_paths:
        return False
    if rel_posix in exclude_paths:
        return True
    for ex in exclude_paths:
        if rel_posix.startswith(ex.rstrip("/") + "/"):
            return True
    return False


def _preview_name(
    name: str,
    is_dir: bool,
    engine: ReplacementEngine,
    config: TaskConfig,
    counter: int,
) -> tuple[str, dict[str, int]]:
    opts = config.options
    if is_dir:
        if not opts.rename_dirs:
            return name, {}
        if opts.anonymous_mode:
            return f"{opts.anonymous_dir_prefix}{counter:03d}", {"__anonymous__": 1}
        return engine.replace_text(name)

    if not opts.rename_files:
        return name, {}
    if opts.anonymous_mode:
        stem_path = Path(name)
        suffix = stem_path.suffix
        return f"{opts.anonymous_file_prefix}{counter:03d}{suffix}", {
            "__anonymous__": 1
        }
    return engine.replace_text(name)


def scan_directory(config: TaskConfig) -> dict[str, Any]:
    """Perform a non-destructive Dry-Run scan of config.source_dir."""
    source_dir = config.source_dir
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory does not exist: {source_dir}")

    engine = ReplacementEngine(config.rules)
    files: list[Path] = []
    dirs: list[Path] = []

    for dirpath, dirnames, filenames in os.walk(source_dir, topdown=True):
        dirnames.sort()
        filenames.sort()
        base = Path(dirpath)
        for d in dirnames:
            d_path = base / d
            rel = _rel_posix(d_path, source_dir)
            if not _is_excluded(rel, config.exclude_paths):
                dirs.append(d_path)
        for f in filenames:
            if f == CLOAK_MAP_FILENAME:
                continue
            f_path = base / f
            rel = _rel_posix(f_path, source_dir)
            if not _is_excluded(rel, config.exclude_paths):
                files.append(f_path)

    total_items = len(dirs) + len(files)
    processed = 0

    dir_previews: list[dict[str, Any]] = []
    file_previews: list[dict[str, Any]] = []
    total_rule_hits: dict[str, int] = {}
    warnings_summary: list[dict[str, Any]] = []

    # 1. Scan directory names
    for idx, d_path in enumerate(dirs, start=1):
        rel = _rel_posix(d_path, source_dir)
        new_name, name_hits = _preview_name(
            d_path.name, is_dir=True, engine=engine, config=config, counter=idx
        )
        if new_name != d_path.name:
            dir_previews.append(
                {
                    "path": rel,
                    "original_name": d_path.name,
                    "proposed_name": new_name,
                    "hits": name_hits,
                }
            )
            merge_counts(total_rule_hits, name_hits)

        processed += 1
        emit_progress("scan", processed, total_items, path=rel, message="扫描目录")

    # 2. Scan filenames and document contents
    for idx, f_path in enumerate(files, start=1):
        rel = _rel_posix(f_path, source_dir)
        new_name, name_hits = _preview_name(
            f_path.name, is_dir=False, engine=engine, config=config, counter=idx
        )

        content_hits: dict[str, int] = {}
        file_warnings: list[dict[str, Any]] = []
        ext = f_path.suffix.lower()
        supported = ext in SUPPORTED_EXTENSIONS

        if supported and config.options.replace_content:
            try:
                handler_res = process_document(
                    f_path, engine, config.options, dry_run=True
                )
                if handler_res is not None:
                    content_hits = handler_res.hits
                    file_warnings = handler_res.warnings
            except Exception as exc:
                warn = {
                    "code": "document_scan_error",
                    "message": f"扫描文档失败: {exc}",
                    "path": rel,
                }
                file_warnings.append(warn)

        for w in file_warnings:
            w_with_path = {"path": rel, **w}
            warnings_summary.append(w_with_path)
            emit_warning(
                code=w.get("code", "warning"),
                message=w.get("message", ""),
                path=rel,
                **{k: v for k, v in w.items() if k not in {"code", "message", "path"}},
            )

        merge_counts(total_rule_hits, name_hits)
        merge_counts(total_rule_hits, content_hits)

        if new_name != f_path.name or content_hits or file_warnings:
            file_previews.append(
                {
                    "path": rel,
                    "original_name": f_path.name,
                    "proposed_name": new_name,
                    "name_changed": new_name != f_path.name,
                    "name_hits": name_hits,
                    "content_hits": content_hits,
                    "content_hit_count": sum(content_hits.values()),
                    "supported_document": supported,
                    "warnings": file_warnings,
                }
            )

        processed += 1
        emit_progress("scan", processed, total_items, path=rel, message="扫描文件")

    return {
        "source_dir": str(source_dir),
        "output_dir": str(config.output_dir),
        "summary": {
            "total_dirs_scanned": len(dirs),
            "total_files_scanned": len(files),
            "dirs_to_rename": len(dir_previews),
            "files_with_hits": len(file_previews),
            "total_warnings": len(warnings_summary),
            "hits_by_rule": total_rule_hits,
        },
        "dirs": dir_previews,
        "files": file_previews,
        "warnings": warnings_summary,
    }
