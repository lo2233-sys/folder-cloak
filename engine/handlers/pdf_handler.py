"""PDF (.pdf) handler using PyMuPDF physical text & image-pixel redaction and scanned-page detection."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from pathlib import Path

import pymupdf

from engine.handlers import HandlerResult
from engine.handlers.pdf_text import native_page_text, ocr_page_text
from engine.metadata import clear_pdf_metadata
from engine.protocol import TaskOptions
from engine.rules import ReplacementEngine, merge_counts


def _is_ascii(text: str) -> bool:
    try:
        text.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def _add_safe_redaction(
    page: pymupdf.Page,
    rect: pymupdf.Rect,
    replace_text: str,
    fallback_text: str,
) -> None:
    """Add a physical redaction annotation with CJK-safe font handling."""
    if not replace_text:
        page.add_redact_annot(rect, text="", fill=(0, 0, 0))
        return

    if _is_ascii(replace_text):
        page.add_redact_annot(
            rect,
            text=replace_text,
            fontname="helv",
            fontsize=0,
            fill=(0, 0, 0),
            text_color=(1, 1, 1),
        )
        return

    # For non-ASCII/CJK replacement text, try MuPDF's built-in china-s font;
    # fall back to ASCII mask (e.g. '***') if rendering is unsupported.
    try:
        page.add_redact_annot(
            rect,
            text=replace_text,
            fontname="china-s",
            fontsize=0,
            fill=(0, 0, 0),
            text_color=(1, 1, 1),
        )
    except Exception:
        page.add_redact_annot(
            rect,
            text=fallback_text,
            fontname="helv",
            fontsize=0,
            fill=(0, 0, 0),
            text_color=(1, 1, 1),
        )


def _normalize_ws(text: str) -> str:
    return " ".join(text.split())


def _filter_case_sensitive_rects(
    page: pymupdf.Page,
    rects: list[pymupdf.Rect],
    needle: str,
) -> list[pymupdf.Rect]:
    """Filter PyMuPDF search_for rects with case-sensitive verification,
    properly handling multi-line wrapped phrases split across consecutive rects.
    """
    if not rects:
        return []
    needle_norm = _normalize_ws(needle)
    snippets = [_normalize_ws(page.get_text("text", clip=r) or "") for r in rects]

    matched_indices: set[int] = set()
    n = len(rects)
    i = 0
    while i < n:
        if needle in snippets[i] or (needle_norm and needle_norm in snippets[i]):
            matched_indices.add(i)
            i += 1
            continue

        # Try combining consecutive rects (wrapped phrase across 2..6 lines)
        found_span = False
        combined = snippets[i]
        for j in range(i + 1, min(n, i + 6)):
            combined_space = _normalize_ws(combined + " " + snippets[j])
            combined_tight = combined + snippets[j]
            if (
                needle in combined_space
                or (needle_norm and needle_norm in combined_space)
                or needle in combined_tight
            ):
                for k in range(i, j + 1):
                    matched_indices.add(k)
                i = j + 1
                found_span = True
                break
            combined = combined_space
            if len(combined) > len(needle_norm) + 40:
                break
        if not found_span:
            i += 1

    return [rects[idx] for idx in sorted(matched_indices)]


TextConsumer = Callable[[str, int | None, str], None]


def _process_fields(
    page: pymupdf.Page, page_idx: int, engine: ReplacementEngine,
    result: HandlerResult, dry_run: bool, on_text: TextConsumer | None,
) -> bool:
    changed = False
    doc = page.parent
    for field in page.widgets() or ():
        if field.field_type not in (
            pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.PDF_WIDGET_TYPE_COMBOBOX,
            pymupdf.PDF_WIDGET_TYPE_LISTBOX,
        ):
            continue
        label = field.field_label or field.field_name or ""
        value = str(field.field_value or "")
        if on_text and value:
            on_text(f"{label}：{value}", page_idx, "field")
        replacement, hits = engine.replace_text(value)
        merge_counts(result.hits, hits)
        try:
            if field.field_type != pymupdf.PDF_WIDGET_TYPE_TEXT:
                # Choice lists can hold original values even after editing the selection.
                if hits or on_text or value:
                    result.warnings.append({
                        "code": "pdf_choice_review", "page": page_idx,
                        "message": f"第 {page_idx} 页含下拉或列表选项，选项内容需要手动核对",
                    })
                continue
            if hits and not dry_run and replacement != value:
                field.field_value = replacement
                field.update()
                changed = True
            # A form reset can otherwise reveal a second copy of the value.
            xref = field.xref
            seen = set()
            while xref and xref not in seen:
                seen.add(xref)
                kind, default = doc.xref_get_key(xref, "DV")
                if kind == "string" and default:
                    if on_text and default != value:
                        on_text(f"{label}：{default}", page_idx, "field")
                    new_default, counts = engine.replace_text(default)
                    if default != value:
                        merge_counts(result.hits, counts)
                    if not dry_run and counts and new_default != default:
                        doc.xref_set_key(xref, "DV", pymupdf.get_pdf_str(new_default))
                        changed = True
                parent_kind, ref = doc.xref_get_key(xref, "Parent")
                xref = int(ref.split()[0]) if parent_kind == "xref" else 0
        except Exception:
            result.warnings.append({
                "code": "pdf_field_review", "page": page_idx,
                "message": f"第 {page_idx} 页有表单内容无法完整处理，请核对字段值和默认值",
            })
    return changed


def process_pdf(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
    on_text: TextConsumer | None = None,
    on_page: Callable[[int, int], None] | None = None,
) -> HandlerResult:
    result = HandlerResult()
    doc = pymupdf.open(str(file_path))

    try:
        any_redacted = False

        for page_idx, page in enumerate(doc, start=1):
            if on_page:
                on_page(page_idx, len(doc))
            native = native_page_text(page)
            extracted_text = native.text.strip()
            if on_text and extracted_text:
                on_text(native.text, page_idx, "pdf")
            ocr = None
            status = None
            if options.replace_content and (engine.has_rules or on_text or options.auto_detect):
                try:
                    ocr, status = ocr_page_text(page, native)
                except Exception:
                    status = "pdf_ocr_error"
                if on_text and ocr:
                    on_text(ocr.text, page_idx, "ocr")
            if status:
                detail = {
                    "pdf_ocr_unavailable": "系统离线文字识别不可用，图片内容未检查，请手动核对",
                    "pdf_ocr_error": "图片文字识别失败，请手动核对图片区域",
                    "pdf_ocr_empty": "没有从图片中读到文字，请核对是否有遗漏",
                    "pdf_ocr_review": "已用离线识别读取图片，手写字、模糊字和遮盖范围仍需核对",
                }[status]
                result.warnings.append({"code": status, "message": f"第 {page_idx} 页{detail}", "page": page_idx})
            if len(extracted_text) < options.scanned_pdf_min_chars and (not status or not page.get_image_info()):
                result.warnings.append({
                    "code": "pdf_suspected_scan",
                    "message": f"第 {page_idx} 页文字很少，请核对是否有未识别的内容",
                    "page": page_idx,
                    "char_count": len(extracted_text),
                })

            claimed_rects: list[pymupdf.Rect] = []

            def claim(rects: list[pymupdf.Rect], find: str, replace: str) -> None:
                # Avoid drawing over an earlier hit or redacting twice when a
                # native text layer is present on a scan.
                fresh = [
                    rect for rect in rects if not any(
                        (rect & prior).get_area() > rect.get_area() * 0.5
                        for prior in claimed_rects
                    )
                ]
                if not fresh:
                    return
                claimed_rects.extend(fresh)
                result.hits[find] = result.hits.get(find, 0) + 1
                if not dry_run:
                    for index, rect in enumerate(fresh):
                        _add_safe_redaction(page, rect, replace if index == 0 else "", options.pdf_redact_fallback)

            if options.replace_content and engine.has_rules:
                for layer in (native, ocr):
                    if layer is None:
                        continue
                    for match, boxes in layer.matches(engine):
                        claim(boxes, match.rule_find, match.replacement)

                # MuPDF additionally understands manual phrases wrapped across
                # lines, and hyphenation that does not appear in a literal match.
                for rule in engine.rules:
                    if not native.text or (not any(c.isspace() for c in rule.find) and "-\n" not in native.text):
                        continue
                    if page.annot_xrefs() and _normalize_ws(rule.find).lower() not in _normalize_ws(native.text).lower():
                        continue
                    rects = page.search_for(rule.find)
                    if rule.case_sensitive:
                        rects = _filter_case_sensitive_rects(page, rects, rule.find)
                    for rect in rects:
                        claim([rect], rule.find, rule.replace)

            if claimed_rects and not dry_run:
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
                any_redacted = True

            if options.replace_content and _process_fields(page, page_idx, engine, result, dry_run, on_text):
                any_redacted = True

            # Process PDF annotations (sticky notes, FreeText, popups, stamps) & URI links
            if options.replace_content or options.clear_metadata:
                annot = page.first_annot
                while annot is not None:
                    next_annot = annot.next
                    info = dict(annot.info or {})
                    annot_changed = False
                    for field_key in ("content", "subject", "title"):
                        val = info.get(field_key) or ""
                        if not val:
                            continue
                        if on_text:
                            on_text(val, page_idx, "annotation")
                        if options.replace_content and engine.has_rules:
                            new_val, counts = engine.replace_text(val)
                            if counts:
                                for rk, rv in counts.items():
                                    result.hits[rk] = result.hits.get(rk, 0) + rv
                                if not dry_run and new_val != val:
                                    info[field_key] = new_val
                                    annot_changed = True
                        if field_key == "title" and options.clear_metadata and not dry_run and info.get("title"):
                            info["title"] = ""
                            annot_changed = True
                    if annot_changed and not dry_run:
                        try:
                            annot.set_info(info)
                            annot.update()
                            any_redacted = True
                        except Exception:
                            result.warnings.append(
                                {
                                    "code": "pdf_annotation_review",
                                    "message": f"第 {page_idx} 页存在无法自动更新的 PDF 批注，请人工复核",
                                    "page": page_idx,
                                }
                            )
                    annot = next_annot

                if options.replace_content and (engine.has_rules or on_text):
                    for link in page.get_links() or []:
                        uri = link.get("uri")
                        if isinstance(uri, str) and uri:
                            if on_text:
                                on_text(uri, page_idx, "link")
                            new_uri, counts = engine.replace_text(uri)
                            if counts:
                                for rk, rv in counts.items():
                                    result.hits[rk] = result.hits.get(rk, 0) + rv
                                if not dry_run and new_uri != uri:
                                    link["uri"] = new_uri
                                    try:
                                        page.update_link(link)
                                        any_redacted = True
                                    except Exception:
                                        result.warnings.append({
                                            "code": "pdf_link_review", "page": page_idx,
                                            "message": f"第 {page_idx} 页链接未能更新，请人工核对",
                                        })

        # Process PDF Bookmarks / Table of Contents (outlines)
        if options.replace_content and (engine.has_rules or on_text):
            toc = doc.get_toc(simple=False)
            if toc:
                toc_changed = False
                new_toc = []
                for entry in toc:
                    entry_copy = list(entry)
                    title = str(entry_copy[1] or "")
                    if title:
                        if on_text:
                            on_text(title, entry_copy[2] if entry_copy[2] > 0 else None, "bookmark")
                        new_title, counts = engine.replace_text(title)
                        if counts:
                            for rk, rv in counts.items():
                                result.hits[rk] = result.hits.get(rk, 0) + rv
                            if not dry_run and new_title != title:
                                entry_copy[1] = new_title
                                toc_changed = True
                    new_toc.append(entry_copy)
                if toc_changed and not dry_run:
                    doc.set_toc(new_toc)
                    any_redacted = True

        # Inspect PDF embedded file attachments: redact keys/filenames/descriptions and ALWAYS warn for review
        emb_names = list(doc.embfile_names() or [])
        if emb_names:
            for emb_name in emb_names:
                try:
                    emb_info = doc.embfile_info(emb_name) or {}
                except Exception:
                    emb_info = {}
                emb_filename = str(emb_info.get("filename") or emb_name)
                emb_desc = str(emb_info.get("desc") or "")
                if on_text:
                    for field in dict.fromkeys((emb_name, emb_filename, emb_desc)):
                        if field:
                            on_text(field, None, "attachment")
                new_key = emb_name
                new_fname = emb_filename
                new_desc = emb_desc
                emb_meta_changed = False
                if options.replace_content and engine.has_rules:
                    nk, c0 = engine.replace_text(emb_name)
                    if c0:
                        for rk, rv in c0.items():
                            result.hits[rk] = result.hits.get(rk, 0) + rv
                        if not dry_run and nk and nk != emb_name:
                            new_key = nk
                            emb_meta_changed = True
                    nf, c1 = engine.replace_text(emb_filename)
                    if c1:
                        for rk, rv in c1.items():
                            result.hits[rk] = result.hits.get(rk, 0) + rv
                        if not dry_run and nf != emb_filename:
                            new_fname = nf
                            emb_meta_changed = True
                    nd, c2 = engine.replace_text(emb_desc)
                    if c2:
                        for rk, rv in c2.items():
                            result.hits[rk] = result.hits.get(rk, 0) + rv
                        if not dry_run and nd != emb_desc:
                            new_desc = nd
                            emb_meta_changed = True
                if emb_meta_changed and not dry_run:
                    try:
                        if new_key != emb_name:
                            raw_buf = doc.embfile_get(emb_name)
                            doc.embfile_del(emb_name)
                            doc.embfile_add(
                                new_key,
                                raw_buf,
                                filename=new_fname,
                                ufilename=new_fname,
                                desc=new_desc,
                            )
                        else:
                            doc.embfile_upd(
                                emb_name,
                                filename=new_fname,
                                ufilename=new_fname,
                                desc=new_desc,
                            )
                        any_redacted = True
                    except Exception:
                        pass
            result.warnings.append(
                {
                    "code": "pdf_embedded_attachment_review",
                    "message": f"PDF 包含 {len(emb_names)} 个内嵌附件，附件内部内容未自动脱敏，外发前请人工复核或移除",
                }
            )

        result.modified = any_redacted

        if not dry_run:
            if options.clear_metadata:
                meta_changed = clear_pdf_metadata(doc)
                result.metadata_cleared = True
                if meta_changed:
                    result.modified = True

            if result.modified or result.metadata_cleared:
                # Save to a temporary file in the same directory and atomically replace,
                # using garbage=4 & clean=True so redacted text/image objects are purged completely.
                fd, tmp_name = tempfile.mkstemp(
                    suffix=".pdf", dir=str(file_path.parent)
                )
                os.close(fd)
                tmp_path = Path(tmp_name)
                try:
                    doc.save(
                        str(tmp_path),
                        garbage=4,
                        deflate=True,
                        clean=True,
                    )
                    doc.close()
                    os.replace(tmp_path, file_path)
                except Exception:
                    if tmp_path.exists():
                        tmp_path.unlink(missing_ok=True)
                    raise
    finally:
        if not doc.is_closed:
            doc.close()

    return result
