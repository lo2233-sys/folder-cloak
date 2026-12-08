"""Excel (.xlsx) handler with formula protection and sheet name replacement."""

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
        if options.replace_content and engine.has_rules:
            existing_titles = set(wb.sheetnames)

            for ws in wb.worksheets:
                # 1. Sheet name replacement
                old_title = ws.title
                new_title, title_counts = engine.replace_text(old_title)
                if title_counts:
                    merge_counts(result.hits, title_counts)
                    if not dry_run:
                        existing_titles.discard(old_title)
                        safe_title = _sanitize_sheet_name(new_title, existing_titles)
                        ws.title = safe_title
                        existing_titles.add(safe_title)
                        result.modified = True

                # 2. Cell traversal (string cells only; protect formulas starting with '=')
                for row in ws.iter_rows():
                    for cell in row:
                        val = cell.value
                        if not isinstance(val, str) or not val:
                            continue

                        if val.startswith("="):
                            formula_matches = engine.find_matches(val)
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
