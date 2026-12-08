"""Word (.docx) handler with cross-Run replacement preserving formatting."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from docx import Document
from docx.oxml.ns import qn

from engine.handlers import HandlerResult
from engine.metadata import clear_docx_metadata
from engine.protocol import TaskOptions
from engine.rules import ReplacementEngine, merge_counts


def _replace_runs_in_place(
    runs: list[Any],
    engine: ReplacementEngine,
    dry_run: bool,
) -> tuple[dict[str, int], bool]:
    """Replace matches across fragmented runs while preserving per-run styling."""
    if not runs:
        return {}, False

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

    # Build character offsets for each run.
    spans: list[tuple[int, int]] = []
    pos = 0
    for txt in run_texts:
        spans.append((pos, pos + len(txt)))
        pos += len(txt)

    # Apply replacements from right to left so earlier offsets remain valid.
    for m in reversed(matches):
        overlapping: list[int] = [
            idx
            for idx, (r_start, r_end) in enumerate(spans)
            if r_end > m.start and r_start < m.end
        ]
        if not overlapping:
            continue

        first_idx = overlapping[0]
        last_idx = overlapping[-1]

        first_start, _ = spans[first_idx]
        first_text = run_texts[first_idx]
        prefix = first_text[: m.start - first_start]

        if first_idx == last_idx:
            suffix = first_text[m.end - first_start :]
            run_texts[first_idx] = prefix + m.replacement + suffix
        else:
            last_start, _ = spans[last_idx]
            last_text = run_texts[last_idx]
            suffix = last_text[m.end - last_start :]
            run_texts[first_idx] = prefix + m.replacement
            for mid_idx in overlapping[1:-1]:
                run_texts[mid_idx] = ""
            run_texts[last_idx] = suffix

    for run, new_text in zip(runs, run_texts):
        if (run.text or "") != new_text:
            run.text = new_text

    return counts, True


def _replace_xml_paragraph(
    p_elem: Any,
    engine: ReplacementEngine,
    dry_run: bool,
) -> tuple[dict[str, int], bool]:
    """Cross-Run replacement for raw <w:p> XML nodes (e.g., inside textboxes)."""
    t_elems = list(p_elem.findall(f".//{qn('w:t')}"))
    if not t_elems:
        return {}, False

    texts = [t.text or "" for t in t_elems]
    full_text = "".join(texts)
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
    for txt in texts:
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
        prefix = texts[first_idx][: m.start - first_start]

        if first_idx == last_idx:
            suffix = texts[first_idx][m.end - first_start :]
            texts[first_idx] = prefix + m.replacement + suffix
        else:
            last_start, _ = spans[last_idx]
            suffix = texts[last_idx][m.end - last_start :]
            texts[first_idx] = prefix + m.replacement
            for mid_idx in overlapping[1:-1]:
                texts[mid_idx] = ""
            texts[last_idx] = suffix

    xml_space_attr = "{http://www.w3.org/XML/1998/namespace}space"
    for elem, new_text in zip(t_elems, texts):
        if (elem.text or "") != new_text:
            elem.text = new_text
            if new_text.startswith(" ") or new_text.endswith(" "):
                elem.set(xml_space_attr, "preserve")

    return counts, True


def _iter_table_paragraphs(tables: Iterable[Any]) -> Iterable[Any]:
    """Recursively yield all paragraphs inside tables and nested tables."""
    seen_cells: set[int] = set()
    for table in tables:
        for row in table.rows:
            for cell in row.cells:
                # Merged cells share the same underlying _tc XML element.
                tc_id = id(cell._tc)
                if tc_id in seen_cells:
                    continue
                seen_cells.add(tc_id)
                yield from cell.paragraphs
                if cell.tables:
                    yield from _iter_table_paragraphs(cell.tables)


def _process_container(
    container: Any,
    engine: ReplacementEngine,
    dry_run: bool,
    total_hits: dict[str, int],
) -> bool:
    modified = False
    for para in container.paragraphs:
        counts, changed = _replace_runs_in_place(para.runs, engine, dry_run)
        merge_counts(total_hits, counts)
        modified = modified or changed

    for para in _iter_table_paragraphs(container.tables):
        counts, changed = _replace_runs_in_place(para.runs, engine, dry_run)
        merge_counts(total_hits, counts)
        modified = modified or changed

    # Process textboxes (<w:txbxContent>) inside this XML container.
    root_elem = getattr(container, "_element", None)
    if root_elem is not None:
        for txbx in root_elem.findall(f".//{qn('w:txbxContent')}"):
            for p_elem in txbx.findall(f".//{qn('w:p')}"):
                counts, changed = _replace_xml_paragraph(p_elem, engine, dry_run)
                merge_counts(total_hits, counts)
                modified = modified or changed

    return modified


def process_docx(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
) -> HandlerResult:
    doc = Document(str(file_path))
    result = HandlerResult()

    if options.replace_content and engine.has_rules:
        modified = _process_container(doc, engine, dry_run, result.hits)

        # Traverse all headers and footers across every section.
        visited_parts: set[int] = set()
        for section in doc.sections:
            for hf in (
                section.header,
                section.first_page_header,
                section.even_page_header,
                section.footer,
                section.first_page_footer,
                section.even_page_footer,
            ):
                if hf is None or hf.is_linked_to_previous:
                    continue
                part_id = id(hf._element)
                if part_id in visited_parts:
                    continue
                visited_parts.add(part_id)
                changed = _process_container(hf, engine, dry_run, result.hits)
                modified = modified or changed

        result.modified = modified

    if not dry_run:
        if options.clear_metadata:
            meta_changed = clear_docx_metadata(doc)
            result.metadata_cleared = True
            if meta_changed:
                result.modified = True
        if result.modified or result.metadata_cleared:
            doc.save(str(file_path))

    return result
