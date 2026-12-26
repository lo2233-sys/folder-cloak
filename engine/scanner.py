"""Recursive Dry-Run scanner for filenames, directory names, document contents,
auto-detected 6-country privacy entities, and large Excel column profiling.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from engine.contacts import contact_key
from engine.handlers import (
    LEGACY_OFFICE_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
    convert_legacy_office_file,
    process_document,
)
from engine.handlers.image_handler import IMAGE_EXTENSIONS, extract_image_ocr_text
from engine.handlers.pdf_handler import process_pdf
from engine.handlers.text_handler import TEXT_EXTENSIONS, _read_text_with_encoding
from engine.privacy_detector import PrivacyDetector, extract_rare_term_candidates
from engine.protocol import (
    TaskConfig,
    TaskOptions,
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


def source_entries(source: Path):
    """Never walk the parent of a single selected file."""
    if source.is_file():
        if is_cloak_map_file(source.name) or source.is_symlink():
            raise ValueError("请选择原始文件，不能选择还原映射表或符号链接。")
        yield source.parent, [], [source.name]
        return
    if not source.is_dir():
        raise FileNotFoundError("找不到所选文件或文件夹，请重新选择。")

    def unreadable(error: OSError) -> None:
        raise error

    yield from os.walk(source, topdown=True, followlinks=False, onerror=unreadable)


def source_revision(root: Path) -> str:
    """Detect folder changes between review and export without storing a second copy."""
    signature = hashlib.blake2b(digest_size=16)

    signature.update(os.fsencode(root))
    for directory, dirs, files in source_entries(root):
        dirs.sort()
        for name in [*dirs, *sorted(files)]:
            entry = Path(directory) / name
            stat = entry.lstat()
            # Length-independent delimiter; filenames cannot contain NUL.
            signature.update(os.fsencode(entry))
            signature.update(f"\0{stat.st_mode},{stat.st_size},{stat.st_mtime_ns}\0".encode())
    return signature.hexdigest()


def pdf_progress(stage: str, path: str, current: int, total: int):
    def report(page: int, pages: int) -> None:
        emit_progress(
            stage,
            current * pages + page - 1,
            total * pages,
            path=path,
            message=f"正在读取 PDF 第 {page} / {pages} 页",
        )

    return report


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
        return engine.replace_name(name)

    if not opts.rename_files:
        return name, {}
    if opts.anonymous_mode:
        stem_path = Path(name)
        suffix = stem_path.suffix
        return f"{opts.anonymous_file_prefix}{counter:03d}{suffix}", {"__anonymous__": 1}
    return engine.replace_name(name)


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
                    rows = []
                    for row in table.rows:
                        cells = []
                        for cell in row.cells:
                            tc = cell._tc
                            if tc in seen:
                                cells.append("")
                                continue
                            seen.add(tc)
                            cells.append(cell.text)
                            if cell.tables:
                                _extract_docx_tables(cell.tables, seen)
                        rows.append("\t".join(cells))
                    chunks.append("\n".join(rows))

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
                    sec.header,
                    sec.first_page_header,
                    sec.even_page_header,
                    sec.footer,
                    sec.first_page_footer,
                    sec.even_page_footer,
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
                        chunks.append(
                            "\n".join(
                                "\t".join(cell.text_frame.text for cell in row.cells)
                                for row in shape.table.rows
                            )
                        )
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
            result = process_pdf(
                file_path,
                ReplacementEngine([]),
                TaskOptions(),
                dry_run=True,
                on_text=lambda text, page, source: chunks.append(text),
            )
            warnings.extend(result.warnings)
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
        warnings.append(
            {"code": "detection_incomplete", "message": "无法完整读取文档，请手动核对敏感信息"}
        )
    return chunks, warnings


def scan_directory(config: TaskConfig, quiet: bool = False) -> dict[str, Any]:
    """Perform a non-destructive Dry-Run scan of config.source_dir."""
    source = config.source_dir
    source_dir = source.parent if source.is_file() else source
    revision = source_revision(source)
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

    for dirpath, dirnames, filenames in source_entries(source):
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
    # Collect only when the user requested project/site aliases.
    rare_corpus: list[tuple[str, str, bool]] = []

    include_aliases = detector is not None and "other" in detector.enabled_types
    detected_by_path: dict[str, set[tuple[str, str]]] = {}

    def _record_entities(text: str, rel: str, page: int | None = None, source: str = "text") -> None:
        if detector is None or not text:
            return
        if include_aliases:
            rare_corpus.append((text, rel, source == "name"))
        for ent in detector.extract(
            text, ocr=source == "ocr", standalone=source not in {"name", "excel"}
        ):
            # Keep raw spellings for exact replacement. A name split by PDF glyph
            # spacing or a phone with/without separators is one review decision.
            identity = contact_key(ent.value) if ent.entity_type in {"phone", "person"} else ent.value
            key = (ent.entity_type, identity)
            detected_by_path.setdefault(rel, set()).add(key)
            item = entity_agg.setdefault(
                key,
                {
                    "entity_type": ent.entity_type,
                    "value": ent.value,
                    "suggested_mask": ent.suggested_mask,
                    "country": ent.country,
                    "review_only": ent.review_only,
                    "variants": [],
                    "count": 0,
                    "files": set(),
                    "locations": [],
                },
            )
            item["count"] += ent.count
            item["files"].add(rel)
            item["review_only"] &= ent.review_only
            if ent.value not in item["variants"]:
                item["variants"].append(ent.value)
            location = {"path": rel, "source": source, "page": page}
            if len(item["locations"]) < 8 and location not in item["locations"]:
                item["locations"].append(location)

    def _record_excel(path: Path, rel: str) -> None:
        profiles, chunks = profile_workbook(
            path,
            rel,
            enabled_types=set(config.options.auto_detect_types),
            whitelist=config.options.whitelist,
        )
        table_columns.extend(cp.to_dict() for cp in profiles)
        for chunk in chunks:
            _record_entities(chunk, rel, source="excel")

    # 1. Scan directory names
    for idx, d_path in enumerate(dirs, start=1):
        rel = _rel_posix(d_path, source_dir)
        new_name, name_hits = _preview_name(
            d_path.name, is_dir=True, engine=engine, config=config, counter=idx
        )
        if detector is not None and config.options.rename_dirs:
            _record_entities(d_path.name, rel, source="name")
        if new_name != d_path.name or rel in detected_by_path:
            dir_previews.append(
                {
                    "path": rel,
                    "original_name": d_path.name,
                    "proposed_name": new_name,
                    "hits": name_hits,
                    "auto_entity_count": len(detected_by_path.get(rel, ())),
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
            _record_entities(f_path.stem, rel, source="name")

        content_hits: dict[str, int] = {}
        file_warnings: list[dict[str, Any]] = []
        ext = f_path.suffix.lower()
        supported = ext in SUPPORTED_EXTENSIONS

        if not supported and config.options.replace_content:
            file_warnings.append(
                {
                    "code": "unsupported_file_unscanned",
                    "message": "当前格式不支持正文识别，文件内容将原样复制",
                }
            )

        if supported and config.options.replace_content:
            try:
                if ext == ".pdf":
                    handler_res = process_pdf(
                        f_path,
                        engine,
                        config.options,
                        dry_run=True,
                        on_text=(lambda text, page, source: _record_entities(text, rel, page, source))
                        if detector is not None
                        else None,
                        on_page=None if quiet else pdf_progress("scan", rel, processed, total_items),
                    )
                else:
                    handler_res = process_document(f_path, engine, config.options, dry_run=True)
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

        # PDFs are inspected in the same pass as preview, including the image layer.
        previous_cols = len(table_columns)
        if detector is not None and config.options.replace_content and supported and ext != ".pdf":

            def inspect(path: Path) -> None:
                if path.suffix.lower() in {".xlsx", ".xlsm"}:
                    _record_excel(path, rel)
                else:
                    chunks, extract_warnings = _extract_document_text_for_auto_detect(path)
                    known = {w.get("code") for w in file_warnings}
                    file_warnings.extend(w for w in extract_warnings if w.get("code") not in known)
                    for chunk in chunks:
                        _record_entities(chunk, rel, source="ocr" if ext in IMAGE_EXTENSIONS else "text")

            try:
                if ext in LEGACY_OFFICE_EXTENSIONS:
                    with tempfile.TemporaryDirectory(prefix="fc_scan_legacy_") as tmp_dir:
                        tmp_copy = Path(tmp_dir) / f_path.name
                        shutil.copy2(f_path, tmp_copy)
                        converted_path, _ = convert_legacy_office_file(tmp_copy)
                        if converted_path is not None:
                            inspect(converted_path)
                        elif not any(
                            w["code"] == "legacy_office_converter_missing" for w in file_warnings
                        ):
                            file_warnings.append(
                                {
                                    "code": "detection_incomplete",
                                    "message": "旧版文件转换失败，未能识别正文",
                                }
                            )
                else:
                    inspect(f_path)
            except Exception:
                file_warnings.append(
                    {"code": "detection_incomplete", "message": "自动识别未完成，请手动核对文件"}
                )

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

        auto_count = len(detected_by_path.get(rel, ()))
        col_count = len(table_columns) - previous_cols
        if new_name != f_path.name or content_hits or file_warnings or auto_count or col_count:
            file_previews.append(
                {
                    "path": rel,
                    "original_name": f_path.name,
                    "proposed_name": new_name,
                    "name_changed": new_name != f_path.name,
                    "name_hits": name_hits,
                    "content_hits": content_hits,
                    "auto_entity_count": auto_count,
                    "column_count": col_count,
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
            "review_only": item["review_only"],
            "locations": item["locations"],
            **({"variants": item["variants"]} if len(item["variants"]) > 1 else {}),
        }
        for item in sorted(
            entity_agg.values(),
            key=lambda x: (x["entity_type"], -x["count"], x["value"]),
        )
    ]

    if detector is not None and "other" in config.options.auto_detect_types and rare_corpus:
        existing_vals = {item["value"] for item in detected_entities}
        rare_cands = extract_rare_term_candidates(
            rare_corpus,
            existing_vals,
            whitelist=config.options.whitelist,
        )
        detected_entities.extend(rare_cands)

    return {
        "source_dir": str(source),
        "source_revision": revision,
        "output_dir": str(config.output_dir),
        "summary": {
            "total_dirs_scanned": len(dirs),
            "total_files_scanned": len(files),
            "dirs_to_rename": sum(d["original_name"] != d["proposed_name"] for d in dir_previews),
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
