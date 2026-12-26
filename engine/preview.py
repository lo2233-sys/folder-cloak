"""Read one page of a selected local PDF, returning a bitmap and normalized highlights."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import pymupdf as fitz

from engine.handlers.pdf_text import native_page_text, ocr_page_text
from engine.protocol import ReplacementRule
from engine.rules import ReplacementEngine


def _selected_pdf(source: Path, relative: str) -> Path:
    if not relative or Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("预览路径必须是当前任务中的 PDF 文件。")
    root = source.resolve() if source.is_dir() else source.resolve().parent
    selected = (root / relative).resolve()
    if not selected.is_relative_to(root) or (not source.is_dir() and selected != source.resolve()):
        raise ValueError("不能预览所选范围以外的文件。")
    if selected.suffix.lower() != ".pdf" or not selected.is_file():
        raise ValueError("没有找到对应的 PDF 原件。")
    return selected


def preview_page(payload: dict[str, Any]) -> dict[str, Any]:
    path = _selected_pdf(Path(payload["source_dir"]), payload["path"])
    number = int(payload.get("page") or 1)
    requested = payload.get("targets", [])
    with fitz.open(path) as doc:
        if not 1 <= number <= len(doc):
            raise ValueError("页码超出原文件范围，请重新扫描。")
        page = doc[number - 1]
        bounds = page.rect
        scale = min(2.5, 2000 / max(bounds.width, bounds.height, 1))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)

        def normalize(rect: fitz.Rect) -> list[float]:
            r = (rect * page.rotation_matrix) & bounds
            return [
                round(v, 6)
                for v in (
                    r.x0 / bounds.width,
                    r.y0 / bounds.height,
                    r.width / bounds.width,
                    r.height / bounds.height,
                )
            ]

        marks: dict[str, list[list[float]]] = {}
        native = native_page_text(page)
        for kind in ("pdf", "ocr"):
            lookups = {
                (int(t["offset"]), t["match"]): str(t["id"])
                for t in requested
                if t["source"] == kind and t.get("match")
            }
            if not lookups:
                continue
            layer = native if kind == "pdf" else ocr_page_text(page, native)[0]
            if layer is None:
                continue
            needles = dict.fromkeys(value for _, value in lookups)
            matcher = ReplacementEngine([ReplacementRule(v, "", True) for v in needles])
            for match, boxes in layer.matches(matcher):
                target = lookups.get((match.start, match.matched))
                if target is not None:
                    marks[target] = [normalize(box) for box in boxes]

        for target in requested:
            kind, value = target["source"], target["match"]
            if kind == "field":
                marks[str(target["id"])] = [
                    normalize(w.rect) for w in page.widgets() if value in str(w.field_value or "")
                ]
            elif kind == "annotation":
                marks[str(target["id"])] = [
                    normalize(a.rect)
                    for a in page.annots()
                    if any(value in str(a.info.get(k) or "") for k in ("title", "subject", "content"))
                ]
            elif kind == "link":
                marks[str(target["id"])] = [
                    normalize(link["from"]) for link in page.get_links() if value in link.get("uri", "")
                ]
        return {
            "page": number,
            "pages": len(doc),
            "width": pix.width,
            "height": pix.height,
            "image": "data:image/jpeg;base64,"
            + base64.b64encode(pix.tobytes("jpeg", jpg_quality=90)).decode("ascii"),
            "marks": marks,
        }
