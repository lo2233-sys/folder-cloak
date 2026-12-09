"""PowerPoint (.pptx) handler with cross-Run replacement, GroupShape recursion, charts, and notes."""

from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Iterable

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from engine.handlers import HandlerResult
from engine.metadata import clear_pptx_metadata
from engine.protocol import TaskOptions
from engine.rules import ReplacementEngine, merge_counts

_A_T = "{http://schemas.openxmlformats.org/drawingml/2006/main}t"
_C_V = "{http://schemas.openxmlformats.org/drawingml/2006/chart}v"
_C_NUM_CACHE = "{http://schemas.openxmlformats.org/drawingml/2006/chart}numCache"
_C_NUM_LIT = "{http://schemas.openxmlformats.org/drawingml/2006/chart}numLit"


def _replace_paragraph_runs(
    paragraph: Any,
    engine: ReplacementEngine,
    dry_run: bool,
) -> tuple[dict[str, int], bool]:
    runs = list(paragraph.runs)
    if not runs:
        # Fallback for paragraphs without explicit run objects.
        raw_text = paragraph.text or ""
        if not raw_text:
            return {}, False
        new_text, counts = engine.replace_text(raw_text)
        if not counts:
            return {}, False
        if not dry_run:
            paragraph.text = new_text
        return counts, not dry_run

    run_texts = [r.text or "" for r in runs]
    full_text = "".join(run_texts)
    if not full_text:
        return {}, False

    matches = engine.find_matches(full_text)
    if not matches:
        return {}, False

    counts: dict[str, int] = {}
    for m in matches:
        counts[m.rule_find] = counts.get(m.rule_find, 0) + 1

    if dry_run:
        return counts, False

    spans: list[tuple[int, int]] = []
    pos = 0
    for txt in run_texts:
        spans.append((pos, pos + len(txt)))
        pos += len(txt)

    for m in reversed(matches):
        overlapping = [
            idx
            for idx, (r_start, r_end) in enumerate(spans)
            if r_end > m.start and r_start < m.end
        ]
        if not overlapping:
            continue

        first_idx = overlapping[0]
        last_idx = overlapping[-1]
        first_start, _ = spans[first_idx]
        prefix = run_texts[first_idx][: m.start - first_start]

        if first_idx == last_idx:
            suffix = run_texts[first_idx][m.end - first_start :]
            run_texts[first_idx] = prefix + m.replacement + suffix
        else:
            last_start, _ = spans[last_idx]
            suffix = run_texts[last_idx][m.end - last_start :]
            run_texts[first_idx] = prefix + m.replacement
            for mid_idx in overlapping[1:-1]:
                run_texts[mid_idx] = ""
            run_texts[last_idx] = suffix

    for run, new_text in zip(runs, run_texts):
        if (run.text or "") != new_text:
            run.text = new_text

    return counts, True


def _process_text_frame(
    text_frame: Any,
    engine: ReplacementEngine,
    dry_run: bool,
    total_hits: dict[str, int],
    visited_txbodies: set[Any],
) -> bool:
    tx_body = getattr(text_frame, "_txBody", None)
    if tx_body is not None:
        if tx_body in visited_txbodies:
            return False
        visited_txbodies.add(tx_body)

    modified = False
    for para in text_frame.paragraphs:
        counts, changed = _replace_paragraph_runs(para, engine, dry_run)
        merge_counts(total_hits, counts)
        modified = modified or changed
    return modified


def _process_chart(
    chart: Any,
    engine: ReplacementEngine,
    dry_run: bool,
    total_hits: dict[str, int],
    visited_txbodies: set[Any],
) -> bool:
    """Replace sensitive text in PPT chart titles, series names, and category labels."""
    modified = False
    chart_space = getattr(chart, "_chartSpace", None)
    if chart_space is None:
        return False

    # 1. Chart title rich text frame (if present)
    try:
        if chart.has_title and chart.chart_title.has_text_frame:
            changed = _process_text_frame(
                chart.chart_title.text_frame,
                engine,
                dry_run,
                total_hits,
                visited_txbodies,
            )
            modified = modified or changed
    except Exception:
        pass

    # 2. Traverse chart XML for remaining <a:t> (axis titles, labels) and string <c:v> (series/categories)
    def _walk(node: Any, in_numeric: bool = False) -> None:
        nonlocal modified
        for child in node:
            if child in visited_txbodies:
                continue
            tag = child.tag
            if tag in (_C_NUM_CACHE, _C_NUM_LIT):
                _walk(child, in_numeric=True)
                continue
            if tag == _A_T or (tag == _C_V and not in_numeric):
                raw = child.text or ""
                if raw:
                    new_val, counts = engine.replace_text(raw)
                    if counts:
                        merge_counts(total_hits, counts)
                        if not dry_run and new_val != raw:
                            child.text = new_val
                            modified = True
            else:
                _walk(child, in_numeric=in_numeric)

    _walk(chart_space)
    return modified


def _process_shapes(
    shapes: Iterable[Any],
    engine: ReplacementEngine,
    dry_run: bool,
    total_hits: dict[str, int],
    visited_txbodies: set[Any],
) -> bool:
    modified = False
    for shape in shapes:
        # Recursively descend into GroupShapes
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP or hasattr(shape, "shapes"):
            try:
                child_shapes = shape.shapes
            except Exception:
                child_shapes = None
            if child_shapes is not None:
                changed = _process_shapes(
                    child_shapes, engine, dry_run, total_hits, visited_txbodies
                )
                modified = modified or changed

        if getattr(shape, "has_text_frame", False):
            changed = _process_text_frame(
                shape.text_frame, engine, dry_run, total_hits, visited_txbodies
            )
            modified = modified or changed

        if getattr(shape, "has_table", False):
            for row in shape.table.rows:
                for cell in row.cells:
                    changed = _process_text_frame(
                        cell.text_frame, engine, dry_run, total_hits, visited_txbodies
                    )
                    modified = modified or changed

        if getattr(shape, "has_chart", False):
            try:
                changed = _process_chart(
                    shape.chart, engine, dry_run, total_hits, visited_txbodies
                )
                modified = modified or changed
            except Exception:
                pass

    return modified


def process_pptx(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
) -> HandlerResult:
    prs = Presentation(str(file_path))
    result = HandlerResult()

    if options.replace_content and engine.has_rules:
        modified = False
        visited_txbodies: set[Any] = set()
        for slide in prs.slides:
            changed = _process_shapes(
                slide.shapes, engine, dry_run, result.hits, visited_txbodies
            )
            modified = modified or changed

            if slide.has_notes_slide:
                notes_slide = slide.notes_slide
                if notes_slide.notes_text_frame is not None:
                    changed = _process_text_frame(
                        notes_slide.notes_text_frame,
                        engine,
                        dry_run,
                        result.hits,
                        visited_txbodies,
                    )
                    modified = modified or changed
                # Process any other shapes/tables on the notes slide; visited_txbodies
                # guarantees the main notes_text_frame is never processed twice.
                changed = _process_shapes(
                    notes_slide.shapes,
                    engine,
                    dry_run,
                    result.hits,
                    visited_txbodies,
                )
                modified = modified or changed

        # Also process Slide Masters and Slide Layouts (e.g. confidential footers/headers)
        for master in prs.slide_masters:
            changed = _process_shapes(
                master.shapes, engine, dry_run, result.hits, visited_txbodies
            )
            modified = modified or changed
            for layout in master.slide_layouts:
                changed = _process_shapes(
                    layout.shapes, engine, dry_run, result.hits, visited_txbodies
                )
                modified = modified or changed

        result.modified = modified

    if not dry_run:
        if options.clear_metadata:
            meta_changed = clear_pptx_metadata(prs)
            result.metadata_cleared = True
            if meta_changed:
                result.modified = True
        if result.modified or result.metadata_cleared:
            prs.save(str(file_path))

    # Post-pass: redact embedded chart workbooks (ppt/embeddings/*.xlsx) and warn on other embeddings
    if options.replace_content or options.clear_metadata:
        _process_pptx_embeddings(file_path, engine, options, dry_run, result)

    return result


def _process_pptx_embeddings(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool,
    result: HandlerResult,
) -> None:
    """Redact embedded Excel workbooks (e.g. chart data) inside ppt/embeddings/."""
    if not zipfile.is_zipfile(file_path):
        return
    from engine.handlers.xlsx_handler import process_xlsx

    updates: dict[str, bytes] = {}
    unscanned: list[str] = []

    with zipfile.ZipFile(file_path, "r") as zin:
        embed_names = [n for n in zin.namelist() if n.startswith("ppt/embeddings/") and not n.endswith("/")]
        if not embed_names:
            return
        with tempfile.TemporaryDirectory(prefix="fc_ppt_emb_") as tmp_dir:
            tmp_root = Path(tmp_dir)
            for idx, name in enumerate(embed_names):
                ext = Path(name).suffix.lower()
                if ext in {".xlsx", ".xlsm"}:
                    tmp_wb = tmp_root / f"emb_{idx}{ext}"
                    tmp_wb.write_bytes(zin.read(name))
                    try:
                        emb_res = process_xlsx(tmp_wb, engine, options, dry_run=dry_run)
                        merge_counts(result.hits, emb_res.hits)
                        result.warnings.extend(emb_res.warnings)
                        if not dry_run and (emb_res.modified or emb_res.metadata_cleared):
                            updates[name] = tmp_wb.read_bytes()
                    except Exception:
                        unscanned.append(Path(name).name)
                else:
                    unscanned.append(Path(name).name)

    if unscanned:
        result.warnings.append(
            {
                "code": "pptx_embedded_object_unscanned",
                "message": f"PPT 内嵌对象无法自动脱敏，外发前请人工复核: {', '.join(unscanned)}",
            }
        )

    if updates and not dry_run:
        fd, tmp_name = tempfile.mkstemp(suffix=file_path.suffix, dir=str(file_path.parent))
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            with zipfile.ZipFile(file_path, "r") as zin, zipfile.ZipFile(
                tmp_path, "w", compression=zipfile.ZIP_DEFLATED
            ) as zout:
                for info in zin.infolist():
                    data = updates.get(info.filename, zin.read(info.filename))
                    zout.writestr(info, data)
            os.replace(tmp_path, file_path)
            result.modified = True
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
