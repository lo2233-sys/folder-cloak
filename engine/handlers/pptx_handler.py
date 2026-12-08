"""PowerPoint (.pptx) handler with cross-Run replacement, GroupShape recursion, and notes."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from engine.handlers import HandlerResult
from engine.metadata import clear_pptx_metadata
from engine.protocol import TaskOptions
from engine.rules import ReplacementEngine, merge_counts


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
) -> bool:
    modified = False
    for para in text_frame.paragraphs:
        counts, changed = _replace_paragraph_runs(para, engine, dry_run)
        merge_counts(total_hits, counts)
        modified = modified or changed
    return modified


def _process_shapes(
    shapes: Iterable[Any],
    engine: ReplacementEngine,
    dry_run: bool,
    total_hits: dict[str, int],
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
                changed = _process_shapes(child_shapes, engine, dry_run, total_hits)
                modified = modified or changed

        if getattr(shape, "has_text_frame", False):
            changed = _process_text_frame(
                shape.text_frame, engine, dry_run, total_hits
            )
            modified = modified or changed

        if getattr(shape, "has_table", False):
            for row in shape.table.rows:
                for cell in row.cells:
                    changed = _process_text_frame(
                        cell.text_frame, engine, dry_run, total_hits
                    )
                    modified = modified or changed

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
        for slide in prs.slides:
            changed = _process_shapes(slide.shapes, engine, dry_run, result.hits)
            modified = modified or changed

            if slide.has_notes_slide:
                notes_slide = slide.notes_slide
                if notes_slide.notes_text_frame is not None:
                    changed = _process_text_frame(
                        notes_slide.notes_text_frame, engine, dry_run, result.hits
                    )
                    modified = modified or changed
                # Also inspect any extra shapes/tables on the notes slide
                changed = _process_shapes(
                    [
                        s
                        for s in notes_slide.shapes
                        if not (
                            getattr(s, "has_text_frame", False)
                            and s.text_frame == notes_slide.notes_text_frame
                        )
                    ],
                    engine,
                    dry_run,
                    result.hits,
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

    return result
