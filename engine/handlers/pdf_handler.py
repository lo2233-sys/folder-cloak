"""PDF (.pdf) handler using PyMuPDF physical text & image-pixel redaction and scanned-page detection."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pymupdf

from engine.handlers import HandlerResult
from engine.metadata import clear_pdf_metadata
from engine.protocol import TaskOptions
from engine.rules import ReplacementEngine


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


def process_pdf(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
) -> HandlerResult:
    result = HandlerResult()
    doc = pymupdf.open(str(file_path))

    try:
        any_redacted = False

        for page_idx, page in enumerate(doc, start=1):
            extracted_text = (page.get_text("text") or "").strip()
            if len(extracted_text) < options.scanned_pdf_min_chars:
                result.warnings.append(
                    {
                        "code": "pdf_suspected_scan",
                        "message": (
                            f"第 {page_idx} 页可提取文本极少（{len(extracted_text)} 字符），"
                            "疑似扫描件需人工复核"
                        ),
                        "page": page_idx,
                        "char_count": len(extracted_text),
                    }
                )

            if not (options.replace_content and engine.has_rules):
                continue

            page_has_annot = False
            claimed_rects: list[pymupdf.Rect] = []
            for rule in engine.rules:
                rects = page.search_for(rule.find)
                if not rects:
                    continue

                # Filter out sub-rects already claimed by a longer, higher-priority rule
                unclaimed: list[pymupdf.Rect] = [
                    r
                    for r in rects
                    if not any(
                        r.intersects(c)
                        and r.get_area() > 0
                        and (r & c).get_area() / r.get_area() > 0.5
                        for c in claimed_rects
                    )
                ]
                if not unclaimed:
                    continue

                if rule.case_sensitive:
                    matched_rects = _filter_case_sensitive_rects(
                        page, unclaimed, rule.find
                    )
                else:
                    matched_rects = unclaimed

                if not matched_rects:
                    continue

                claimed_rects.extend(matched_rects)
                result.hits[rule.find] = result.hits.get(rule.find, 0) + len(
                    matched_rects
                )

                if not dry_run:
                    for r in matched_rects:
                        _add_safe_redaction(
                            page,
                            r,
                            rule.replace,
                            options.pdf_redact_fallback,
                        )
                    page_has_annot = True

            if page_has_annot and not dry_run:
                # Physically erase underlying text characters AND overlapping raster image pixels
                # so OCR-layered scanned PDFs cannot leak the original image bytes!
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
                any_redacted = True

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
