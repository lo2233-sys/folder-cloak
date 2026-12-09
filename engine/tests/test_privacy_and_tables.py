"""Pytest suite for 6-country offline privacy detection and large Excel column profiling."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook

from engine.privacy_detector import (
    PrivacyDetector,
    verify_cn_id,
    verify_es_dni_nie,
    verify_fr_nir,
    verify_iban,
    verify_jp_mynumber,
    verify_kr_rrn,
    verify_luhn,
    verify_us_ssn,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_cli(*args: str) -> tuple[int, list[dict[str, Any]], str]:
    proc = subprocess.run(
        [sys.executable, "-m", "engine.cli", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    events: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        events.append(json.loads(line))
    return proc.returncode, events, proc.stderr


def test_six_country_checksum_validators_and_false_positive_rejection() -> None:
    # 1. China 18-digit Resident ID (ISO 7064 Mod 11-2)
    assert verify_cn_id("11010519491231002X") is True
    assert verify_cn_id("110105194912310021") is False  # bad checksum
    assert verify_cn_id("999999202601011234") is False  # order number, not ID

    # 2. US SSN
    assert verify_us_ssn("123-45-6789") is True
    assert verify_us_ssn("000-45-6789") is False
    assert verify_us_ssn("666-45-6789") is False

    # 3. Japan My Number (12 digits with valid check digit)
    # 12345678901 -> check digit = 8
    assert verify_jp_mynumber("1234-5678-9018") is True
    assert verify_jp_mynumber("1234-5678-9010") is False

    # 4. Korea RRN (13 digits with valid checksum)
    # 900101-1234568 -> weighted sum check
    assert verify_kr_rrn("900101-1234568") is True
    assert verify_kr_rrn("900101-1234569") is False

    # 5. Spain DNI / NIE (Mod-23)
    assert verify_es_dni_nie("12345678Z") is True
    assert verify_es_dni_nie("12345678A") is False

    # 6. France NIR / INSEE (Mod-97)
    # 1850578006084 % 97 = 61 -> key = 97 - 61 = 36
    assert verify_fr_nir("185057800608491") is True
    assert verify_fr_nir("185057800608499") is False

    # 7. Universal Bank Card (Luhn) & IBAN (Mod-97)
    assert verify_luhn("4532-0151-1283-0366") is True
    assert verify_luhn("4532-0151-1283-0367") is False
    assert verify_iban("DE89 3704 0044 0532 0130 00") is True
    assert verify_iban("DE89 3704 0044 0532 0130 99") is False


def test_cross_language_mixed_document_privacy_detection() -> None:
    """Even in a Chinese document, privacy data from all 6 countries must be caught."""
    mixed_text = """
    跨国项目汇总（中文翻译稿）：
    中方联系人：张三丰，手机 13812345678，身份证 11010519491231002X，单位：星辰科技有限公司
    美方代表 Name: John Smith，SSN: 123-45-6789，邮箱 john.smith@acme-global.com
    日方代表 氏名：山田太郎，マイナンバー 1234-5678-9018，手机 090-1234-5678，会社：ソニー株式会社
    韩方代表 성명: 김철수，居民登录号 900101-1234568，手机 010-1234-5678
    西班牙 DNI: 12345678Z，法国社保号 NIR: 185057800608491
    付款账号 IBAN: DE89 3704 0044 0532 0130 00
    白名单测试：星辰测试白名单有限公司
    """
    detector = PrivacyDetector(whitelist=["星辰测试白名单有限公司"])
    entities = detector.extract(mixed_text)
    values = {e.value for e in entities}

    assert "11010519491231002X" in values
    assert "13812345678" in values
    assert "123-45-6789" in values
    assert "john.smith@acme-global.com" in values
    assert "1234-5678-9018" in values
    assert "900101-1234568" in values
    assert "12345678Z" in values
    assert "185057800608491" in values
    assert "DE89 3704 0044 0532 0130 00" in values
    assert "张三丰" in values
    assert "John Smith" in values
    assert "星辰科技有限公司" in values
    # Whitelisted org must NOT be flagged
    assert "星辰测试白名单有限公司" not in values


def test_large_excel_column_profiling_and_four_strategies(tmp_path: Path) -> None:
    """Profile a 1,500-row Excel workbook in milliseconds and test all 4 column strategies + restore."""
    src_dir = tmp_path / "大表格测试"
    src_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = src_dir / "员工台账.xlsx"

    wb = Workbook()
    ws = wb.active
    ws.title = "人员名单"
    ws.append(["工号", "姓名", "手机号", "身份证号", "银行卡号", "公开备注"])

    # Generate 1,500 rows + 1 formula row to test formula protection
    for i in range(1, 1501):
        name = "张三丰" if i % 2 == 0 else "李明华"
        ws.append(
            [
                f"EMP{i:04d}",
                name,
                f"1380013{i:04d}",
                "11010519491231002X",
                "4532015112830366",
                "普通记录",
            ]
        )
    # Add a formula in column B on the last row to verify formula protection
    ws["B1502"] = '=IF(A1502="EMP0001","张三丰","其他")'
    wb.save(str(xlsx_path))
    wb.close()

    cfg_path = tmp_path / "scan_task.json"
    out_dir = tmp_path / "masked_table"
    restored_dir = tmp_path / "restored_table"

    cfg_path.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [],
                "options": {
                    "auto_detect": True,
                    "rename_files": False,
                    "rename_dirs": False,
                    "replace_content": True,
                    "clear_metadata": True,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # 1. Fast Dry-Run Scan
    t0 = time.perf_counter()
    rc, scan_events, stderr = _run_cli("scan", "--config", str(cfg_path))
    elapsed = time.perf_counter() - t0
    assert rc == 0, f"scan failed: {stderr}"
    assert elapsed < 10.0, f"Column profiling too slow: {elapsed:.2f}s"

    scan_res = next(e for e in scan_events if e["type"] == "result")["data"]
    cols = scan_res["table_columns"]
    detected_headers = {c["header"]: c["entity_type"] for c in cols}
    assert detected_headers["姓名"] == "person"
    assert detected_headers["手机号"] == "phone"
    assert detected_headers["身份证号"] == "id_number"
    assert detected_headers["银行卡号"] == "bank_card"
    assert "工号" not in detected_headers

    # 2. Apply with all 4 strategies:
    # B(姓名)=consistent_code, C(手机号)=partial_mask, D(身份证号)=clear_column, E(银行卡号)=skip
    apply_cfg = {
        "source_dir": str(src_dir),
        "output_dir": str(out_dir),
        "rules": [],
        "options": {
            "rename_files": False,
            "rename_dirs": False,
            "replace_content": True,
            "clear_metadata": True,
        },
        "table_column_strategies": [
            {"path": "员工台账.xlsx", "sheet": "人员名单", "col_index": 2, "entity_type": "person", "strategy": "consistent_code"},
            {"path": "员工台账.xlsx", "sheet": "人员名单", "col_index": 3, "entity_type": "phone", "strategy": "partial_mask"},
            {"path": "员工台账.xlsx", "sheet": "人员名单", "col_index": 4, "entity_type": "id_number", "strategy": "clear_column"},
            {"path": "员工台账.xlsx", "sheet": "人员名单", "col_index": 5, "entity_type": "bank_card", "strategy": "skip"},
        ],
    }
    apply_cfg_path = tmp_path / "apply_task.json"
    apply_cfg_path.write_text(json.dumps(apply_cfg, ensure_ascii=False), encoding="utf-8")

    rc, apply_events, stderr = _run_cli("apply", "--config", str(apply_cfg_path))
    assert rc == 0, f"apply failed: {stderr}"

    # Verify formula warning emitted
    warn_codes = {e["code"] for e in apply_events if e["type"] == "warning"}
    assert "xlsx_column_formula_skipped" in warn_codes

    # Verify output cells & pure text format '@'
    out_wb = load_workbook(str(out_dir / "员工台账.xlsx"), data_only=False)
    try:
        out_ws = out_wb["人员名单"]
        # Consistent code: row 2 (李明华) and row 4 (李明华) get same code; row 3 (张三丰) gets another
        assert out_ws["B2"].value == out_ws["B4"].value
        assert out_ws["B2"].value != out_ws["B3"].value
        assert str(out_ws["B2"].value).startswith("Person_")
        assert out_ws["B2"].number_format == "@"
        # Formula preserved!
        assert out_ws["B1502"].value.startswith("=")
        # Partial mask on phone
        assert "****" in str(out_ws["C2"].value)
        assert out_ws["C2"].number_format == "@"
        # Clear column on ID
        assert out_ws["D2"].value in ("", None)
        # Skip on bank card
        assert str(out_ws["E2"].value) == "4532015112830366"
    finally:
        out_wb.close()

    # 3. Verify 100% restoration of consistent_code column via external *_cloak_map.json
    assert not (out_dir / "cloak_map.json").exists()
    apply_res = next(e for e in apply_events if e["type"] == "result")["data"]
    rc, _, stderr = _run_cli(
        "restore", "--map", str(apply_res["map_path"]), "--target", str(restored_dir)
    )
    assert rc == 0, f"restore failed: {stderr}"
    r_wb = load_workbook(str(restored_dir / "员工台账.xlsx"), data_only=False)
    try:
        r_ws = r_wb["人员名单"]
        assert r_ws["B2"].value == "李明华"
        assert r_ws["B3"].value == "张三丰"
    finally:
        r_wb.close()


def test_f17_table_column_strategy_respects_whitelist(tmp_path: Path) -> None:
    """F17: Whitelisted values in profiled Excel columns must remain untouched."""
    from engine.table_profiler import apply_workbook_column_strategies

    xlsx_path = tmp_path / "whitelist_table.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "名单"
    ws.append(["姓名", "手机号"])
    ws.append(["张三丰", "13812345678"])
    ws.append(["白名单人员", "13900001111"])
    wb.save(str(xlsx_path))
    wb.close()

    strategies = [
        {
            "path": "whitelist_table.xlsx",
            "sheet": "名单",
            "col_index": 1,
            "entity_type": "person",
            "strategy": "consistent_code",
        },
        {
            "path": "whitelist_table.xlsx",
            "sheet": "名单",
            "col_index": 2,
            "entity_type": "phone",
            "strategy": "partial_mask",
        },
    ]
    apply_workbook_column_strategies(
        xlsx_path,
        strategies,
        {},
        whitelist=["白名单人员", "13900001111"],
    )

    out_wb = load_workbook(str(xlsx_path), data_only=False)
    try:
        out_ws = out_wb["名单"]
        assert str(out_ws["A2"].value).startswith("Person_")
        assert "****" in str(out_ws["B2"].value)
        assert out_ws["A3"].value == "白名单人员"
        assert out_ws["B3"].value == "13900001111"
    finally:
        out_wb.close()


def test_other_category_extraction_filtering_and_opt_in_only(tmp_path: Path) -> None:
    """'other' extracts core site/project stems (e.g. 白鹤滩 from 白鹤滩水文站/雨量站), rejects stopwords, and is NEVER auto-applied."""
    text = (
        "本项目位于2025年白鹤滩水文站、白鹤滩雨量站和上游监测点之间，含D站与Station D调度数据；"
        "不含火车站、终点站、官方网站、重点项目、核心工程等常见词。"
        "联系人邮箱：ops@example.com"
    )
    detector = PrivacyDetector()
    entities = detector.extract(text)
    other_vals = {e.value for e in entities if e.entity_type == "other"}

    # Proper name stem '白鹤滩' extracted once from both 白鹤滩水文站 & 白鹤滩雨量站
    assert "白鹤滩" in other_vals
    assert "白鹤滩水文站" not in other_vals
    assert "白鹤滩雨量站" not in other_vals
    # Directional generic stem keeps full compound; short alphanumeric code keeps suffix
    assert "上游监测点" in other_vals
    assert "D站" in other_vals
    assert "Station D" in other_vals

    # Generic / noisy phrases must NOT be flagged
    for noisy in ("火车站", "终点站", "官方网站", "重点项目", "核心工程"):
        assert noisy not in other_vals

    # Direct apply with auto_detect=True (skipping preview) must mask email,
    # but MUST NOT auto-mask opt-in-only 'other' entities!
    src_dir = tmp_path / "optin_src"
    src_dir.mkdir(parents=True, exist_ok=True)
    doc = src_dir / "note.txt"
    doc.write_text(text, encoding="utf-8")

    out_dir = tmp_path / "optin_out"
    cfg_path = tmp_path / "optin_apply.json"
    cfg_path.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [],
                "options": {
                    "auto_detect": True,
                    "rename_files": False,
                    "rename_dirs": False,
                    "replace_content": True,
                    "clear_metadata": False,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rc, _events, stderr = _run_cli("apply", "--config", str(cfg_path))
    assert rc == 0, f"apply failed: {stderr}"

    out_text = (out_dir / "note.txt").read_text(encoding="utf-8")
    # Standard privacy entity (email) IS auto-masked
    assert "ops@example.com" not in out_text
    # Opt-in-only 'other' entities remain untouched unless user explicitly selects them
    assert "白鹤滩水文站" in out_text
    assert "D站" in out_text
    assert "Station D" in out_text


def test_legacy_doc_auto_extracts_entities_during_dry_run_scan(tmp_path: Path) -> None:
    """Dry-Run scan must auto-extract entities from legacy Office files without modifying source_dir."""
    import platform
    import shutil

    if platform.system().lower() != "darwin" or not (
        shutil.which("textutil") or Path("/usr/bin/textutil").exists()
    ):
        return

    src_dir = tmp_path / "legacy_scan_src"
    src_dir.mkdir(parents=True, exist_ok=True)
    txt_tmp = tmp_path / "seed.txt"
    txt_tmp.write_text(
        "汇报人：张三丰\n邮箱：legacy.scan@example.com\n站点：白鹤滩水文站、白鹤滩雨量站、D站\n",
        encoding="utf-8",
    )
    doc_path = src_dir / "旧版报告.doc"
    subprocess.run(
        ["/usr/bin/textutil", "-convert", "doc", str(txt_tmp), "-output", str(doc_path)],
        check=True,
    )

    cfg_path = tmp_path / "legacy_scan.json"
    cfg_path.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "rules": [],
                "options": {
                    "auto_detect": True,
                    "rename_files": False,
                    "rename_dirs": False,
                    "replace_content": True,
                    "clear_metadata": False,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rc, events, stderr = _run_cli("scan", "--config", str(cfg_path))
    assert rc == 0, f"scan failed: {stderr}"

    scan_res = next(e for e in events if e["type"] == "result")["data"]
    found = {(e["entity_type"], e["value"]) for e in scan_res["detected_entities"]}
    assert ("email", "legacy.scan@example.com") in found
    assert ("other", "白鹤滩") in found
    assert ("other", "D站") in found
    # Source directory must remain untouched (no .docx created alongside .doc)
    assert list(src_dir.iterdir()) == [doc_path]


def test_excel_short_cells_titles_and_filenames_extract_entities(tmp_path: Path) -> None:
    """Excel sheet names, Row-1 titles, short text cells (<15 chars), and filenames must be extracted."""
    src_dir = tmp_path / "excel_short_src"
    src_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = src_dir / "D站2025实测数据.xlsx"

    wb = Workbook()
    ws = wb.active
    ws.title = "白鹤滩水文站"
    ws.append(["东湖水库汛期观测表", "", ""])
    ws.append(["站点", "水位", "流量"])
    ws.append(["上游监测点", 123.45, 56.7])
    ws.append(["A1点", 124.10, 58.2])
    wb.save(str(xlsx_path))
    wb.close()

    cfg_path = tmp_path / "excel_short_scan.json"
    cfg_path.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "rules": [],
                "options": {
                    "auto_detect": True,
                    "rename_files": True,
                    "rename_dirs": True,
                    "replace_content": True,
                    "clear_metadata": False,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rc, events, stderr = _run_cli("scan", "--config", str(cfg_path))
    assert rc == 0, f"scan failed: {stderr}"

    scan_res = next(e for e in events if e["type"] == "result")["data"]
    other_vals = {
        e["value"] for e in scan_res["detected_entities"] if e["entity_type"] == "other"
    }
    assert "D站" in other_vals
    assert "白鹤滩" in other_vals
    assert "东湖" in other_vals
    assert "上游监测点" in other_vals
    assert "A1点" in other_vals


def test_cross_industry_other_core_stems_and_generic_rejection() -> None:
    """Cross-industry facilities extract only proper-name stems while rejecting common high-frequency phrases."""
    text = (
        "能源：大亚湾核电站、长庆油田；"
        "交通：洋山港区、洋山码头、天府机场；"
        "科研与园区：张江实验室、张江科技园、中关村数据中心；"
        "不应误提的高频通用词：应急指挥中心、智慧产业园、国家实验室、数据分析项目、重点工程、污水处理厂、火车站。"
    )
    detector = PrivacyDetector()
    other_vals = {
        e.value for e in detector.extract(text) if e.entity_type == "other"
    }

    for expected in ("大亚湾", "长庆", "洋山", "天府", "张江", "中关村"):
        assert expected in other_vals

    for generic in (
        "应急", "应急指挥中心", "智慧", "智慧产业园",
        "国家", "国家实验室", "数据", "数据分析项目",
        "重点", "重点工程", "污水", "污水处理厂", "火车站",
    ):
        assert generic not in other_vals


def test_six_language_other_core_stems_and_generic_rejection() -> None:
    """'other' extracts core proper-name stems across CN/EN/JP/KR/ES/FR while rejecting generic phrases."""
    text = (
        "EN: Hoover Dam, Rotterdam Port, Fukushima Nuclear Plant, National Laboratory, Emergency Data Center. "
        "JP: 羽田空港、筑波研究所、国立研究所、緊急データセンター。"
        "KR: 인천공항, 판교데이터센터, 국립연구소, 비상데이터센터. "
        "ES: Central de Almaraz, Puerto de Valencia, Central de Emergencia. "
        "FR: Centrale de Gravelines, Aéroport d'Orly, Centre de Données d'Urgence."
    )
    detector = PrivacyDetector()
    other_vals = {
        e.value for e in detector.extract(text) if e.entity_type == "other"
    }

    for expected in (
        "Hoover", "Rotterdam", "Fukushima",
        "羽田", "筑波",
        "인천", "판교",
        "Almaraz", "Valencia",
        "Gravelines", "Orly",
    ):
        assert expected in other_vals

    for generic in (
        "National", "Emergency", "国立", "緊急", "국립", "비상", "Emergencia", "Urgence"
    ):
        assert generic not in other_vals



def test_six_language_other_core_stems_and_generic_rejection() -> None:
    """'other' extracts core proper-name stems across CN/EN/JP/KR/ES/FR while rejecting generic phrases."""
    text = (
        "EN: Hoover Dam, Rotterdam Port, Fukushima Nuclear Plant, National Laboratory, Emergency Data Center. "
        "JP: 羽田空港、筑波研究所、国立研究所、緊急データセンター。"
        "KR: 인천공항, 판교데이터센터, 국립연구소, 비상데이터센터. "
        "ES: Central de Almaraz, Puerto de Valencia, Central de Emergencia. "
        "FR: Centrale de Gravelines, Aéroport d'Orly, Centre de Données d'Urgence."
    )
    detector = PrivacyDetector()
    other_vals = {
        e.value for e in detector.extract(text) if e.entity_type == "other"
    }

    for expected in (
        "Hoover", "Rotterdam", "Fukushima",
        "羽田", "筑波",
        "인천", "판교",
        "Almaraz", "Valencia",
        "Gravelines", "Orly",
    ):
        assert expected in other_vals

    for generic in (
        "National", "Emergency", "国立", "緊急", "국립", "비상", "Emergencia", "Urgence"
    ):
        assert generic not in other_vals


def test_excel_merged_row1_title_and_metric_headers_extraction(tmp_path: Path) -> None:
    """Row-1 1-cell merged title must NOT truncate Row-2+ columns; 'xx雨量'/'xx水位' must extract 'xx'."""
    src_dir = tmp_path / "rainfall_src"
    src_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = src_dir / "2025汛期雨量统计.xlsx"

    wb = Workbook()
    ws = wb.active
    ws.title = "逐日雨量"
    # Row 1 has ONLY 1 non-empty cell (merged title) — previously truncated all columns B..H!
    ws.append(["2025年汛期雨量汇总表"])
    # Row 2 has real multi-column metric headers
    ws.append([
        "日期",
        "白鹤滩雨量",
        "溪洛渡雨量(mm)",
        "向家坝水位",
        "宁德销量",
        "总雨量",
        "日均雨量",
        "Hoover Rainfall",
        "Total Rainfall",
    ])
    # Row 3-4 have numeric data + a split 2-row header test in col 10
    ws.append(["2025-07-01", 12.5, 8.0, 540.2, 1200, 20.5, 10.2, 15.0, 35.0, "乌东德"])
    ws.append(["2025-07-02", 5.0, 3.2, 541.0, 1300, 8.2, 4.1, 10.0, 20.0, "雨量(mm)"])
    wb.save(str(xlsx_path))
    wb.close()

    cfg_path = tmp_path / "rainfall_scan.json"
    cfg_path.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "rules": [],
                "options": {
                    "auto_detect": True,
                    "rename_files": True,
                    "rename_dirs": True,
                    "replace_content": True,
                    "clear_metadata": False,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rc, events, stderr = _run_cli("scan", "--config", str(cfg_path))
    assert rc == 0, f"scan failed: {stderr}"

    scan_res = next(e for e in events if e["type"] == "result")["data"]
    other_vals = {
        e["value"] for e in scan_res["detected_entities"] if e["entity_type"] == "other"
    }

    for expected in ("白鹤滩", "溪洛渡", "向家坝", "宁德", "Hoover", "乌东德"):
        assert expected in other_vals

    for generic in ("总雨量", "日均", "日均雨量", "Total"):
        assert generic not in other_vals


def test_single_sheet_multiple_subtables_beyond_row_80_and_row_scoped_masking(
    tmp_path: Path,
) -> None:
    """Multiple vertically stacked sub-tables in one sheet (even past row 80) must be detected
    and masked strictly within their own row_start..row_end ranges."""
    src_dir = tmp_path / "multi_subtable_src"
    src_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = src_dir / "多表汇总.xlsx"

    wb = Workbook()
    ws = wb.active
    ws.title = "综合表"
    # Table 1: rows 1..5 (col C has numeric rainfall values that must NOT be masked)
    ws.append(["序号", "日期", "监测值"])
    for idx in range(1, 5):
        ws.append([idx, f"2025-07-0{idx}", 100 + idx])

    # Padding rows up to row 93, then blank separator at row 94
    for r in range(6, 94):
        ws.append([r, f"2025-08-01", 200 + r])
    ws.append([None, None, None])

    # Table 2 starts at row 95 (well past the old 80-row cutoff!)
    ws.append(["姓名", "部门", "手机号"])
    ws.append(["张三丰", "调度部", "13812345678"])
    ws.append(["李明华", "水文部", "13987654321"])
    wb.save(str(xlsx_path))
    wb.close()

    out_dir = tmp_path / "multi_subtable_out"
    scan_cfg = tmp_path / "multi_scan.json"
    scan_cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [],
                "options": {
                    "auto_detect": True,
                    "rename_files": False,
                    "rename_dirs": False,
                    "replace_content": True,
                    "clear_metadata": False,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rc, scan_events, stderr = _run_cli("scan", "--config", str(scan_cfg))
    assert rc == 0, f"scan failed: {stderr}"
    scan_res = next(e for e in scan_events if e["type"] == "result")["data"]
    cols = scan_res["table_columns"]

    phone_cols = [c for c in cols if c["header"] == "手机号" and c["entity_type"] == "phone"]
    assert len(phone_cols) == 1
    assert phone_cols[0]["col_index"] == 3
    assert phone_cols[0]["row_start"] == 96
    assert phone_cols[0]["row_end"] == 97

    # Apply masking ONLY to Table 2's col 3 (rows 96..97)
    apply_cfg = tmp_path / "multi_apply.json"
    apply_cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [],
                "options": {
                    "auto_detect": False,
                    "rename_files": False,
                    "rename_dirs": False,
                    "replace_content": True,
                    "clear_metadata": False,
                },
                "table_column_strategies": [
                    {
                        "path": "多表汇总.xlsx",
                        "sheet": "综合表",
                        "col_index": 3,
                        "row_start": 96,
                        "row_end": 97,
                        "entity_type": "phone",
                        "strategy": "partial_mask",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    rc, _apply_events, stderr = _run_cli("apply", "--config", str(apply_cfg))
    assert rc == 0, f"apply failed: {stderr}"

    out_wb = load_workbook(str(out_dir / "多表汇总.xlsx"), data_only=False)
    try:
        out_ws = out_wb["综合表"]
        # Table 1 col C untouched!
        assert out_ws["C2"].value == 101
        assert out_ws["C5"].value == 104
        # Table 2 col C masked!
        assert "****" in str(out_ws["C96"].value)
        assert "****" in str(out_ws["C97"].value)
    finally:
        out_wb.close()


def test_rare_unlabeled_proper_nouns_extracted_as_opt_in_other(tmp_path: Path) -> None:
    """Standalone unlabeled proper nouns / codenames (青龙, Hydra, BHT-01) must be extracted
    into opt-in 'other', excluding common words, and NEVER auto-masked during direct apply."""
    src_dir = tmp_path / "rare_terms_src"
    src_dir.mkdir(parents=True, exist_ok=True)
    doc = src_dir / "汇报.txt"
    doc.write_text(
        "项目代号：青龙 与 Hydra 联合推进，编号 BHT-01。\n"
        "青龙 负责一期，Hydra 负责二期，BHT-01 已归档。\n"
        "日期 备注 合计 Total Summary Status\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "rare_terms_out"
    cfg = tmp_path / "rare_scan.json"
    cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [],
                "options": {
                    "auto_detect": True,
                    "rename_files": False,
                    "rename_dirs": False,
                    "replace_content": True,
                    "clear_metadata": False,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rc, scan_events, stderr = _run_cli("scan", "--config", str(cfg))
    assert rc == 0, f"scan failed: {stderr}"
    scan_res = next(e for e in scan_events if e["type"] == "result")["data"]
    other_vals = {
        e["value"] for e in scan_res["detected_entities"] if e["entity_type"] == "other"
    }

    assert "青龙" in other_vals
    assert "Hydra" in other_vals
    assert "BHT-01" in other_vals
    for common in ("日期", "备注", "合计", "Total", "Summary", "Status"):
        assert common not in other_vals

    # Direct apply must NOT auto-mask opt-in 'other' rare candidates
    rc, _apply_events, stderr = _run_cli("apply", "--config", str(cfg))
    assert rc == 0, f"apply failed: {stderr}"
    out_text = (out_dir / "汇报.txt").read_text(encoding="utf-8")
    assert "青龙" in out_text
    assert "Hydra" in out_text
    assert "BHT-01" in out_text








