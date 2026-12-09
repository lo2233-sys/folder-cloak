"""Excel (.xlsx / .xlsm) handler with sheet-rename formula reference sync, comments, and hyperlinks."""

from __future__ import annotations

import re
from pathlib import Path

from openpyxl import load_workbook

from engine.handlers import HandlerResult
from engine.metadata import clear_xlsx_metadata
from engine.protocol import TaskOptions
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


def _update_formula_sheet_refs(
    formula: str, sheet_renames: dict[str, str]
) -> str:
    """Update cross-sheet references ('OldSheet'! or OldSheet!) in an Excel formula."""
    if not sheet_renames or "!" not in formula:
        return formula

    updated = formula
    # Sort longest sheet names first to avoid partial prefix matches
    for old_name in sorted(sheet_renames.keys(), key=len, reverse=True):
        new_name = sheet_renames[old_name]
        old_escaped_q = old_name.replace("'", "''")
        # 1. Quoted reference: 'Old Name'!
        quoted_pat = re.compile(rf"'{re.escape(old_escaped_q)}'!")
        updated = quoted_pat.sub(
            lambda _m, nn=new_name: f"{_format_sheet_ref(nn, force_quote=True)}!",
            updated,
        )
        # 2. Unquoted reference: (?<![A-Za-z0-9_'\u4e00-\u9fff])OldName!
        unquoted_pat = re.compile(
            rf"(?<![A-Za-z0-9_'\u4e00-\u9fff]){re.escape(old_name)}!"
        )
        updated = unquoted_pat.sub(
            lambda _m, nn=new_name: f"{_format_sheet_ref(nn, force_quote=False)}!",
            updated,
        )
    return updated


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
            existing_titles = set(wb.sheetnames)

            # Pass 1: Sheet name replacement (collect mapping for formula sync)
            for ws in wb.worksheets:
                old_title = ws.title
                new_title, title_counts = engine.replace_text(old_title)
                if title_counts:
                    merge_counts(result.hits, title_counts)
                    if not dry_run:
                        existing_titles.discard(old_title)
                        safe_title = _sanitize_sheet_name(new_title, existing_titles)
                        if safe_title != old_title:
                            ws.title = safe_title
                            sheet_renames[old_title] = safe_title
                            result.modified = True
                        existing_titles.add(safe_title)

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
                        if not isinstance(val, str) or not val:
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

    return result
