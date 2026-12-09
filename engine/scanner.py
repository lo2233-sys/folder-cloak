"""Recursive Dry-Run scanner for filenames, directory names, document contents,
auto-detected 6-country privacy entities, and large Excel column profiling.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from engine.handlers import (
    LEGACY_OFFICE_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
    convert_legacy_office_file,
    process_document,
)
from engine.handlers.image_handler import IMAGE_EXTENSIONS, extract_image_ocr_text
from engine.handlers.text_handler import TEXT_EXTENSIONS, _read_text_with_encoding
from engine.privacy_detector import PrivacyDetector, extract_rare_term_candidates
from engine.protocol import (
    TaskConfig,
    emit_progress,
    emit_warning,
)
from engine.rules import ReplacementEngine, merge_counts
from engine.table_profiler import profile_workbook

CLOAK_MAP_FILENAME = "cloak_map.json"


def is_cloak_map_file(filename: str) -> bool:
    """Return True for both legacy `cloak_map.json` and sibling `*_cloak_map.json`."""
    return filename == CLOAK_MAP_FILENAME or filename.endswith(f"_{CLOAK_MAP_FILENAME}")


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


def _extract_document_text_for_auto_detect(
    file_path: Path,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Extract plain-text chunks from freeform documents & images for offline privacy detection."""
    ext = file_path.suffix.lower()
    chunks: list[str] = []
    warnings: list[dict[str, Any]] = []
    try:
        if ext in TEXT_EXTENSIONS:
            content, _ = _read_text_with_encoding(file_path)
            chunks.append(content)
        elif ext == ".docx":
            from docx import Document
            from docx.oxml.ns import qn

            doc = Document(str(file_path))
            w_txbx = qn("w:txbxContent")
            w_p = qn("w:p")
            w_t = qn("w:t")

            def _extract_docx_tables(tables: Any, seen: set[Any]) -> None:
                for table in tables:
                    for row in table.rows:
                        for cell in row.cells:
                            tc = cell._tc
                            if tc in seen:
                                continue
                            seen.add(tc)
                            if cell.text:
                                chunks.append(cell.text)
                            if cell.tables:
                                _extract_docx_tables(cell.tables, seen)

            for p in doc.paragraphs:
                if p.text:
                    chunks.append(p.text)
            _extract_docx_tables(doc.tables, set())
            for txbx in doc.element.findall(f".//{w_txbx}"):
                for p_el in txbx.findall(f".//{w_p}"):
                    txt = "".join(t.text or "" for t in p_el.findall(f".//{w_t}"))
                    if txt.strip():
                        chunks.append(txt)
            for sec in doc.sections:
                for hf in (
                    sec.header, sec.first_page_header, sec.even_page_header,
                    sec.footer, sec.first_page_footer, sec.even_page_footer,
                ):
                    if hf is None or hf.is_linked_to_previous:
                        continue
                    for p in hf.paragraphs:
                        if p.text:
                            chunks.append(p.text)
            for rel in getattr(doc.part, "rels", {}).values():
                rt = getattr(rel, "reltype", "")
                if rt.endswith("/comments") or rt.endswith("/footnotes") or rt.endswith("/endnotes"):
                    tp = getattr(rel, "target_part", None)
                    root = getattr(tp, "_element", None)
                    if root is None and tp is not None and getattr(tp, "blob", None):
                        try:
                            from lxml import etree
                            root = etree.fromstring(tp.blob)
                        except Exception:
                            root = None
                    if root is not None:
                        for p_el in root.findall(f".//{w_p}"):
                            txt = "".join(t.text or "" for t in p_el.findall(f".//{w_t}"))
                            if txt.strip():
                                chunks.append(txt)
        elif ext == ".pptx":
            from pptx import Presentation

            prs = Presentation(str(file_path))

            def _extract_ppt_shapes(shapes: Any) -> None:
                for shape in shapes:
                    if hasattr(shape, "shapes"):
                        try:
                            _extract_ppt_shapes(shape.shapes)
                        except Exception:
                            pass
                    if getattr(shape, "has_text_frame", False) and shape.text_frame.text:
                        chunks.append(shape.text_frame.text)
                    if getattr(shape, "has_table", False):
                        for row in shape.table.rows:
                            for cell in row.cells:
                                if cell.text_frame.text:
                                    chunks.append(cell.text_frame.text)
                    if getattr(shape, "has_chart", False):
                        try:
                            cs = shape.chart._chartSpace
                            for elem in cs.iter():
                                if elem.tag.endswith("}t") and elem.text:
                                    chunks.append(elem.text)
                        except Exception:
                            pass

            for slide in prs.slides:
                _extract_ppt_shapes(slide.shapes)
                if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                    nt = slide.notes_slide.notes_text_frame.text
                    if nt:
                        chunks.append(nt)
            for master in prs.slide_masters:
                _extract_ppt_shapes(master.shapes)
                for layout in master.slide_layouts:
                    _extract_ppt_shapes(layout.shapes)
        elif ext == ".pdf":
            import pymupdf

            doc = pymupdf.open(str(file_path))
            try:
                for page in doc:
                    txt = page.get_text("text") or ""
                    if txt.strip():
                        chunks.append(txt)
            finally:
                doc.close()
        elif ext in IMAGE_EXTENSIONS:
            ocr_chunks = extract_image_ocr_text(file_path)
            if ocr_chunks is None:
                warnings.append(
                    {
                        "code": "image_ocr_unavailable",
                        "message": "当前系统未检测到可用的原生离线 OCR 引擎，已跳过图片自动隐私识别",
                    }
                )
            else:
                chunks.extend(ocr_chunks)
    except Exception:
        pass
    return chunks, warnings


def scan_directory(config: TaskConfig, quiet: bool = False) -> dict[str, Any]:
    """Perform a non-destructive Dry-Run scan of config.source_dir."""
    source_dir = config.source_dir
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory does not exist: {source_dir}")

    engine = ReplacementEngine(config.rules)
    detector = (
        PrivacyDetector(
            enabled_types=config.options.auto_detect_types,
            whitelist=config.options.whitelist,
        )
        if config.options.auto_detect
        else None
    )

    files: list[Path] = []
    dirs: list[Path] = []
    warnings_summary: list[dict[str, Any]] = []

    for dirpath, dirnames, filenames in os.walk(source_dir, topdown=True, followlinks=False):
        dirnames.sort()
        filenames.sort()
        base = Path(dirpath)

        # Skip symlinked directories so scan & apply have identical scope
        kept_dirnames: list[str] = []
        for d in dirnames:
            d_path = base / d
            rel = _rel_posix(d_path, source_dir)
            if d_path.is_symlink():
                warn = {
                    "code": "symlink_skipped",
                    "message": "检测到目录符号链接，为防止带出源目录外文件，已跳过（复制时也将跳过）",
                    "path": rel,
                }
                warnings_summary.append(warn)
                if not quiet:
                    emit_warning(code="symlink_skipped", message=warn["message"], path=rel)
                continue
            kept_dirnames.append(d)
            if not _is_excluded(rel, config.exclude_paths):
                dirs.append(d_path)
        dirnames[:] = kept_dirnames

        for f in filenames:
            f_path = base / f
            rel = _rel_posix(f_path, source_dir)
            if f_path.is_symlink():
                warn = {
                    "code": "symlink_skipped",
                    "message": "检测到文件符号链接，为防止带出源目录外文件，已跳过（复制时也将跳过）",
                    "path": rel,
                }
                warnings_summary.append(warn)
                if not quiet:
                    emit_warning(code="symlink_skipped", message=warn["message"], path=rel)
                continue
            if is_cloak_map_file(f):
                warn = {
                    "code": "historical_map_excluded",
                    "message": "检测到历史映射文件（含原始路径与敏感词对照），执行脱敏时将自动隔离，不会复制到外发目录",
                    "path": rel,
                }
                warnings_summary.append(warn)
                if not quiet:
                    emit_warning(code="historical_map_excluded", message=warn["message"], path=rel)
                continue
            if not _is_excluded(rel, config.exclude_paths):
                files.append(f_path)

    total_items = len(dirs) + len(files)
    processed = 0

    dir_previews: list[dict[str, Any]] = []
    file_previews: list[dict[str, Any]] = []
    total_rule_hits: dict[str, int] = {}

    table_columns: list[dict[str, Any]] = []
    # (entity_type, value) -> {entity_type, value, suggested_mask, country, count, files: set}
    entity_agg: dict[tuple[str, str], dict[str, Any]] = {}
    # (text, file_rel, is_high_signal_slot) for offline statistical rare-term extraction
    rare_corpus: list[tuple[str, str, bool]] = []

    def _record_entities(text_chunk: str, file_rel: str) -> None:
        if detector is None or not text_chunk:
            return
        for ent in detector.extract(text_chunk):
            key = (ent.entity_type, ent.value)
            item = entity_agg.get(key)
            if item is None:
                entity_agg[key] = {
                    "entity_type": ent.entity_type,
                    "value": ent.value,
                    "suggested_mask": ent.suggested_mask,
                    "country": ent.country,
                    "count": 1,
                    "files": {file_rel},
                }
            else:
                item["count"] += 1
                item["files"].add(file_rel)

    # 1. Scan directory names
    for idx, d_path in enumerate(dirs, start=1):
        rel = _rel_posix(d_path, source_dir)
        new_name, name_hits = _preview_name(
            d_path.name, is_dir=True, engine=engine, config=config, counter=idx
        )
        if detector is not None and config.options.rename_dirs:
            _record_entities(d_path.name, rel)
            rare_corpus.append((d_path.name, rel, True))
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
        if not quiet:
            emit_progress("scan", processed, total_items, path=rel, message="扫描目录")

    # 2. Scan filenames, document contents, table column profiles, and auto-detected entities
    for idx, f_path in enumerate(files, start=1):
        rel = _rel_posix(f_path, source_dir)
        new_name, name_hits = _preview_name(
            f_path.name, is_dir=False, engine=engine, config=config, counter=idx
        )
        if detector is not None and config.options.rename_files:
            _record_entities(f_path.stem, rel)
            rare_corpus.append((f_path.stem, rel, True))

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

        # Auto-detect privacy: fast column profiling for Excel; deduplicated entities for docs & images
        if detector is not None and config.options.replace_content:
            if ext in {".xlsx", ".xlsm"}:
                try:
                    col_profiles, free_chunks = profile_workbook(
                        f_path,
                        rel,
                        enabled_types=set(config.options.auto_detect_types),
                        whitelist=config.options.whitelist,
                    )
                    for cp in col_profiles:
                        table_columns.append(cp.to_dict())
                    for chunk in free_chunks:
                        rare_corpus.append((chunk, rel, True))
                        for ent in detector.extract(chunk):
                            key = (ent.entity_type, ent.value)
                            item = entity_agg.get(key)
                            if item is None:
                                entity_agg[key] = {
                                    "entity_type": ent.entity_type,
                                    "value": ent.value,
                                    "suggested_mask": ent.suggested_mask,
                                    "country": ent.country,
                                    "count": 1,
                                    "files": {rel},
                                }
                            else:
                                item["count"] += 1
                                item["files"].add(rel)
                except Exception:
                    pass
            elif ext in LEGACY_OFFICE_EXTENSIONS:
                # Non-destructive scan: convert a temporary copy so source_dir is never touched,
                # allowing auto-extracted terms & table columns to appear in Preview for .xls/.doc/.ppt.
                try:
                    with tempfile.TemporaryDirectory(prefix="fc_scan_legacy_") as tmp_dir:
                        tmp_copy = Path(tmp_dir) / f_path.name
                        shutil.copy2(f_path, tmp_copy)
                        converted_path, _backend = convert_legacy_office_file(tmp_copy)
                        if converted_path is not None:
                            conv_ext = converted_path.suffix.lower()
                            legacy_chunks: list[str] = []
                            legacy_high_signal = False
                            if conv_ext in {".xlsx", ".xlsm"}:
                                col_profiles, free_chunks = profile_workbook(
                                    converted_path,
                                    rel,
                                    enabled_types=set(config.options.auto_detect_types),
                                    whitelist=config.options.whitelist,
                                )
                                for cp in col_profiles:
                                    table_columns.append(cp.to_dict())
                                legacy_chunks.extend(free_chunks)
                                legacy_high_signal = True
                            else:
                                legacy_chunks, _ = _extract_document_text_for_auto_detect(
                                    converted_path
                                )
                            for chunk in legacy_chunks:
                                rare_corpus.append((chunk, rel, legacy_high_signal))
                                for ent in detector.extract(chunk):
                                    key = (ent.entity_type, ent.value)
                                    item = entity_agg.get(key)
                                    if item is None:
                                        entity_agg[key] = {
                                            "entity_type": ent.entity_type,
                                            "value": ent.value,
                                            "suggested_mask": ent.suggested_mask,
                                            "country": ent.country,
                                            "count": 1,
                                            "files": {rel},
                                        }
                                    else:
                                        item["count"] += 1
                                        item["files"].add(rel)
                except Exception:
                    pass
            elif ext in SUPPORTED_EXTENSIONS:
                chunks, extract_warns = _extract_document_text_for_auto_detect(f_path)
                existing_codes = {w.get("code") for w in file_warnings}
                for ew in extract_warns:
                    if ew.get("code") not in existing_codes:
                        file_warnings.append(ew)
                for chunk in chunks:
                    rare_corpus.append((chunk, rel, False))
                    for ent in detector.extract(chunk):
                        key = (ent.entity_type, ent.value)
                        item = entity_agg.get(key)
                        if item is None:
                            entity_agg[key] = {
                                "entity_type": ent.entity_type,
                                "value": ent.value,
                                "suggested_mask": ent.suggested_mask,
                                "country": ent.country,
                                "count": 1,
                                "files": {rel},
                            }
                        else:
                            item["count"] += 1
                            item["files"].add(rel)

        for w in file_warnings:
            w_with_path = {"path": rel, **w}
            warnings_summary.append(w_with_path)
            if not quiet:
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
        if not quiet:
            emit_progress("scan", processed, total_items, path=rel, message="扫描文件")

    detected_entities = [
        {
            "entity_type": item["entity_type"],
            "value": item["value"],
            "suggested_mask": item["suggested_mask"],
            "country": item["country"],
            "count": item["count"],
            "file_count": len(item["files"]),
        }
        for item in sorted(
            entity_agg.values(),
            key=lambda x: (x["entity_type"], -x["count"], x["value"]),
        )
    ]

    if (
        detector is not None
        and "other" in config.options.auto_detect_types
        and rare_corpus
    ):
        existing_vals = {item["value"] for item in detected_entities}
        rare_cands = extract_rare_term_candidates(
            rare_corpus,
            existing_vals,
            whitelist=config.options.whitelist,
        )
        detected_entities.extend(rare_cands)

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
            "table_columns_detected": len(table_columns),
            "entities_detected": len(detected_entities),
        },
        "dirs": dir_previews,
        "files": file_previews,
        "table_columns": table_columns,
        "detected_entities": detected_entities,
        "warnings": warnings_summary,
    }
