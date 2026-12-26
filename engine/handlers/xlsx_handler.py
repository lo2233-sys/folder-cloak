"""Excel (.xlsx / .xlsm) handler with sheet-rename formula reference sync, comments, and hyperlinks."""

from __future__ import annotations

import os
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from lxml import etree
from openpyxl import load_workbook

from engine.handlers import HandlerResult
from engine.metadata import clear_xlsx_metadata
from engine.protocol import TaskOptions
from engine.table_profiler import cell_text
from engine.rules import ReplacementEngine, merge_counts

_EXCEL_FORBIDDEN_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
_EXCEL_MAX_SHEET_LEN = 31


def _sanitize_sheet_name(name: str, existing: set[str]) -> str:
    cleaned = _EXCEL_FORBIDDEN_SHEET_CHARS.sub("_", name).strip() or "Sheet"
    base = cleaned[:_EXCEL_MAX_SHEET_LEN]
    if base not in existing:
        return base

    idx = 2
    while True:
        suffix = f"_{idx}"
        candidate = base[: _EXCEL_MAX_SHEET_LEN - len(suffix)] + suffix
        if candidate not in existing:
            return candidate
        idx += 1


def _format_sheet_ref(sheet_name: str, force_quote: bool = False) -> str:
    """Format a sheet name for an Excel formula reference (quoting if needed)."""
    needs_quote = force_quote or not re.match(r"^[A-Za-z_\u4e00-\u9fff][A-Za-z0-9_.\u4e00-\u9fff]*$", sheet_name)
    if needs_quote:
        escaped = sheet_name.replace("'", "''")
        return f"'{escaped}'"
    return sheet_name


_SHEET_REF_PATTERN = re.compile(
    r"'((?:[^']|'')+)'!|(?<![A-Za-z0-9_'\u4e00-\u9fff.])([A-Za-z_\u4e00-\u9fff][A-Za-z0-9_.\u4e00-\u9fff]*)!"
)


def _update_formula_sheet_refs(
    formula: str, sheet_renames: dict[str, str]
) -> str:
    """Atomically update all cross-sheet references ('Old'! or Old!) in a single pass.

    Single-pass replacement guarantees that renaming SheetA->SheetB and SheetB->SheetC
    never cascades SheetA's references onto SheetC.
    """
    if not sheet_renames or "!" not in formula:
        return formula

    lookup = {k.lower(): v for k, v in sheet_renames.items()}

    def _repl(match: re.Match[str]) -> str:
        quoted_name = match.group(1)
        if quoted_name is not None:
            unescaped = quoted_name.replace("''", "'")
            new_name = lookup.get(unescaped.lower())
            if new_name is None:
                return match.group(0)
            return f"{_format_sheet_ref(new_name, force_quote=True)}!"
        unquoted_name = match.group(2)
        new_name = lookup.get(unquoted_name.lower())
        if new_name is None:
            return match.group(0)
        return f"{_format_sheet_ref(new_name, force_quote=False)}!"

    return _SHEET_REF_PATTERN.sub(_repl, formula)


def _process_xlsx_pivot_xml(
    file_path: Path,
    engine: ReplacementEngine,
    dry_run: bool,
    result: HandlerResult,
) -> None:
    """Scan and redact sensitive strings in xl/pivotCache/*.xml and xl/pivotTables/*.xml."""
    if not zipfile.is_zipfile(file_path):
        return

    pivot_entries: list[str] = []
    updates: dict[str, bytes] = {}

    with zipfile.ZipFile(file_path, "r") as zin:
        for name in zin.namelist():
            if (
                name.startswith("xl/pivotCache/")
                or name.startswith("xl/pivotTables/")
            ) and name.endswith(".xml"):
                pivot_entries.append(name)
                raw_bytes = zin.read(name)
                try:
                    root = etree.fromstring(raw_bytes)
                except Exception:
                    continue
                xml_changed = False
                for elem in root.iter():
                    local = etree.QName(elem.tag).localname if isinstance(elem.tag, str) else ""
                    for attr_name in ("v", "name", "caption", "dataCaption"):
                        val = elem.get(attr_name)
                        if not val:
                            continue
                        if attr_name == "v" and local != "s":
                            continue
                        new_val, counts = engine.replace_text(val)
                        if counts:
                            merge_counts(result.hits, counts)
                            if not dry_run and new_val != val:
                                elem.set(attr_name, new_val)
                                xml_changed = True
                    if elem.text and elem.text.strip():
                        new_txt, counts = engine.replace_text(elem.text)
                        if counts:
                            merge_counts(result.hits, counts)
                            if not dry_run and new_txt != elem.text:
                                elem.text = new_txt
                                xml_changed = True
                if xml_changed and not dry_run:
                    updates[name] = etree.tostring(
                        root, xml_declaration=True, encoding="UTF-8", standalone=True
                    )

    if pivot_entries:
        result.warnings.append(
            {
                "code": "xlsx_pivot_cache_review",
                "message": f"工作簿包含 {len(pivot_entries)} 个透视表/透视缓存 XML（已尝试脱敏文本项，外发前建议在 Excel 中刷新或复核透视表）",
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


def process_xlsx(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
) -> HandlerResult:
    keep_vba = file_path.suffix.lower() == ".xlsm"
    wb = load_workbook(filename=str(file_path), data_only=False, keep_vba=keep_vba)
    result = HandlerResult()

    try:
        sheet_renames: dict[str, str] = {}

        if options.replace_content and engine.has_rules:
            # Pass 1: Plan all sheet renames first, then execute two-phase rename
            # so swapping or chaining sheet names never collides with an unrenamed sheet!
            to_rename: list[tuple[Any, str, str]] = []
            reserved_lower: set[str] = set()
            for ws in wb.worksheets:
                old_title = ws.title
                new_title, title_counts = engine.replace_text(old_title)
                if title_counts:
                    merge_counts(result.hits, title_counts)
                    if not dry_run and new_title != old_title:
                        to_rename.append((ws, old_title, new_title))
                    else:
                        reserved_lower.add(old_title.lower())
                else:
                    reserved_lower.add(old_title.lower())

            planned: list[tuple[Any, str, str]] = []
            for ws, old_title, new_title in to_rename:
                cleaned = _EXCEL_FORBIDDEN_SHEET_CHARS.sub("_", new_title).strip() or "Sheet"
                base = cleaned[:_EXCEL_MAX_SHEET_LEN]
                safe_title = base
                idx = 2
                while safe_title.lower() in reserved_lower:
                    suffix = f"_{idx}"
                    safe_title = base[: _EXCEL_MAX_SHEET_LEN - len(suffix)] + suffix
                    idx += 1
                reserved_lower.add(safe_title.lower())
                if safe_title != old_title:
                    planned.append((ws, old_title, safe_title))
                    sheet_renames[old_title] = safe_title
                    result.modified = True

            if not dry_run and planned:
                for idx, (ws, _old_t, _new_t) in enumerate(planned):
                    ws.title = f"__fc_tmp_{idx}__"
                for ws, _old_t, final_t in planned:
                    ws.title = final_t

            # Sync defined names when sheets are renamed
            if not dry_run and sheet_renames and getattr(wb, "defined_names", None):
                for dn in wb.defined_names.values():
                    if isinstance(dn.attr_text, str) and dn.attr_text:
                        new_attr = _update_formula_sheet_refs(dn.attr_text, sheet_renames)
                        if new_attr != dn.attr_text:
                            dn.attr_text = new_attr
                            result.modified = True

            # Pass 2: Cell traversal (values, formula sheet-ref sync, comments, hyperlinks)
            for ws in wb.worksheets:
                for row in ws.iter_rows():
                    for cell in row:
                        # 2a. Cell comment text & author
                        if cell.comment is not None:
                            c_text = cell.comment.text or ""
                            if c_text:
                                new_ct, ct_counts = engine.replace_text(c_text)
                                if ct_counts:
                                    merge_counts(result.hits, ct_counts)
                                    if not dry_run and new_ct != c_text:
                                        cell.comment.text = new_ct
                                        result.modified = True
                            c_author = cell.comment.author or ""
                            if c_author:
                                new_ca, ca_counts = engine.replace_text(c_author)
                                if ca_counts:
                                    merge_counts(result.hits, ca_counts)
                                    if not dry_run and new_ca != c_author:
                                        cell.comment.author = new_ca
                                        result.modified = True
                            if options.clear_metadata and not dry_run and cell.comment.author:
                                cell.comment.author = ""
                                result.modified = True

                        # 2b. Cell hyperlink target & tooltip
                        if cell.hyperlink is not None:
                            for hl_attr in ("target", "tooltip", "location"):
                                hl_val = getattr(cell.hyperlink, hl_attr, None)
                                if isinstance(hl_val, str) and hl_val:
                                    new_hl, hl_counts = engine.replace_text(hl_val)
                                    if hl_counts:
                                        merge_counts(result.hits, hl_counts)
                                        if not dry_run and new_hl != hl_val:
                                            setattr(cell.hyperlink, hl_attr, new_hl)
                                            result.modified = True

                        # 2c. Cell string value or formula
                        val = cell.value
                        if not isinstance(val, str):
                            numeric = cell_text(val)
                            if numeric:
                                match = next((r for r in engine.rules if r.find == numeric), None)
                                if match is not None:
                                    merge_counts(result.hits, {match.find: 1})
                                    if not dry_run and numeric != match.replace:
                                        cell.value = match.replace
                                        cell.data_type = "s"
                                        cell.number_format = "@"
                                        result.modified = True
                            continue
                        if not val:
                            continue

                        if val.startswith("="):
                            effective_formula = val
                            if not dry_run and sheet_renames:
                                synced = _update_formula_sheet_refs(val, sheet_renames)
                                if synced != val:
                                    cell.value = synced
                                    effective_formula = synced
                                    result.modified = True

                            formula_matches = engine.find_matches(effective_formula)
                            if formula_matches:
                                matched_terms = sorted(
                                    {m.rule_find for m in formula_matches}
                                )
                                result.warnings.append(
                                    {
                                        "code": "xlsx_formula_sensitive_hit",
                                        "message": (
                                            f"工作表 '{ws.title}' 单元格 {cell.coordinate} "
                                            f"的公式包含敏感词 {matched_terms}，已跳过以保护公式计算"
                                        ),
                                        "sheet": ws.title,
                                        "cell": cell.coordinate,
                                        "matched_terms": matched_terms,
                                    }
                                )
                            continue

                        new_val, cell_counts = engine.replace_text(val)
                        if cell_counts:
                            merge_counts(result.hits, cell_counts)
                            if not dry_run and new_val != val:
                                cell.value = new_val
                                result.modified = True

        elif options.clear_metadata and not dry_run:
            # Even when replace_content is off, clear comment authors if clear_metadata is enabled
            for ws in wb.worksheets:
                for row in ws.iter_rows():
                    for cell in row:
                        if cell.comment is not None and cell.comment.author:
                            cell.comment.author = ""
                            result.modified = True

        if not dry_run:
            if options.clear_metadata:
                meta_changed = clear_xlsx_metadata(wb)
                result.metadata_cleared = True
                if meta_changed:
                    result.modified = True
            if result.modified or result.metadata_cleared:
                wb.save(str(file_path))
    finally:
        wb.close()

    # Post-pass: scan & redact Excel pivot caches / pivot tables XML
    if options.replace_content and engine.has_rules:
        _process_xlsx_pivot_xml(file_path, engine, dry_run, result)

    return result
