"""Fast Column Profiling & 4-Strategy Column Desensitization for Large Excel Tables.

Designed for 10,000+ row spreadsheets:
  - Scan phase uses openpyxl(read_only=True) to sample top rows in milliseconds.
  - Detects sensitive columns via 6-language header semantics + value-distribution validation.
  - Apply phase supports 4 column strategies:
      1. partial_mask    (default: 张*丰 / 138****5678 / 110105********1234)
      2. consistent_code (same value -> same code across rows, 100% reversible via cloak_map.json)
      3. clear_column    (clear all data cells, preserve header)
      4. skip            (leave untouched)
  - Locks modified cells to pure text format ('@') and protects '=' formula cells.
"""

from __future__ import annotations

import gc
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from engine.privacy_detector import (
    PrivacyDetector,
    format_partial_mask,
    verify_cn_id,
    verify_es_dni_nie,
    verify_fr_nir,
    verify_iban,
    verify_jp_mynumber,
    verify_kr_rrn,
    verify_luhn,
    verify_us_ssn,
)

# 6-language header keyword dictionary -> entity_type
HEADER_SYNONYMS: dict[str, tuple[str, ...]] = {
    "person": (
        "姓名", "名字", "员工", "联系人", "户主", "法人", "负责人", "经办人", "客户名", "雇员",
        "name", "full name", "employee", "contact", "owner", "person", "staff",
        "氏名", "名前", "担当者", "従業員",
        "성명", "이름", "직원", "담당자",
        "nombre", "apellidos", "empleado", "contacto",
        "nom", "prénom", "employé", "salarié",
    ),
    "id_number": (
        "身份证", "身份证号", "证件号", "证件号码", "护照",
        "ssn", "id number", "national id", "passport", "social security", "tax id",
        "マイナンバー", "個人番号", "本人確認",
        "주민등록번호", "주민번호", "신분증",
        "dni", "nie", "cédula", "curp", "pasaporte",
        "nir", "insee", "sécurité sociale", "passeport",
    ),
    "phone": (
        "手机", "手机号", "电话", "联系电话", "联系方式", "座机", "移动电话",
        "phone", "mobile", "tel", "telephone", "cell", "whatsapp",
        "電話", "電話番号", "携帯", "連絡先",
        "전화", "전화번호", "휴대폰", "연락처",
        "teléfono", "móvil", "celular",
        "téléphone", "portable", "mobile",
    ),
    "email": (
        "邮箱", "电子邮件", "邮件",
        "email", "e-mail", "mail",
        "メール", "メールアドレス",
        "이메일", "메일",
        "correo", "correo electrónico",
        "courriel", "e-mail",
    ),
    "bank_card": (
        "银行卡", "银行卡号", "卡号", "银行账号", "收款账号", "账户",
        "bank account", "card number", "credit card", "iban", "account number",
        "口座番号", "銀行口座", "カード番号",
        "계좌번호", "카드번호", "은행계좌",
        "cuenta bancaria", "tarjeta", "iban",
        "compte bancaire", "carte bancaire", "iban",
    ),
    "address": (
        "地址", "住址", "家庭住址", "联系地址", "籍贯", "通讯地址", "户籍",
        "address", "home address", "street", "residence", "location",
        "住所", "所在地", "郵便番号",
        "주소", "거주지", "자택주소",
        "dirección", "domicilio",
        "adresse", "domicile",
    ),
    "org": (
        "公司", "单位", "机构", "企业", "所属单位", "客户单位", "雇主",
        "company", "organization", "employer", "enterprise", "client",
        "会社", "会社名", "法人名", "勤務先",
        "회사", "회사명", "기관", "소속",
        "empresa", "compañía", "organización",
        "entreprise", "société", "organisation",
    ),
}

# Common top Chinese surnames for headerless Chinese name-column detection
_CN_SURNAMES = set(
    "王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤"
)

_CODE_PREFIX: dict[str, str] = {
    "person": "Person_",
    "id_number": "ID_",
    "phone": "Phone_",
    "email": "Email_",
    "bank_card": "Card_",
    "address": "Addr_",
    "org": "Org_",
}


@dataclass(slots=True)
class ColumnProfile:
    path: str
    sheet: str
    col_index: int  # 1-based
    col_letter: str
    header: str
    entity_type: str
    estimated_rows: int
    detection_source: str  # "header" | "sampling"
    schema_signature: str
    row_start: int = 2  # 1-based first data row (inclusive)
    row_end: int | None = None  # 1-based last data row (inclusive)
    default_strategy: str = "partial_mask"
    samples: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sheet": self.sheet,
            "col_index": self.col_index,
            "col_letter": self.col_letter,
            "header": self.header,
            "entity_type": self.entity_type,
            "estimated_rows": self.estimated_rows,
            "detection_source": self.detection_source,
            "schema_signature": self.schema_signature,
            "row_start": self.row_start,
            "row_end": self.row_end,
            "default_strategy": self.default_strategy,
            "samples": self.samples,
        }


def _match_header_type(header_text: str) -> str | None:
    cleaned = header_text.strip().lower()
    if not cleaned:
        return None
    for etype, keywords in HEADER_SYNONYMS.items():
        for kw in keywords:
            if kw in cleaned:
                return etype
    return None


def _is_valid_id(val: str) -> bool:
    return (
        verify_cn_id(val)
        or verify_us_ssn(val)
        or verify_kr_rrn(val)
        or verify_es_dni_nie(val)
        or verify_fr_nir(val)
        or verify_jp_mynumber(val)
    )


def _infer_column_type_by_sampling(samples: list[str]) -> str | None:
    if len(samples) < 3:
        return None
    n = len(samples)

    id_hits = sum(1 for v in samples if _is_valid_id(v))
    if id_hits / n >= 0.6:
        return "id_number"

    card_hits = sum(1 for v in samples if verify_luhn(v) or verify_iban(v))
    if card_hits / n >= 0.6:
        return "bank_card"

    email_hits = sum(1 for v in samples if "@" in v and "." in v.split("@")[-1])
    if email_hits / n >= 0.6:
        return "email"

    phone_re = re.compile(r"^(?:\+?\d{1,3}[-\s]?)?(?:1[3-9]\d{9}|0[789]0[-\s]?\d{4}[-\s]?\d{4}|010[-\s]?\d{3,4}[-\s]?\d{4}|\d{3}[-\s.]\d{3}[-\s.]\d{4})$")
    phone_hits = sum(1 for v in samples if phone_re.match(v))
    if phone_hits / n >= 0.6:
        return "phone"

    # Short Chinese names heuristic (2-4 CJK chars starting with common Chinese surname)
    cn_name_re = re.compile(r"^[\u4e00-\u9fa5]{2,4}$")
    cn_name_hits = sum(
        1 for v in samples if cn_name_re.match(v) and v[0] in _CN_SURNAMES
    )
    if cn_name_hits / n >= 0.65:
        return "person"

    return None


def _is_whitelisted_cell(val: str, whitelist_lower: set[str]) -> bool:
    if not whitelist_lower:
        return False
    return val.strip().lower() in whitelist_lower


def _is_row_empty(row: tuple[Any, ...]) -> bool:
    for v in row:
        if v is not None and str(v).strip():
            return False
    return True


def _count_header_keyword_hits(row: tuple[Any, ...]) -> int:
    hits = 0
    for v in row:
        if isinstance(v, str) and v.strip() and _match_header_type(v) is not None:
            hits += 1
    return hits


def _flush_subtable_block(
    *,
    rel_path: str,
    sheet_title: str,
    top_rows: list[tuple[int, tuple[Any, ...]]],
    block_end_row: int,
    row_count: int,
    col_samples_by_row: list[tuple[int, tuple[Any, ...]]],
    enabled_types: set[str],
    whitelist: list[str] | None,
    profiles: list[ColumnProfile],
    free_text_chunks: list[str],
) -> None:
    if not top_rows:
        return

    # 1. Feed all non-empty string cells from this sub-table's top 5 rows into free_text_chunks
    for _r_idx, r in top_rows:
        for cell_val in r:
            if isinstance(cell_val, str) and cell_val.strip():
                free_text_chunks.append(cell_val.strip())

    # Combine vertically adjacent short header cells (e.g. Row 2='白鹤滩', Row 3='雨量(mm)')
    for i in range(min(3, len(top_rows) - 1)):
        upper = top_rows[i][1]
        lower = top_rows[i + 1][1]
        for c_idx in range(min(len(upper), len(lower))):
            u_val = upper[c_idx]
            l_val = lower[c_idx]
            if (
                isinstance(u_val, str)
                and isinstance(l_val, str)
                and u_val.strip()
                and l_val.strip()
                and len(u_val.strip()) <= 12
                and len(l_val.strip()) <= 12
            ):
                free_text_chunks.append(f"{u_val.strip()}{l_val.strip()}")

    # 2. Pick the real header row within the first 4 rows of this sub-table
    header_abs_idx, header_row = top_rows[0]
    first_non_empty = [v for v in top_rows[0][1] if v is not None and str(v).strip()]
    for r_idx, r in top_rows[:4]:
        non_empty = [v for v in r if v is not None and str(v).strip()]
        if len(non_empty) >= 2:
            if _count_header_keyword_hits(r) >= 1:
                header_abs_idx, header_row = r_idx, r
                break
            if len(first_non_empty) <= 1 and all(isinstance(v, str) for v in non_empty[:4]):
                header_abs_idx, header_row = r_idx, r
                break

    data_row_start = header_abs_idx + 1
    data_row_end = max(data_row_start, block_end_row)

    # 3. Collect per-column samples strictly from rows >= data_row_start
    col_samples: dict[int, list[str]] = {}
    for r_idx, r in col_samples_by_row:
        if r_idx < data_row_start:
            continue
        for col_idx, val in enumerate(r, start=1):
            if val is None:
                continue
            s = str(val).strip()
            if not s or s.startswith("="):
                continue
            bucket = col_samples.setdefault(col_idx, [])
            if len(bucket) < 30:
                bucket.append(s)

    max_cols = max(
        len(header_row),
        max((len(r) for _, r in top_rows), default=0),
        max(col_samples.keys(), default=0),
    )
    headers_norm = [
        str(header_row[i]).strip()
        if (i < len(header_row) and header_row[i] is not None)
        else ""
        for i in range(max_cols)
    ]
    schema_sig = hashlib.sha1(
        "|".join(h.lower() for h in headers_norm).encode("utf-8")
    ).hexdigest()[:12]

    estimated_data_rows = max(0, row_count - (header_abs_idx - top_rows[0][0] + 1))

    for col_idx, header_text in enumerate(headers_norm, start=1):
        samples = col_samples.get(col_idx, [])
        if not samples:
            continue

        detected_type = _match_header_type(header_text)
        source = "header"

        if detected_type is None:
            detected_type = _infer_column_type_by_sampling(samples)
            source = "sampling"

        if detected_type is None:
            seen_col_vals: set[str] = set()
            for s in samples:
                if s in seen_col_vals:
                    continue
                if re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?%?", s):
                    continue
                seen_col_vals.add(s)
                free_text_chunks.append(s)
            continue

        if detected_type not in enabled_types:
            continue

        wl_lower = {w.strip().lower() for w in (whitelist or []) if w.strip()}
        preview_samples = [
            {
                "original": s,
                "masked": s
                if _is_whitelisted_cell(s, wl_lower)
                else format_partial_mask(s, detected_type),
            }
            for s in samples[:3]
        ]

        profiles.append(
            ColumnProfile(
                path=rel_path,
                sheet=sheet_title,
                col_index=col_idx,
                col_letter=get_column_letter(col_idx),
                header=header_text or f"Column {get_column_letter(col_idx)}",
                entity_type=detected_type,
                estimated_rows=estimated_data_rows,
                detection_source=source,
                schema_signature=schema_sig,
                row_start=data_row_start,
                row_end=data_row_end,
                default_strategy="partial_mask",
                samples=preview_samples,
            )
        )


def profile_workbook(
    file_path: Path,
    rel_path: str,
    enabled_types: set[str],
    sample_rows: int = 80,
    whitelist: list[str] | None = None,
) -> tuple[list[ColumnProfile], list[str]]:
    """Stream-profile an entire Excel workbook using read_only=True.

    Supports multiple vertically stacked sub-tables within a single sheet (separated by
    blank rows or a new multi-column header row) so each sub-table gets its own scoped
    row_start..row_end column profiles and full entity extraction beyond row 80.
    """
    profiles: list[ColumnProfile] = []
    free_text_chunks: list[str] = []

    wb = load_workbook(filename=str(file_path), read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            if ws.title:
                free_text_chunks.append(ws.title)

            top_rows: list[tuple[int, tuple[Any, ...]]] = []
            sampled_rows: list[tuple[int, tuple[Any, ...]]] = []
            block_end_row = 0
            block_row_count = 0

            def _flush() -> None:
                nonlocal top_rows, sampled_rows, block_end_row, block_row_count
                if top_rows:
                    _flush_subtable_block(
                        rel_path=rel_path,
                        sheet_title=ws.title,
                        top_rows=top_rows,
                        block_end_row=block_end_row,
                        row_count=block_row_count,
                        col_samples_by_row=sampled_rows,
                        enabled_types=enabled_types,
                        whitelist=whitelist,
                        profiles=profiles,
                        free_text_chunks=free_text_chunks,
                    )
                top_rows = []
                sampled_rows = []
                block_end_row = 0
                block_row_count = 0

            for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                if _is_row_empty(row):
                    if top_rows:
                        _flush()
                    continue

                if block_row_count >= 3 and _count_header_keyword_hits(row) >= 2:
                    _flush()

                if len(top_rows) < 5:
                    top_rows.append((row_idx, row))
                if len(sampled_rows) < sample_rows:
                    sampled_rows.append((row_idx, row))
                block_end_row = row_idx
                block_row_count += 1

            _flush()
    finally:
        wb.close()

    return profiles, free_text_chunks


def apply_workbook_column_strategies(
    file_path: Path,
    strategies: list[dict[str, Any]],
    consistent_code_maps: dict[str, dict[str, str]],
    on_batch_progress: Any | None = None,
    whitelist: list[str] | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    """Apply per-column strategies to a copied Excel workbook in output_dir.

    - Forces modified cells to pure text format ('@') so IDs/cards never become scientific notation.
    - Skips '=' formulas and emits a clear warning.
    - Updates `consistent_code_maps` in place for 100% reversible consistent_code columns.
    """
    active = [s for s in strategies if s.get("strategy") and s.get("strategy") != "skip"]
    if not active:
        return 0, []

    by_sheet: dict[str, list[dict[str, Any]]] = {}
    for item in active:
        by_sheet.setdefault(str(item["sheet"]), []).append(item)

    keep_vba = file_path.suffix.lower() == ".xlsm"
    wb = load_workbook(filename=str(file_path), data_only=False, keep_vba=keep_vba)
    modified_cells = 0
    warnings: list[dict[str, Any]] = []

    try:
        for sheet_name, col_rules in by_sheet.items():
            if sheet_name not in wb.sheetnames:
                continue
            ws = wb[sheet_name]
            max_row = ws.max_row or 1

            for rule in col_rules:
                col_idx = int(rule["col_index"])
                strategy = str(rule["strategy"])
                etype = str(rule.get("entity_type", "person"))
                r_start = max(2, int(rule.get("row_start") or 2))
                raw_end = rule.get("row_end")
                r_end = min(max_row, int(raw_end)) if raw_end else max_row
                formula_skipped = 0

                code_map = consistent_code_maps.setdefault(etype, {})
                prefix = _CODE_PREFIX.get(etype, "ITEM_")
                wl_lower = {w.strip().lower() for w in (whitelist or []) if w.strip()}

                for row_idx in range(r_start, r_end + 1):
                    cell = ws.cell(row=row_idx, column=col_idx)
                    val = cell.value
                    if val is None:
                        continue
                    s_val = str(val).strip()
                    if not s_val:
                        continue

                    if isinstance(val, str) and val.startswith("="):
                        formula_skipped += 1
                        continue

                    if _is_whitelisted_cell(s_val, wl_lower):
                        continue

                    if strategy == "clear_column":
                        cell.value = ""
                        cell.number_format = "@"
                        modified_cells += 1
                    elif strategy == "partial_mask":
                        cell.value = format_partial_mask(s_val, etype)
                        cell.number_format = "@"
                        modified_cells += 1
                    elif strategy == "consistent_code":
                        code = code_map.get(s_val)
                        if code is None:
                            code = f"{prefix}{len(code_map) + 1:04d}"
                            code_map[s_val] = code
                        cell.value = code
                        cell.number_format = "@"
                        modified_cells += 1

                    if on_batch_progress and row_idx % 500 == 0:
                        on_batch_progress(row_idx, max_row)

                if formula_skipped > 0:
                    col_letter = get_column_letter(col_idx)
                    warnings.append(
                        {
                            "code": "xlsx_column_formula_skipped",
                            "message": (
                                f"工作表 '{sheet_name}' 第 {col_letter} 列包含 {formula_skipped} 个公式单元格，"
                                "已跳过以防 #REF!/#N/A，建议核对"
                            ),
                            "sheet": sheet_name,
                            "col_letter": col_letter,
                            "formula_count": formula_skipped,
                        }
                    )

        if modified_cells > 0:
            wb.save(str(file_path))
    finally:
        wb.close()
        gc.collect()

    return modified_cells, warnings


def extract_entities_from_chunks(
    chunks: list[str],
    detector: PrivacyDetector,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Aggregate deduplicated entities across text chunks with occurrence counts."""
    agg: dict[tuple[str, str], dict[str, Any]] = {}
    for chunk in chunks:
        for ent in detector.extract(chunk):
            key = (ent.entity_type, ent.value)
            entry = agg.get(key)
            if entry is None:
                agg[key] = {
                    "entity_type": ent.entity_type,
                    "value": ent.value,
                    "suggested_mask": ent.suggested_mask,
                    "country": ent.country,
                    "count": 1,
                }
            else:
                entry["count"] += 1
    return agg
