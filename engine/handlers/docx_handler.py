"""Word (.docx) handler with cross-Run replacement preserving formatting, images, hyperlinks, and comments."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from docx import Document
from docx.oxml.ns import qn

from engine.handlers import HandlerResult
from engine.metadata import clear_docx_metadata
from engine.protocol import TaskOptions
from engine.rules import ReplacementEngine, merge_counts

_XML_SPACE_ATTR = "{http://www.w3.org/XML/1998/namespace}space"
_W_T = qn("w:t")
_W_P = qn("w:p")
_W_TXBX_CONTENT = qn("w:txbxContent")
_W_AUTHOR = qn("w:author")
_W_INITIALS = qn("w:initials")


def _collect_paragraph_t_elems(p_elem: Any) -> list[Any]:
    """Collect all <w:t> elements belonging directly to this <w:p> (including <w:hyperlink>),
    while excluding <w:t> nested inside embedded <w:txbxContent> textboxes (handled separately).
    """
    t_elems: list[Any] = []

    def _walk(node: Any) -> None:
        for child in node:
            tag = child.tag
            if tag == _W_TXBX_CONTENT:
                continue
            if tag == _W_T:
                t_elems.append(child)
            else:
                _walk(child)

    _walk(p_elem)
    return t_elems


def _replace_xml_paragraph(
    p_elem: Any,
    engine: ReplacementEngine,
    dry_run: bool,
) -> tuple[dict[str, int], bool]:
    """Cross-Run replacement on <w:t> nodes of a <w:p> without disturbing <w:drawing> or formatting."""
    t_elems = _collect_paragraph_t_elems(p_elem)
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

    for elem, new_text in zip(t_elems, texts):
        if (elem.text or "") != new_text:
            elem.text = new_text
            if new_text.startswith(" ") or new_text.endswith(" "):
                elem.set(_XML_SPACE_ATTR, "preserve")

    return counts, True


def _iter_table_paragraphs(tables: Iterable[Any]) -> Iterable[Any]:
    """Recursively yield all paragraphs inside tables and nested tables.

    Stores actual `_tc` XML elements (not `id(cell._tc)`) so Python GC can never
    recycle an integer ID and cause cells to be skipped.
    """
    seen_cells: set[Any] = set()
    for table in tables:
        for row in table.rows:
            for cell in row.cells:
                tc = cell._tc
                if tc in seen_cells:
                    continue
                seen_cells.add(tc)
                yield from cell.paragraphs
                if cell.tables:
                    yield from _iter_table_paragraphs(cell.tables)


def _process_part_hyperlinks(
    part: Any,
    engine: ReplacementEngine,
    dry_run: bool,
    total_hits: dict[str, int],
) -> bool:
    """Replace sensitive terms in external hyperlink relationship targets."""
    modified = False
    rels = getattr(part, "rels", None)
    if not rels:
        return False
    for rel in rels.values():
        if not getattr(rel, "is_external", False):
            continue
        target = getattr(rel, "_target", None)
        if not isinstance(target, str) or not target:
            continue
        new_target, counts = engine.replace_text(target)
        if counts:
            merge_counts(total_hits, counts)
            if not dry_run and new_target != target:
                rel._target = new_target
                modified = True
    return modified


def _process_notes_and_comments(
    doc: Any,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool,
    total_hits: dict[str, int],
) -> bool:
    """Replace sensitive text in Word comments, footnotes, and endnotes, and sanitize comment authors.

    Handles both XmlPart (`_element`) and generic Part (`blob`/`_blob`) objects — in python-docx,
    word/footnotes.xml and word/endnotes.xml are loaded as generic Parts without `_element`.
    """
    from lxml import etree

    modified = False
    rels = getattr(doc.part, "rels", None)
    if not rels:
        return False
    for rel in rels.values():
        reltype = getattr(rel, "reltype", "")
        is_comments = reltype.endswith("/comments")
        is_notes = reltype.endswith("/footnotes") or reltype.endswith("/endnotes")
        if not (is_comments or is_notes):
            continue
        target_part = getattr(rel, "target_part", None)
        if target_part is None:
            continue

        root = getattr(target_part, "_element", None)
        parsed_from_blob = False
        if root is None:
            raw_blob = getattr(target_part, "blob", None)
            if not raw_blob:
                continue
            try:
                root = etree.fromstring(raw_blob)
                parsed_from_blob = True
            except Exception:
                continue

        part_modified = False

        # 1. Replace text inside paragraphs
        if options.replace_content and engine.has_rules:
            for p_elem in root.findall(f".//{_W_P}"):
                counts, changed = _replace_xml_paragraph(p_elem, engine, dry_run)
                merge_counts(total_hits, counts)
                part_modified = part_modified or changed

        # 2. Replace or clear comment author / initials attributes
        if is_comments:
            for comment_elem in root:
                for attr in (_W_AUTHOR, _W_INITIALS):
                    val = comment_elem.get(attr)
                    if not val:
                        continue
                    if options.replace_content and engine.has_rules:
                        new_val, counts = engine.replace_text(val)
                        if counts:
                            merge_counts(total_hits, counts)
                            if not dry_run and new_val != val:
                                comment_elem.set(attr, new_val)
                                part_modified = True
                    if options.clear_metadata and not dry_run:
                        if comment_elem.get(attr):
                            comment_elem.set(attr, "")
                            part_modified = True

        if part_modified:
            modified = True
            if parsed_from_blob and not dry_run:
                target_part._blob = etree.tostring(
                    root,
                    xml_declaration=True,
                    encoding="UTF-8",
                    standalone=True,
                )
    return modified


def _process_container(
    container: Any,
    engine: ReplacementEngine,
    dry_run: bool,
    total_hits: dict[str, int],
) -> bool:
    modified = False
    visited_p: set[Any] = set()

    for para in container.paragraphs:
        p_elem = para._element
        if p_elem in visited_p:
            continue
        visited_p.add(p_elem)
        counts, changed = _replace_xml_paragraph(p_elem, engine, dry_run)
        merge_counts(total_hits, counts)
        modified = modified or changed

    for para in _iter_table_paragraphs(container.tables):
        p_elem = para._element
        if p_elem in visited_p:
            continue
        visited_p.add(p_elem)
        counts, changed = _replace_xml_paragraph(p_elem, engine, dry_run)
        merge_counts(total_hits, counts)
        modified = modified or changed

    # Process textboxes (<w:txbxContent>) inside this XML container (deduplicated against nesting).
    root_elem = getattr(container, "_element", None)
    if root_elem is not None:
        for txbx in root_elem.findall(f".//{_W_TXBX_CONTENT}"):
            for p_elem in txbx.findall(f".//{_W_P}"):
                if p_elem in visited_p:
                    continue
                visited_p.add(p_elem)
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

    modified = False
    if options.replace_content and engine.has_rules:
        modified = _process_container(doc, engine, dry_run, result.hits)
        modified = _process_part_hyperlinks(doc.part, engine, dry_run, result.hits) or modified

        # Traverse all headers and footers across every section (dedup by actual XML element).
        visited_parts: set[Any] = set()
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
                part_elem = hf._element
                if part_elem in visited_parts:
                    continue
                visited_parts.add(part_elem)
                changed = _process_container(hf, engine, dry_run, result.hits)
                hl_changed = _process_part_hyperlinks(hf.part, engine, dry_run, result.hits)
                modified = modified or changed or hl_changed

    # Process comments, footnotes, and endnotes (text replacement + comment author sanitization)
    if options.replace_content or options.clear_metadata:
        notes_changed = _process_notes_and_comments(doc, engine, options, dry_run, result.hits)
        modified = modified or notes_changed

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
