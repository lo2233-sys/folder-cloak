"""Position-preserving text for PDF detection, preview and physical redaction."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import pymupdf as fitz

from engine.handlers import image_handler
from engine.rules import ReplacementEngine, TextMatch


@dataclass
class Run:
    text: str
    box: fitz.Rect
    glyphs: list[tuple[float, float, float, float]] | None = None
    ocr: image_handler.OcrLine | None = None


@dataclass
class PageText:
    text: str
    runs: list[tuple[int, Run]]
    unreadable: bool = False
    # Map image pixels to unrotated page points, including cropped/rotated pages.
    to_page: fitz.Matrix | None = None
    size: tuple[int, int] = (0, 0)

    def matches(self, engine: ReplacementEngine) -> Iterator[tuple[TextMatch, list[fitz.Rect]]]:
        cursor = 0
        for match in engine.find_matches(self.text):
            while cursor < len(self.runs):
                start, run = self.runs[cursor]
                if start + len(run.text) > match.start:
                    break
                cursor += 1
            rects = []
            i = cursor
            while i < len(self.runs):
                start, run = self.runs[i]
                if start >= match.end:
                    break
                i += 1
                a = max(0, match.start - start)
                b = min(len(run.text), match.end - start)
                if not run.text[a:b].strip():
                    continue
                if run.ocr is not None and self.to_page is not None:
                    box = image_handler._redaction_box_for_match(run.ocr, a, b, *self.size)
                    rect = fitz.Rect(box) * self.to_page
                else:
                    rect = fitz.Rect()
                    for glyph in (run.glyphs or [])[a:b]:
                        rect |= fitz.Rect(glyph)
                if not rect.is_empty:
                    rects.append(rect)
            if rects:
                yield match, rects


def _in_reading_order(runs: list[Run]) -> PageText:
    """Join neighbouring fragments on a baseline, preserving table columns."""
    rows: list[list[Run]] = []
    for run in sorted(runs, key=lambda r: r.box.y0 + r.box.y1):
        if rows:
            last = rows[-1][0].box
            overlap = min(last.y1, run.box.y1) - max(last.y0, run.box.y0)
            if overlap > min(last.height, run.box.height) * 0.55:
                rows[-1].append(run)
                continue
        rows.append([run])

    parts: list[str] = []
    indices: list[tuple[int, Run]] = []
    offset = 0
    for row in rows:
        prev = None
        for run in sorted(row, key=lambda r: r.box.x0):
            sep = "\n" if parts else ""
            if prev:
                gap = (run.box.x0 - prev.x1) / max(1, run.box.height)
                sep = "\t" if gap > 1.1 else (" " if gap > 0.18 else "")
            indices.append((offset + len(sep), run))
            parts.extend([sep, run.text])
            offset += len(sep) + len(run.text)
            prev = run.box
    return PageText("".join(parts), indices)


def native_page_text(page: fitz.Page) -> PageText:
    # Exclude binary image data. Some exported PDFs draw every letter in
    # its own span, or even write table cells in column-major order.
    flags = fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES
    # Unknown glyph IDs are not Unicode text. Request a replacement character
    # so that fonts without a Unicode map trigger image recognition instead.
    flags &= ~getattr(fitz, "TEXT_USE_CID_FOR_UNKNOWN_UNICODE", 0)
    if page.annot_xrefs():
        # Editable fields and annotations have independent appearance streams.
        # Read their actual values in the handler rather than masking a copy of
        # their appearance underneath the still-readable field.
        rotation = page.rotation
        try:
            if rotation:
                page.set_rotation(0)
            display = page.get_displaylist(annots=False)
            text_page = display.get_textpage(flags=flags)
            if not isinstance(text_page, fitz.TextPage):
                text_page = fitz.TextPage(text_page)
            raw = text_page.extractRAWDICT()
        finally:
            if rotation:
                page.set_rotation(rotation)
    else:
        raw = page.get_text("rawdict", flags=flags)
    runs = []
    unreadable = False
    for block in raw["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                # Symbol and Wingdings intentionally map mathematical symbols
                # and bullets to private-use codepoints. Their presence does
                # not imply the page is a failed text extraction.
                font = span.get("font", "").split("+")[-1].lower()
                if font.startswith(("symbol", "wingdings", "webdings", "mtextra")):
                    continue
                private = sum("\ue000" <= ch["c"] <= "\uf8ff" for ch in span["chars"])
                if private >= 2:
                    unreadable = True
            chars = [c for span in line["spans"] for c in span["chars"]]
            text = "".join(c["c"] for c in chars)
            if text.strip():
                boxes = [c["bbox"] for c in chars for _ in c["c"]]
                runs.append(Run(text, fitz.Rect(line["bbox"]), glyphs=boxes))
    layout = _in_reading_order(runs)
    layout.unreadable = unreadable
    return layout


def ocr_page_text(page: fitz.Page, native: PageText) -> tuple[PageText | None, str | None]:
    """Read text in images even when a page already has a title, footer or text layer."""
    areas = [fitz.Rect(img["bbox"]) for img in page.get_image_info()]
    areas = [area for area in areas if area.width >= 12 and area.height >= 4]
    bad_text = native.unreadable or "\ufffd" in native.text or "\x00" in native.text
    outlines = not native.text.strip() and bool(page.get_drawings())
    if not (areas or bad_text or outlines):
        return None, None

    # Bound memory and stay below the system OCR dimension limit on large plans.
    scale = min(3.0, 3600.0 / max(page.rect.width, page.rect.height, 1))
    matrix = fitz.Matrix(scale, scale)
    pix = page.get_pixmap(matrix=matrix, alpha=False, annots=False)
    to_page = fitz.Matrix(1, 0, 0, 1, pix.x, pix.y) * ~matrix * page.derotation_matrix
    with tempfile.TemporaryDirectory(prefix="fc_pdf_") as directory:
        path = Path(directory) / "page.png"
        pix.save(str(path))
        lines = image_handler.recognize_image_text(path, pix.width, pix.height)
    if lines is None:
        return None, "pdf_ocr_unavailable"
    runs = []
    mirrored = False
    for line in lines:
        if not line.text.strip():
            continue
        rect = fitz.Rect(line.box) * to_page
        if areas and not bad_text and not any(rect.intersects(a) for a in areas):
            continue
        # Hidden search layers often mirror the scanned page. Redacting a
        # native hit already removes the image pixels at the same coordinates.
        same_place = "".join(r.text for _, r in native.runs if rect.intersects(r.box))
        if "".join(line.text.split()) in "".join(same_place.split()):
            mirrored = True
            continue
        runs.append(Run(line.text, rect, ocr=line))
    if not runs:
        return None, None if mirrored else "pdf_ocr_empty"
    layout = _in_reading_order(runs)
    layout.to_page = to_page
    layout.size = pix.width, pix.height
    return layout, "pdf_ocr_review"
