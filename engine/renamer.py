"""Safe copy-then-apply desensitization, bottom-up renaming, sibling cloak_map.json, and verified restore."""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.handlers import (
    LEGACY_OFFICE_EXTENSIONS,
    REVERSIBLE_CONTENT_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
    convert_legacy_office_file,
    process_document,
)
from engine.handlers.pdf_handler import process_pdf
from engine.handlers.legacy_converter import LEGACY_OFFICE_MAP
from engine.privacy_detector import OPT_IN_ONLY_ENTITY_TYPES, PrivacyDetector
from engine.protocol import (
    ReplacementRule,
    TaskConfig,
    TaskOptions,
    default_output,
    emit_progress,
    emit_warning,
)
from engine.rules import ReplacementEngine, merge_counts
from engine.scanner import (
    CLOAK_MAP_FILENAME,
    SYSTEM_INDEX_FILES,
    _extract_document_text_for_auto_detect,
    _is_excluded,
    _rel_posix,
    is_cloak_map_file,
    scan_directory,
    source_revision,
    pdf_progress,
)


def _sibling_map_path(output_dir: Path) -> Path:
    return output_dir.parent / f"{output_dir.name}_{CLOAK_MAP_FILENAME}"


def _validate_output_dir(source_dir: Path, output_dir: Path) -> Path:
    """Strictly prevent overwriting source_dir, non-empty output_dir, or an existing sibling map file."""
    if source_dir.is_file():
        if is_cloak_map_file(source_dir.name) or source_dir.is_symlink():
            raise ValueError("请选择原始文件，不能选择还原映射表或符号链接。")
    elif not source_dir.is_dir():
        raise FileNotFoundError("找不到原文件或文件夹，请重新选择。")

    src_resolved = source_dir.resolve()
    out_resolved = output_dir.resolve()

    if out_resolved == src_resolved:
        raise ValueError(
            "安全拦截：output_dir 不能与 source_dir 相同，严禁直接覆盖原目录。"
        )
    if src_resolved in out_resolved.parents:
        raise ValueError(
            "安全拦截：output_dir 不能位于 source_dir 内部，避免递归复制或污染原目录。"
        )
    if out_resolved in src_resolved.parents:
        raise ValueError(
            "安全拦截：output_dir 不能是 source_dir 的父目录。"
        )
    if out_resolved.exists():
        if not out_resolved.is_dir():
            raise ValueError(
                f"安全拦截：输出路径已存在且不是目录: {out_resolved}"
            )
        if any(out_resolved.iterdir()):
            raise ValueError(
                "安全拦截：输出目录已存在且非空，为防止误删已有文件，请选择一个尚不存在的新目录（或空目录）。"
            )

    map_path = _sibling_map_path(out_resolved)
    if map_path.exists():
        raise ValueError(
            f"安全拦截：同名恢复映射文件已存在（{map_path.name}），为防止覆盖历史还原凭证，请更换输出目录名或先备份旧映射文件。"
        )
    return map_path


def _validate_single_entry_name(name: str) -> str:
    """Ensure a renamed file/folder stays strictly inside its parent directory (prevent path traversal)."""
    cleaned = name.strip()
    if (
        not cleaned
        or cleaned in {".", ".."}
        or "/" in cleaned
        or "\\" in cleaned
        or "\x00" in cleaned
        or ".." in Path(cleaned).parts
    ):
        raise ValueError(
            f"安全拦截：替换后的名称 '{name}' 包含非法路径字符或目录穿越片段（如 /、\\、..），已拒绝执行。"
        )
    return cleaned


def _validate_relative_map_path(rel_str: str, root: Path) -> Path:
    """Validate a relative path loaded from cloak_map.json and ensure it stays strictly inside root."""
    if (
        not rel_str
        or "\x00" in rel_str
        or "\\" in rel_str
        or rel_str.startswith("/")
    ):
        raise ValueError(f"安全拦截：映射表包含非法或绝对路径 '{rel_str}'，已拒绝执行。")

    p = Path(rel_str)
    if p.is_absolute() or any(part in {"..", ""} for part in p.parts):
        raise ValueError(f"安全拦截：映射表路径 '{rel_str}' 包含越界片段，已拒绝执行。")

    root_resolved = root.resolve()
    candidate = (root_resolved / p).resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise ValueError(f"安全拦截：映射表路径 '{rel_str}' 越出目标目录边界，已拒绝执行。")
    return candidate


def _unique_name(parent: Path, desired_name: str, is_dir: bool) -> str:
    """Avoid filename/dirname collisions inside the same parent directory."""
    safe_desired = _validate_single_entry_name(desired_name)
    candidate = safe_desired
    if not (parent / candidate).exists():
        return candidate

    idx = 2
    if is_dir:
        while (parent / f"{safe_desired}_{idx}").exists():
            idx += 1
        return f"{safe_desired}_{idx}"

    stem = Path(safe_desired).stem
    suffix = Path(safe_desired).suffix
    while (parent / f"{stem}_{idx}{suffix}").exists():
        idx += 1
    return f"{stem}_{idx}{suffix}"


def _auto_enrich_config_if_needed(config: TaskConfig) -> tuple[list[ReplacementRule], list[dict[str, Any]]]:
    """Ensure auto_detect=True actually runs even when the user skips Dry-Run Preview (F04)."""
    rules = list(config.rules)
    table_strategies = list(config.table_column_strategies)

    if not config.options.auto_detect:
        return rules, table_strategies

    # Direct CLI runs use the same evidence threshold as the review screen.
    scan_data = scan_directory(config, quiet=True)
    existing_finds = {r.find for r in rules}
    for ent in scan_data.get("detected_entities", []):
        if ent.get("review_only") or ent.get("entity_type") in OPT_IN_ONLY_ENTITY_TYPES:
            continue
        mask = ent.get("suggested_mask", "")
        for val in ent.get("variants", [ent["value"]]):
            if val and val not in existing_finds:
                rules.append(ReplacementRule(find=val, replace=mask, case_sensitive=False))
                existing_finds.add(val)

    if not table_strategies:
        for col in scan_data.get("table_columns", []):
            table_strategies.append(
                {
                    "path": col["path"],
                    "sheet": col["sheet"],
                    "col_index": col["col_index"],
                    "entity_type": col["entity_type"],
                    "strategy": col.get("default_strategy", "partial_mask"),
                    "row_start": col.get("row_start"),
                    "row_end": col.get("row_end"),
                }
            )

    return rules, table_strategies


def _detect_preexisting_replacements(
    file_path: Path, rules: list[ReplacementRule]
) -> set[str]:
    """Record replacement strings that already existed in the original document before redaction.

    Prevents reverse-restore from corrupting pre-existing words (e.g. 'PUBLIC' already in doc).
    """
    candidates = {r.replace for r in rules if r.replace}
    if not candidates:
        return set()

    ext = file_path.suffix.lower()
    chunks: list[str] = []
    try:
        if ext in {".xlsx", ".xlsm"}:
            import openpyxl

            wb = openpyxl.load_workbook(str(file_path), read_only=True, data_only=False)
            try:
                for ws in wb.worksheets:
                    chunks.append(ws.title)
                    for row in ws.iter_rows(values_only=True):
                        for val in row:
                            if isinstance(val, str) and val:
                                chunks.append(val)
            finally:
                wb.close()
        else:
            chunks, _ = _extract_document_text_for_auto_detect(file_path)
    except Exception:
        return set()

    if not chunks:
        return set()
    combined = "\n".join(chunks)
    combined_lower = combined.lower()
    blocked: set[str] = {rep for rep in candidates if rep.lower() in combined_lower}

    # Also block case-insensitive rules if the original document actually contains
    # a case-variant of r.find (e.g. 'orchid' when r.find == 'ORCHID'), because
    # reversing 'PUBLIC' -> 'ORCHID' would corrupt 'orchid' into 'ORCHID'.
    import re

    for r in rules:
        if not r.replace or r.replace in blocked or r.case_sensitive or not r.find:
            continue
        if r.find.lower() == r.find.upper():
            continue
        for m in re.finditer(re.escape(r.find), combined, flags=re.IGNORECASE):
            if m.group(0) != r.find:
                blocked.add(r.replace)
                break
    return blocked


def apply_task(config: TaskConfig) -> dict[str, Any]:
    """Copy source_dir -> output_dir, sanitize documents, rename bottom-up, write sibling cloak_map.json."""
    if config.source_revision and config.source_revision != source_revision(config.source_dir):
        raise ValueError("原文件夹在扫描后发生变化，请重新扫描并核对后再生成副本。")

    # Ensure auto_detect works even when apply is invoked directly without a prior scan
    effective_rules, effective_table_strategies = _auto_enrich_config_if_needed(config)

    engine = ReplacementEngine(effective_rules)
    root_hits: dict[str, int] = {}
    if config.source_dir.is_dir() and config.options.rename_dirs and config.automatic_suffix:
        name, root_hits = engine.replace_name(config.source_dir.name)
        if config.options.anonymous_mode:
            name = config.options.anonymous_dir_prefix.rstrip("_") or "Dir"
        if name != config.source_dir.name:
            config.output_dir = default_output(
                config.source_dir, _validate_single_entry_name(name or "Folder"), config.automatic_suffix
            )
    map_path = _validate_output_dir(config.source_dir, config.output_dir)

    # Safe: _validate_output_dir guarantees output_dir either doesn't exist or is completely empty
    if config.output_dir.exists():
        config.output_dir.rmdir()

    warnings_summary: list[dict[str, Any]] = []
    if not config.automatic_suffix and engine.find_matches(config.output_dir.name):
        warnings_summary.append({"code": "output_name_review", "message": "自选输出目录名中仍有替换词，请核对目录名后再分享。"})
    src_root = config.source_dir.resolve()

    def _safe_copy_ignore(dirpath: str, names: list[str]) -> set[str]:
        ignored: set[str] = set()
        base = Path(dirpath)
        for name in names:
            full = base / name
            rel = _rel_posix(full, src_root)
            if name in SYSTEM_INDEX_FILES and full.is_file():
                ignored.add(name)
            elif full.is_symlink():
                ignored.add(name)
                warn = {
                    "code": "symlink_skipped",
                    "message": "检测到符号链接，为防止带出源目录外文件，已从输出目录排除",
                    "path": rel,
                }
                warnings_summary.append(warn)
                emit_warning(code="symlink_skipped", message=warn["message"], path=rel)
            elif is_cloak_map_file(name):
                ignored.add(name)
                warn = {
                    "code": "historical_map_excluded",
                    "message": "检测到源目录内的历史映射文件，已自动隔离，未复制到外发输出目录",
                    "path": rel,
                }
                warnings_summary.append(warn)
                emit_warning(code="historical_map_excluded", message=warn["message"], path=rel)
        return ignored

    emit_progress("copy", 0, 1, path=str(config.source_dir), message="正在创建副本")
    if config.source_dir.is_file():
        config.output_dir.mkdir(parents=True)
        shutil.copy2(config.source_dir, config.output_dir / config.source_dir.name)
    else:
        shutil.copytree(config.source_dir, config.output_dir, ignore=_safe_copy_ignore)
    emit_progress("copy", 1, 1, path=str(config.output_dir), message="目录复制完成")

    opts = config.options
    out_root = config.output_dir

    # Collect all files first for document content & metadata processing
    all_files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(out_root, topdown=True, followlinks=False):
        dirnames.sort()
        filenames.sort()
        base = Path(dirpath)
        for f in filenames:
            if is_cloak_map_file(f):
                continue
            f_path = base / f
            rel = _rel_posix(f_path, out_root)
            if _is_excluded(rel, config.exclude_paths):
                warn = {
                    "code": "excluded_file_unmodified",
                    "message": "该文件已取消勾选，未执行任何脱敏处理但仍保留在输出目录中，外发前请人工复核或移除",
                    "path": rel,
                }
                warnings_summary.append(warn)
                emit_warning(
                    code="excluded_file_unmodified",
                    message=warn["message"],
                    path=rel,
                )
            else:
                all_files.append(f_path)

    content_hits_total: dict[str, int] = {}
    files_modified_count = 0
    metadata_cleared_count = 0
    file_stats: dict[str, dict[str, Any]] = {}
    # Track exact relative paths (pre-rename) whose text content was modified for scoped restore
    content_modified_pre_rename: set[str] = set()
    # Track replacement strings that already existed in source docs (prevents destructive restore)
    reverse_collisions: set[str] = set()
    existing_rule_finds: set[str] = {r.find for r in effective_rules}

    # Group per-file table column strategies (strictly isolated from global rules)
    col_strategies_by_file: dict[str, list[dict[str, Any]]] = {}
    for item in effective_table_strategies:
        p = str(item.get("path", "")).lstrip("./")
        if p:
            col_strategies_by_file.setdefault(p, []).append(item)
    consistent_code_maps: dict[str, dict[str, str]] = {}
    table_cells_masked = 0

    total_docs = len(all_files)
    for idx, f_path in enumerate(all_files, start=1):
        rel = _rel_posix(f_path, out_root)
        ext = f_path.suffix.lower()
        file_was_modified = False
        effective_rel_after_conv = rel

        # Warn explicitly when an unsupported file (e.g. .zip, .rar, .eml) is copied untouched
        if ext not in SUPPORTED_EXTENSIONS:
            warn = {
                "code": "unsupported_file_unscanned",
                "message": f"不支持的文件格式（{ext or '无扩展名'}），未扫描或脱敏其内部内容（已原样复制到输出目录），外发前请人工复核",
                "path": rel,
            }
            warnings_summary.append(warn)
            emit_warning(
                code="unsupported_file_unscanned",
                message=warn["message"],
                path=rel,
            )
            emit_progress("content", idx, total_docs, path=rel, message="跳过不支持的格式")
            continue

        # Convert legacy Office (.doc/.xls/.ppt/.wps/.et/.dps) BEFORE auto-detect & redaction
        # so smart privacy detection also covers converted legacy documents!
        if ext in LEGACY_OFFICE_EXTENSIONS and (opts.replace_content or opts.clear_metadata):
            target_ext = LEGACY_OFFICE_MAP[ext]
            converted_path, backend = convert_legacy_office_file(f_path)
            if converted_path is None:
                warn = {
                    "code": "legacy_office_converter_missing",
                    "message": (
                        f"无法自动转换旧版 {ext} 文档（未检测到可用的 LibreOffice / Office 转换器），"
                        "已跳过正文处理，建议安装 LibreOffice 或手动另存为新版格式"
                    ),
                    "path": rel,
                }
                warnings_summary.append(warn)
                emit_warning(
                    code="legacy_office_converter_missing",
                    message=warn["message"],
                    path=rel,
                )
                emit_progress("content", idx, total_docs, path=rel, message="跳过无法转换的旧版文档")
                continue

            orig_legacy_path = f_path
            if orig_legacy_path.exists() and orig_legacy_path != converted_path:
                orig_legacy_path.unlink(missing_ok=True)
            f_path = converted_path
            ext = f_path.suffix.lower()
            effective_rel_after_conv = _rel_posix(f_path, out_root)
            file_was_modified = True
            renamed_note = (
                f"（因存在同名 {target_ext}，已安全另存为 {converted_path.name}）"
                if converted_path.name != orig_legacy_path.with_suffix(target_ext).name
                else ""
            )
            conv_warn = {
                "code": "legacy_office_converted",
                "message": (
                    f"已通过 {backend} 自动将旧版 {orig_legacy_path.suffix.lower()} 转为 "
                    f"{target_ext}{renamed_note} 并完成正文脱敏"
                ),
                "path": rel,
            }
            warnings_summary.append(conv_warn)
            emit_warning(
                code="legacy_office_converted",
                message=conv_warn["message"],
                path=rel,
            )

            # Run offline PrivacyDetector / Excel profiler on the freshly converted file
            if opts.auto_detect and opts.replace_content:
                detector = PrivacyDetector(
                    enabled_types=opts.auto_detect_types,
                    whitelist=opts.whitelist,
                )
                detected_chunks: list[str] = []
                if ext in {".xlsx", ".xlsm"}:
                    from engine.table_profiler import profile_workbook

                    try:
                        col_profiles, free_chunks = profile_workbook(
                            f_path,
                            effective_rel_after_conv,
                            enabled_types=set(opts.auto_detect_types),
                            whitelist=opts.whitelist,
                        )
                        for cp in col_profiles:
                            cp_dict = cp.to_dict()
                            col_strategies_by_file.setdefault(
                                effective_rel_after_conv, []
                            ).append(
                                {
                                    "path": cp_dict["path"],
                                    "sheet": cp_dict["sheet"],
                                    "col_index": cp_dict["col_index"],
                                    "entity_type": cp_dict["entity_type"],
                                    "strategy": cp_dict.get("default_strategy", "partial_mask"),
                                    "row_start": cp_dict.get("row_start"),
                                    "row_end": cp_dict.get("row_end"),
                                }
                            )
                        detected_chunks.extend(free_chunks)
                    except Exception:
                        pass
                else:
                    chunks, _ = _extract_document_text_for_auto_detect(f_path)
                    detected_chunks.extend(chunks)

                rules_added = False
                for chunk in detected_chunks:
                    for ent in detector.extract(chunk):
                        if ent.review_only or ent.entity_type in OPT_IN_ONLY_ENTITY_TYPES:
                            continue
                        if ent.value and ent.value not in existing_rule_finds:
                            effective_rules.append(
                                ReplacementRule(
                                    find=ent.value,
                                    replace=ent.suggested_mask,
                                    case_sensitive=False,
                                )
                            )
                            existing_rule_finds.add(ent.value)
                            rules_added = True
                if rules_added:
                    engine = ReplacementEngine(effective_rules)

        # Record any replacement strings that already existed in this reversible file before redaction
        if ext in REVERSIBLE_CONTENT_EXTENSIONS and opts.replace_content and engine.has_rules:
            reverse_collisions.update(_detect_preexisting_replacements(f_path, effective_rules))

        # Apply table column strategies first for large Excel files
        # (also match original pre-conversion rel path for legacy .xls/.et files)
        file_col_strategies = (
            col_strategies_by_file.get(effective_rel_after_conv)
            or col_strategies_by_file.get(rel)
        )
        if ext in {".xlsx", ".xlsm"} and file_col_strategies:
            from engine.table_profiler import apply_workbook_column_strategies

            try:
                masked_cnt, col_warnings = apply_workbook_column_strategies(
                    f_path,
                    file_col_strategies,
                    consistent_code_maps,
                    whitelist=opts.whitelist,
                    global_terms=existing_rule_finds,
                )
                table_cells_masked += masked_cnt
                if masked_cnt > 0:
                    file_was_modified = True
                    content_modified_pre_rename.add(effective_rel_after_conv)
                for w in col_warnings:
                    w_with_path = {"path": rel, **w}
                    warnings_summary.append(w_with_path)
                    emit_warning(
                        code=w.get("code", "warning"),
                        message=w.get("message", ""),
                        path=rel,
                        **{
                            k: v
                            for k, v in w.items()
                            if k not in {"code", "message", "path"}
                        },
                    )
            except Exception as exc:
                warn = {
                    "code": "table_column_apply_error",
                    "message": f"表格列脱敏失败: {exc}",
                    "path": rel,
                }
                warnings_summary.append(warn)
                emit_warning(
                    code="table_column_apply_error",
                    message=warn["message"],
                    path=rel,
                )

        if ext in SUPPORTED_EXTENSIONS and (opts.replace_content or opts.clear_metadata):
            try:
                if ext == ".pdf":
                    res = process_pdf(
                        f_path, engine, opts,
                        on_page=pdf_progress("content", rel, idx - 1, total_docs),
                    )
                else:
                    res = process_document(f_path, engine, opts, dry_run=False)
                if res is not None:
                    if res.converted_path is not None:
                        effective_rel_after_conv = _rel_posix(res.converted_path, out_root)
                    merge_counts(content_hits_total, res.hits)
                    if res.modified:
                        file_was_modified = True
                    if res.total_hits > 0:
                        content_modified_pre_rename.add(effective_rel_after_conv)
                    if res.metadata_cleared:
                        metadata_cleared_count += 1
                    file_stats[effective_rel_after_conv] = {
                        "hits": res.hits,
                        "total_hits": res.total_hits,
                        "modified": res.modified,
                        "metadata_cleared": res.metadata_cleared,
                    }
                    for w in res.warnings:
                        w_with_path = {"path": rel, **w}
                        warnings_summary.append(w_with_path)
                        emit_warning(
                            code=w.get("code", "warning"),
                            message=w.get("message", ""),
                            path=rel,
                            **{
                                k: v
                                for k, v in w.items()
                                if k not in {"code", "message", "path"}
                            },
                        )
            except Exception as exc:
                warn = {
                    "code": "document_apply_error",
                    "message": f"处理文档失败: {exc}",
                    "path": rel,
                }
                warnings_summary.append(warn)
                emit_warning(
                    code="document_apply_error",
                    message=warn["message"],
                    path=rel,
                )

        if file_was_modified:
            files_modified_count += 1

        emit_progress("content", idx, total_docs, path=rel, message="处理文档内容与元数据")

    # Bottom-up (topdown=False) renaming of files and subdirectories
    rename_operations: list[dict[str, str]] = []
    name_hits_total: dict[str, int] = dict(root_hits)
    file_counter = 0
    dir_counter = 0

    walk_entries = list(os.walk(out_root, topdown=False, followlinks=False))
    total_walk_dirs = len(walk_entries)

    for walk_idx, (dirpath, dirnames, filenames) in enumerate(walk_entries, start=1):
        dirnames.sort()
        filenames.sort()
        parent = Path(dirpath)

        # 1. Rename files in this directory first
        if opts.rename_files:
            for fname in filenames:
                if is_cloak_map_file(fname):
                    continue
                old_path = parent / fname
                old_rel = _rel_posix(old_path, out_root)
                if _is_excluded(old_rel, config.exclude_paths):
                    continue

                if opts.anonymous_mode:
                    file_counter += 1
                    desired = f"{opts.anonymous_file_prefix}{file_counter:03d}{old_path.suffix}"
                    hits = {"__anonymous__": 1}
                else:
                    desired, hits = engine.replace_name(fname)

                if desired and desired != fname:
                    safe_name = _unique_name(parent, desired, is_dir=False)
                    new_path = parent / safe_name
                    old_path.rename(new_path)
                    new_rel = _rel_posix(new_path, out_root)
                    rename_operations.append(
                        {
                            "kind": "file",
                            "from": old_rel,
                            "to": new_rel,
                        }
                    )
                    merge_counts(name_hits_total, hits)

        # 2. Rename immediate child directories (already processed their children bottom-up)
        if opts.rename_dirs:
            for dname in dirnames:
                old_path = parent / dname
                old_rel = _rel_posix(old_path, out_root)
                if _is_excluded(old_rel, config.exclude_paths):
                    continue

                if opts.anonymous_mode:
                    dir_counter += 1
                    desired = f"{opts.anonymous_dir_prefix}{dir_counter:03d}"
                    hits = {"__anonymous__": 1}
                else:
                    desired, hits = engine.replace_name(dname)

                if desired and desired != dname:
                    safe_name = _unique_name(parent, desired, is_dir=True)
                    new_path = parent / safe_name
                    old_path.rename(new_path)
                    new_rel = _rel_posix(new_path, out_root)
                    rename_operations.append(
                        {
                            "kind": "dir",
                            "from": old_rel,
                            "to": new_rel,
                        }
                    )
                    merge_counts(name_hits_total, hits)

        emit_progress(
            "rename",
            walk_idx,
            total_walk_dirs,
            path=_rel_posix(parent, out_root) if parent != out_root else ".",
            message="自底向上重命名文件与目录",
        )

    final_path_mappings = _compute_final_path_mappings(rename_operations)

    # Record the exact final masked paths of files whose content was modified (for safe scoped restore)
    serializable_rules = [
        {
            "find": r.find,
            "replace": r.replace,
            "case_sensitive": r.case_sensitive,
        }
        for r in effective_rules
    ]

    map_payload: dict[str, Any] = {
        "version": 2,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_dir": str(config.source_dir),
        "output_dir": str(config.output_dir),
        "options": {
            "rename_files": opts.rename_files,
            "rename_dirs": opts.rename_dirs,
            "replace_content": opts.replace_content,
            "clear_metadata": opts.clear_metadata,
            "case_sensitive": opts.case_sensitive,
            "anonymous_mode": opts.anonymous_mode,
        },
        "rules": serializable_rules,
        "consistent_code_maps": consistent_code_maps,
        "rename_operations": rename_operations,
        "path_mappings": final_path_mappings,
        "modified_files": sorted(content_modified_pre_rename),
        "reverse_collisions": sorted(reverse_collisions),
        "exclude_paths": sorted(config.exclude_paths),
        "stats": {
            "files_processed": total_docs,
            "files_modified": files_modified_count,
            "metadata_cleared": metadata_cleared_count,
            "items_renamed": len(rename_operations),
            "table_cells_masked": table_cells_masked,
            "content_hits_by_rule": content_hits_total,
            "name_hits_by_rule": name_hits_total,
            "total_warnings": len(warnings_summary),
        },
        "file_stats": file_stats,
        "warnings": warnings_summary,
    }

    # Exclusive create ('x') guarantees we never clobber an existing sibling map file
    with open(map_path, "x", encoding="utf-8") as fh:
        fh.write(json.dumps(map_payload, ensure_ascii=False, indent=2))

    return {
        "source_dir": str(config.source_dir),
        "output_dir": str(config.output_dir),
        "map_path": str(map_path),
        "stats": map_payload["stats"],
        "warnings": warnings_summary,
    }


def _compute_final_path_mappings(
    rename_operations: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Simulate rename_operations to build a clean original -> final masked path table."""
    current_to_orig: dict[str, str] = {}
    for op in rename_operations:
        src = op["from"]
        dst = op["to"]
        kind = op["kind"]

        orig = current_to_orig.pop(src, src)
        current_to_orig[dst] = orig

        if kind == "dir":
            prefix = src + "/"
            updated_entries = []
            for cur_p, orig_p in list(current_to_orig.items()):
                if cur_p.startswith(prefix):
                    new_cur = dst + cur_p[len(src) :]
                    updated_entries.append((cur_p, new_cur, orig_p))
            for old_cur, new_cur, orig_p in updated_entries:
                current_to_orig.pop(old_cur, None)
                current_to_orig[new_cur] = orig_p

    return [
        {"original": orig_p, "masked": cur_p}
        for cur_p, orig_p in sorted(current_to_orig.items(), key=lambda kv: kv[1])
    ]


def restore_task(
    map_path: Path,
    target_dir: Path,
    restore_content: bool = True,
) -> dict[str, Any]:
    """Restore renamed folders/files (and optionally reversible Office text) using cloak_map.json.

    Safety guarantees:
      - Pre-validates ALL map paths stay strictly inside target_dir (zero path traversal).
      - Pre-checks destination conflicts BEFORE moving a single file (never overwrites existing files).
      - When restoring in-place into an existing directory, verifies the directory matches the map
        and ONLY reverse-replaces files that were actually modified during apply (never unrelated docs).
      - Skips ambiguous many-to-one reverse rules with explicit warnings instead of restoring wrong names.
    """
    resolved_map = map_path.expanduser().resolve()
    if not resolved_map.exists():
        raise FileNotFoundError(f"Mapping file does not exist: {resolved_map}")

    map_data = json.loads(resolved_map.read_text(encoding="utf-8"))
    resolved_target = target_dir.expanduser().resolve()

    rename_ops: list[dict[str, str]] = list(map_data.get("rename_operations", []))
    modified_files_recorded: list[str] | None = map_data.get("modified_files")
    excluded_recorded: set[str] = set(map_data.get("exclude_paths", []) or [])

    # Pre-validate ALL rename operation paths for traversal BEFORE copying or touching anything
    for op in rename_ops:
        _validate_relative_map_path(str(op.get("to", "")), resolved_target)
        _validate_relative_map_path(str(op.get("from", "")), resolved_target)

    # Determine whether target_dir already holds the masked files or is a fresh destination.
    target_has_files = resolved_target.exists() and any(resolved_target.iterdir())
    if not target_has_files:
        masked_src: Path | None = None
        recorded_out = map_data.get("output_dir")
        if recorded_out:
            rec_path = Path(recorded_out).expanduser().resolve()
            if rec_path.exists() and rec_path.is_dir():
                masked_src = rec_path

        sibling_suffix = f"_{CLOAK_MAP_FILENAME}"
        if masked_src is None:
            if resolved_map.name.endswith(sibling_suffix):
                # Sibling layout: <masked_dir>_cloak_map.json -> <masked_dir>
                # NEVER fall back to resolved_map.parent (could be Desktop / Documents!)
                inferred_dir = resolved_map.parent / resolved_map.name[: -len(sibling_suffix)]
                if inferred_dir.exists() and inferred_dir.is_dir():
                    masked_src = inferred_dir
            elif resolved_map.name == CLOAK_MAP_FILENAME:
                # Legacy in-folder layout: <masked_dir>/cloak_map.json
                masked_src = resolved_map.parent

        if masked_src is None or not masked_src.exists():
            raise FileNotFoundError(
                "未找到对应的脱敏目录，请将脱敏文件夹放在映射文件同级目录，或在还原目标中直接选择已有的脱敏文件夹。"
            )

        masked_src_resolved = masked_src.resolve()
        if (
            masked_src_resolved == resolved_target
            or masked_src_resolved in resolved_target.parents
            or resolved_target in masked_src_resolved.parents
        ):
            raise ValueError(
                "安全拦截：还原目标目录不能与脱敏源目录相同或存在包含关系。"
            )

        if resolved_target.exists():
            resolved_target.rmdir()
        emit_progress(
            "copy",
            0,
            1,
            path=str(masked_src_resolved),
            message="正在复制脱敏目录到还原目标目录",
        )
        shutil.copytree(masked_src_resolved, resolved_target)
        emit_progress(
            "copy",
            1,
            1,
            path=str(resolved_target),
            message="目录复制完成",
        )
    else:
        # In-place restore safety pre-flight:
        # 1. Verify at least one expected path from this map exists in resolved_target
        expected_present = False
        for op in reversed(rename_ops):
            if (resolved_target / op["to"]).exists():
                expected_present = True
                break
        if not expected_present and modified_files_recorded:
            # Check final masked paths or pre-rename paths
            for mf in modified_files_recorded:
                if (resolved_target / mf).exists():
                    expected_present = True
                    break
        if not expected_present and (rename_ops or modified_files_recorded):
            raise ValueError(
                "安全拦截：目标目录中未找到与该映射表匹配的脱敏文件，已拒绝原地还原，避免误改无关资料。"
            )

    # Pre-flight collision check for ALL rename operations before moving a single file!
    # Uses os.path.samefile so case-only renames on macOS/Windows do not false-positive.
    for op in reversed(rename_ops):
        src_path = _validate_relative_map_path(op["to"], resolved_target)
        dst_path = _validate_relative_map_path(op["from"], resolved_target)
        if src_path.exists() and dst_path.exists() and not os.path.samefile(src_path, dst_path):
            raise FileExistsError(
                f"安全拦截：还原目标中已存在同名路径 '{op['from']}'，为防止覆盖已有文件，已中止还原。"
            )

    total_ops = len(rename_ops)
    restored_paths = 0
    warnings_summary: list[dict[str, Any]] = []

    # Reverse rename_operations in exact reverse order (top-down for directories, then children)
    for idx, op in enumerate(reversed(rename_ops), start=1):
        current_rel = op["to"]
        original_rel = op["from"]
        src_path = _validate_relative_map_path(current_rel, resolved_target)
        dst_path = _validate_relative_map_path(original_rel, resolved_target)

        if not src_path.exists():
            warn = {
                "code": "restore_missing_path",
                "message": f"待还原路径不存在，已跳过: {current_rel}",
                "path": current_rel,
            }
            warnings_summary.append(warn)
            emit_warning(
                code="restore_missing_path",
                message=warn["message"],
                path=current_rel,
            )
            continue

        if dst_path.exists() and not os.path.samefile(src_path, dst_path):
            raise FileExistsError(
                f"安全拦截：还原时遇到同名冲突 '{original_rel}'，已中止以防覆盖已有文件。"
            )

        dst_path.parent.mkdir(parents=True, exist_ok=True)
        src_path.rename(dst_path)
        restored_paths += 1
        emit_progress(
            "restore_names",
            idx,
            total_ops,
            path=original_rel,
            message="还原文件与目录名称",
        )

    # Optionally reverse-replace text ONLY in files that were actually modified (never unrelated/excluded files)
    content_restored_files = 0
    rules_raw = map_data.get("rules", []) or []
    code_maps_raw = map_data.get("consistent_code_maps", {}) or {}
    options_raw = map_data.get("options", {}) or {}

    forward_rules = [
        ReplacementRule(
            find=r["find"],
            replace=r["replace"],
            case_sensitive=bool(r.get("case_sensitive", False)),
        )
        for r in rules_raw
        if r.get("find")
    ]
    for _etype, mapping in code_maps_raw.items():
        if isinstance(mapping, dict):
            for orig_val, code_val in mapping.items():
                if orig_val and code_val:
                    forward_rules.append(
                        ReplacementRule(
                            find=str(orig_val),
                            replace=str(code_val),
                            case_sensitive=True,
                        )
                    )

    if restore_content and options_raw.get("replace_content", True) and forward_rules:
        recorded_collisions: set[str] = set(map_data.get("reverse_collisions", []) or [])
        fwd_engine = ReplacementEngine(forward_rules)
        _ambiguous, ambig_warnings = fwd_engine.find_reverse_ambiguities(
            extra_blocked_replacements=recorded_collisions
        )
        for msg in ambig_warnings:
            warn = {
                "code": "restore_ambiguous_rule",
                "message": msg,
                "path": "",
            }
            warnings_summary.append(warn)
            emit_warning(code="restore_ambiguous_rule", message=msg, path="")

        reverse_engine = fwd_engine.build_reverse_engine(
            skip_ambiguous=True,
            extra_blocked_replacements=recorded_collisions,
        )
        restore_opts = TaskOptions(
            rename_files=False,
            rename_dirs=False,
            replace_content=True,
            clear_metadata=False,
        )

        # Scope content restoration strictly to recorded modified_files (when available in map v2)
        # and always exclude recorded exclude_paths!
        allowed_rels: set[str] | None = (
            set(modified_files_recorded) if modified_files_recorded is not None else None
        )

        office_files: list[Path] = []
        for dirpath, _dirnames, filenames in os.walk(resolved_target, followlinks=False):
            for fname in sorted(filenames):
                f_path = Path(dirpath) / fname
                rel = _rel_posix(f_path, resolved_target)
                if _is_excluded(rel, excluded_recorded):
                    continue
                if allowed_rels is not None and rel not in allowed_rels:
                    continue
                ext = f_path.suffix.lower()
                if ext in REVERSIBLE_CONTENT_EXTENSIONS:
                    office_files.append(f_path)
                elif ext == ".pdf":
                    warn = {
                        "code": "pdf_restore_irreversible",
                        "message": "PDF 已执行底层物理擦除，文本内容不可逆还原（仅还原文件名与目录结构）",
                        "path": rel,
                    }
                    warnings_summary.append(warn)
                    emit_warning(
                        code="pdf_restore_irreversible",
                        message=warn["message"],
                        path=rel,
                    )

        if reverse_engine.has_rules:
            for idx, f_path in enumerate(office_files, start=1):
                rel = _rel_posix(f_path, resolved_target)
                try:
                    res = process_document(
                        f_path, reverse_engine, restore_opts, dry_run=False
                    )
                    if res is not None and res.modified:
                        content_restored_files += 1
                except Exception as exc:
                    warn = {
                        "code": "restore_content_error",
                        "message": f"还原文档文本失败: {exc}",
                        "path": rel,
                    }
                    warnings_summary.append(warn)
                    emit_warning(
                        code="restore_content_error",
                        message=warn["message"],
                        path=rel,
                    )
                emit_progress(
                    "restore_content",
                    idx,
                    len(office_files),
                    path=rel,
                    message="还原 Office 文档文本",
                )

    # Remove copied cloak_map.json inside target_dir if it is not the input map_path itself
    copied_map = resolved_target / CLOAK_MAP_FILENAME
    if copied_map.exists() and copied_map.resolve() != resolved_map:
        copied_map.unlink(missing_ok=True)

    return {
        "map_path": str(resolved_map),
        "target_dir": str(resolved_target),
        "stats": {
            "paths_restored": restored_paths,
            "total_rename_ops": total_ops,
            "content_restored_files": content_restored_files,
            "total_warnings": len(warnings_summary),
        },
        "warnings": warnings_summary,
    }
