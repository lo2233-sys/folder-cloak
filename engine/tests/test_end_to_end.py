"""End-to-end pytest suite for Folder Cloak Python CLI engine.

Generates nested Chinese directories and realistic .docx/.xlsx/.pptx/.pdf fixtures,
then verifies the full pipeline:
  scan -> apply -> verify formatting/formulas/PDF physical redaction/metadata -> restore
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pymupdf
import pytest
from docx import Document
from openpyxl import Workbook, load_workbook
from pptx import Presentation
from pptx.util import Inches

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_cli(*args: str) -> tuple[int, list[dict[str, Any]], str]:
    """Run engine.cli as a subprocess and parse stdout as JSON Lines."""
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
        parsed = json.loads(line)
        assert "type" in parsed, f"Missing 'type' field in JSON Line: {parsed}"
        events.append(parsed)
    return proc.returncode, events, proc.stderr


def _create_sample_docx(path: Path) -> None:
    doc = Document()
    doc.core_properties.author = "张三丰"
    doc.core_properties.last_modified_by = "李四"

    # Cross-Run split text: "张三丰" split across 3 runs with distinct formatting
    p = doc.add_paragraph()
    r1 = p.add_run("甲方代表：张")
    r1.bold = True
    r2 = p.add_run("三")
    r2.bold = True
    r3 = p.add_run("丰先生，隶属星辰科技有限公司。")
    r3.italic = True

    # Table cell
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "签约单位"
    table.cell(0, 1).text = "星辰科技有限公司（简称星辰科技）"

    # Header & Footer (including mixed-case ASCII term)
    section = doc.sections[0]
    section.header.paragraphs[0].text = "机密文档 - 星辰科技 - acme_secret"
    section.footer.paragraphs[0].text = "联系人：张三丰"

    doc.save(str(path))


def _create_sample_xlsx(path: Path) -> None:
    wb = Workbook()
    wb.properties.creator = "张三丰"
    wb.properties.lastModifiedBy = "王五"

    ws = wb.active
    ws.title = "星辰科技_汇总"
    ws["A1"] = "客户：星辰科技有限公司"
    ws["B1"] = "负责人：张三丰"
    # Formula containing sensitive keyword — must be preserved & reported as warning
    ws["C1"] = '=IF(A1="客户：星辰科技有限公司", 100, 0)'
    ws["D1"] = 42

    wb.save(str(path))
    wb.close()


def _create_sample_pptx(path: Path) -> None:
    prs = Presentation()
    prs.core_properties.author = "张三丰"
    prs.core_properties.last_modified_by = "赵六"

    blank_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank_layout)

    # Textbox with cross-Run split "张三丰"
    tb = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(8), Inches(1))
    tf = tb.text_frame
    p = tf.paragraphs[0]
    run1 = p.add_run()
    run1.text = "汇报人：张"
    run1.font.bold = True
    run2 = p.add_run()
    run2.text = "三丰"
    run2.font.italic = True

    # Table on slide
    tbl_shape = slide.shapes.add_table(1, 2, Inches(0.5), Inches(1.8), Inches(6), Inches(0.8))
    tbl_shape.table.cell(0, 0).text = "项目方"
    tbl_shape.table.cell(0, 1).text = "星辰科技"

    # GroupShape containing a nested textbox
    group = slide.shapes.add_group_shape()
    child_tb = group.shapes.add_textbox(Inches(0.5), Inches(3.0), Inches(5), Inches(0.8))
    child_tb.text_frame.text = "组合框内容：星辰科技有限公司机密"

    # Speaker notes
    notes_slide = slide.notes_slide
    notes_slide.notes_text_frame.text = "演讲备注：请张三丰确认 ACME_SECRET 报价"

    prs.save(str(path))


def _create_sample_pdf(path: Path) -> None:
    doc = pymupdf.open()
    doc.set_metadata(
        {
            "author": "张三丰",
            "creator": "InternalPDFTool",
            "producer": "TestProducer",
            "title": "星辰科技合同",
        }
    )

    # Page 1: searchable text (both ASCII and CJK)
    page1 = doc.new_page()
    page1.insert_text(
        (72, 72),
        "Confidential Contract for ACME_SECRET project.",
        fontsize=12,
        fontname="helv",
    )
    page1.insert_text(
        (72, 110),
        "Primary Contact: ZhangSanfeng at ACME_SECRET Corp.",
        fontsize=12,
        fontname="helv",
    )
    page1.insert_text(
        (72, 150),
        "甲方单位：星辰科技有限公司，代表：张三丰。",
        fontsize=12,
        fontname="china-s",
    )

    # Page 2: almost empty page (simulating a scanned image-only page)
    page2 = doc.new_page()
    page2.draw_rect(pymupdf.Rect(50, 50, 300, 200), color=(0.2, 0.2, 0.2))

    doc.save(str(path))
    doc.close()


@pytest.fixture()
def sample_workspace(tmp_path: Path) -> Path:
    """Create a nested Chinese folder tree with all 4 document formats."""
    src_root = tmp_path / "客户资料_星辰科技"
    nested_dir = src_root / "星辰科技_2026项目" / "核心合同_张三丰"
    nested_dir.mkdir(parents=True, exist_ok=True)

    _create_sample_docx(nested_dir / "星辰科技_张三丰_合作协议.docx")
    _create_sample_xlsx(nested_dir / "星辰科技_财务明细.xlsx")
    _create_sample_pptx(nested_dir / "星辰科技_汇报材料.pptx")
    _create_sample_pdf(nested_dir / "星辰科技_合同扫描件.pdf")
    return src_root


def test_end_to_end_scan_apply_verify_restore(
    sample_workspace: Path, tmp_path: Path
) -> None:
    output_dir = tmp_path / "masked_output"
    restored_dir = tmp_path / "restored_output"
    config_path = tmp_path / "task.json"

    task_cfg = {
        "source_dir": str(sample_workspace),
        "output_dir": str(output_dir),
        "rules": [
            {"find": "星辰科技有限公司", "replace": "主体甲"},
            {"find": "星辰科技", "replace": "公司甲"},
            {"find": "张三丰", "replace": "人物A"},
            {"find": "ZhangSanfeng", "replace": "Person_A"},
            {"find": "ACME_SECRET", "replace": "PROJECT_X", "case_sensitive": False},
        ],
        "options": {
            "rename_files": True,
            "rename_dirs": True,
            "replace_content": True,
            "clear_metadata": True,
            "case_sensitive": False,
            "anonymous_mode": False,
        },
    }
    config_path.write_text(
        json.dumps(task_cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 1. SCAN (Dry-Run)
    rc, scan_events, stderr = _run_cli("scan", "--config", str(config_path))
    assert rc == 0, f"scan failed: {stderr}"

    event_types = {e["type"] for e in scan_events}
    assert {"progress", "warning", "result"}.issubset(event_types)

    warning_codes = {e["code"] for e in scan_events if e["type"] == "warning"}
    assert "xlsx_formula_sensitive_hit" in warning_codes
    assert "pdf_suspected_scan" in warning_codes

    scan_result = next(e for e in scan_events if e["type"] == "result")["data"]
    assert scan_result["summary"]["dirs_to_rename"] == 2
    assert scan_result["summary"]["files_with_hits"] == 4
    # Dry-run must never create output_dir
    assert not output_dir.exists()

    # 2. APPLY
    rc, apply_events, stderr = _run_cli("apply", "--config", str(config_path))
    assert rc == 0, f"apply failed: {stderr}"

    apply_result = next(e for e in apply_events if e["type"] == "result")["data"]
    map_path = Path(apply_result["map_path"])
    assert map_path.exists()
    # Map file must be stored OUTSIDE output_dir so sharing output_dir never leaks originals
    assert map_path == output_dir.parent / f"{output_dir.name}_cloak_map.json"
    assert not (output_dir / "cloak_map.json").exists()

    # Original source directory must remain 100% untouched
    orig_nested = sample_workspace / "星辰科技_2026项目" / "核心合同_张三丰"
    assert (orig_nested / "星辰科技_张三丰_合作协议.docx").exists()

    # Masked directory must have renamed folders & files
    masked_nested = output_dir / "公司甲_2026项目" / "核心合同_人物A"
    masked_docx = masked_nested / "公司甲_人物A_合作协议.docx"
    masked_xlsx = masked_nested / "公司甲_财务明细.xlsx"
    masked_pptx = masked_nested / "公司甲_汇报材料.pptx"
    masked_pdf = masked_nested / "公司甲_合同扫描件.pdf"

    assert masked_docx.exists()
    assert masked_xlsx.exists()
    assert masked_pptx.exists()
    assert masked_pdf.exists()

    # 3. Verify DOCX (cross-Run, formatting preserved, longest-first, header/footer, metadata)
    doc = Document(str(masked_docx))
    p0 = doc.paragraphs[0]
    assert p0.text == "甲方代表：人物A先生，隶属主体甲。"
    assert p0.runs[0].bold is True
    assert p0.runs[2].italic is True
    assert doc.tables[0].cell(0, 1).text == "主体甲（简称公司甲）"
    assert doc.sections[0].header.paragraphs[0].text == "机密文档 - 公司甲 - PROJECT_X"
    assert doc.sections[0].footer.paragraphs[0].text == "联系人：人物A"
    assert doc.core_properties.author == ""
    assert doc.core_properties.last_modified_by == ""

    # 4. Verify XLSX (sheet name, string cells, formula protected, metadata)
    wb = load_workbook(str(masked_xlsx), data_only=False)
    try:
        assert wb.sheetnames == ["公司甲_汇总"]
        ws = wb["公司甲_汇总"]
        assert ws["A1"].value == "客户：主体甲"
        assert ws["B1"].value == "负责人：人物A"
        # Formula must remain completely intact!
        assert ws["C1"].value == '=IF(A1="客户：星辰科技有限公司", 100, 0)'
        assert ws["D1"].value == 42
        assert not wb.properties.creator
        assert not wb.properties.lastModifiedBy
    finally:
        wb.close()

    # 5. Verify PPTX (cross-Run, table, GroupShape, speaker notes, metadata)
    prs = Presentation(str(masked_pptx))
    slide = prs.slides[0]
    all_slide_texts: list[str] = []

    def _collect_texts(shapes: Any) -> None:
        for s in shapes:
            if hasattr(s, "shapes"):
                _collect_texts(s.shapes)
            if getattr(s, "has_text_frame", False):
                all_slide_texts.append(s.text_frame.text)
            if getattr(s, "has_table", False):
                for row in s.table.rows:
                    for cell in row.cells:
                        all_slide_texts.append(cell.text_frame.text)

    _collect_texts(slide.shapes)
    joined_ppt = "\n".join(all_slide_texts)
    assert "汇报人：人物A" in joined_ppt
    assert "公司甲" in joined_ppt
    assert "组合框内容：主体甲机密" in joined_ppt
    assert "星辰科技" not in joined_ppt
    assert "张三丰" not in joined_ppt
    assert slide.notes_slide.notes_text_frame.text == "演讲备注：请人物A确认 PROJECT_X 报价"
    assert prs.core_properties.author == ""
    assert prs.core_properties.last_modified_by == ""

    # 6. Verify PDF (true physical redaction: zero plaintext residue + metadata cleared)
    pdf_doc = pymupdf.open(str(masked_pdf))
    try:
        p1 = pdf_doc[0]
        extracted = p1.get_text("text")
        assert "ACME_SECRET" not in extracted
        assert "ZhangSanfeng" not in extracted
        assert "星辰科技有限公司" not in extracted
        assert "张三丰" not in extracted
        assert p1.search_for("ACME_SECRET") == []
        assert p1.search_for("ZhangSanfeng") == []
        assert p1.search_for("张三丰") == []
        # Metadata cleared
        meta = pdf_doc.metadata or {}
        assert meta.get("author", "") == ""
        assert meta.get("creator", "") == ""
    finally:
        pdf_doc.close()

    # 7. RESTORE
    rc, restore_events, stderr = _run_cli(
        "restore", "--map", str(map_path), "--target", str(restored_dir)
    )
    assert rc == 0, f"restore failed: {stderr}"

    restored_nested = restored_dir / "星辰科技_2026项目" / "核心合同_张三丰"
    restored_docx = restored_nested / "星辰科技_张三丰_合作协议.docx"
    restored_xlsx = restored_nested / "星辰科技_财务明细.xlsx"
    restored_pptx = restored_nested / "星辰科技_汇报材料.pptx"
    restored_pdf = restored_nested / "星辰科技_合同扫描件.pdf"

    assert restored_docx.exists()
    assert restored_xlsx.exists()
    assert restored_pptx.exists()
    assert restored_pdf.exists()

    # Reversible Office content should also be restored back to original terms
    r_doc = Document(str(restored_docx))
    assert "张三丰" in r_doc.paragraphs[0].text
    assert "星辰科技有限公司" in r_doc.paragraphs[0].text

    r_wb = load_workbook(str(restored_xlsx), data_only=False)
    try:
        assert r_wb.sheetnames == ["星辰科技_汇总"]
        assert r_wb["星辰科技_汇总"]["A1"].value == "客户：星辰科技有限公司"
    finally:
        r_wb.close()


def test_anonymous_mode_and_restore(sample_workspace: Path, tmp_path: Path) -> None:
    output_dir = tmp_path / "anon_masked"
    restored_dir = tmp_path / "anon_restored"
    config_path = tmp_path / "anon_task.json"

    task_cfg = {
        "source_dir": str(sample_workspace),
        "output_dir": str(output_dir),
        "rules": [],
        "options": {
            "rename_files": True,
            "rename_dirs": True,
            "replace_content": False,
            "clear_metadata": False,
            "anonymous_mode": True,
        },
    }
    config_path.write_text(json.dumps(task_cfg, ensure_ascii=False), encoding="utf-8")

    rc, apply_events, stderr = _run_cli("apply", "--config", str(config_path))
    assert rc == 0, f"apply failed: {stderr}"

    # Verify anonymous names exist and cloak_map.json is NOT inside output_dir
    assert not (output_dir / "cloak_map.json").exists()
    masked_files = [p.name for p in output_dir.rglob("*") if p.is_file()]
    assert all(name.startswith("File_") for name in masked_files)
    assert len(masked_files) == 4

    apply_result = next(e for e in apply_events if e["type"] == "result")["data"]
    map_path = Path(apply_result["map_path"])
    assert map_path.exists()
    rc, _, stderr = _run_cli(
        "restore", "--map", str(map_path), "--target", str(restored_dir)
    )
    assert rc == 0, f"restore failed: {stderr}"

    expected = (
        restored_dir
        / "星辰科技_2026项目"
        / "核心合同_张三丰"
        / "星辰科技_张三丰_合作协议.docx"
    )
    assert expected.exists()


def test_safety_prevents_overwriting_source_dir(
    sample_workspace: Path, tmp_path: Path
) -> None:
    config_path = tmp_path / "bad_task.json"
    config_path.write_text(
        json.dumps(
            {
                "source_dir": str(sample_workspace),
                "output_dir": str(sample_workspace),
                "rules": [{"find": "星辰科技", "replace": "公司甲"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rc, events, _ = _run_cli("apply", "--config", str(config_path))
    assert rc != 0
    assert any(e["type"] == "error" for e in events)


def test_safety_blocks_nonempty_output_dir_and_auto_increments_default(
    sample_workspace: Path, tmp_path: Path
) -> None:
    existing_dir = tmp_path / "existing_important_folder"
    existing_dir.mkdir(parents=True, exist_ok=True)
    precious_file = existing_dir / "do_not_delete.txt"
    precious_file.write_text("important user data", encoding="utf-8")

    config_path = tmp_path / "nonempty_task.json"
    config_path.write_text(
        json.dumps(
            {
                "source_dir": str(sample_workspace),
                "output_dir": str(existing_dir),
                "rules": [{"find": "星辰科技", "replace": "公司甲"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rc, events, _ = _run_cli("apply", "--config", str(config_path))
    assert rc != 0
    assert any(e["type"] == "error" for e in events)
    # Pre-existing user file must remain 100% intact
    assert precious_file.exists()
    assert precious_file.read_text(encoding="utf-8") == "important user data"

    # Omitting output_dir should auto-increment if <source>_masked already exists
    first_default = sample_workspace.parent / f"{sample_workspace.name}_masked"
    first_default.mkdir(parents=True, exist_ok=True)
    (first_default / "keep.txt").write_text("keep", encoding="utf-8")

    auto_cfg = tmp_path / "auto_task.json"
    auto_cfg.write_text(
        json.dumps(
            {
                "source_dir": str(sample_workspace),
                "rules": [{"find": "星辰科技", "replace": "公司甲"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    rc2, events2, stderr2 = _run_cli("apply", "--config", str(auto_cfg))
    assert rc2 == 0, f"auto-increment apply failed: {stderr2}"
    res2 = next(e for e in events2 if e["type"] == "result")["data"]
    assert Path(res2["output_dir"]).name == f"{sample_workspace.name}_masked_2"
    assert (first_default / "keep.txt").exists()


def test_text_formats_xlsm_and_legacy_doc_conversion(tmp_path: Path) -> None:
    """Verify .md (UTF-8), .txt (GB18030), .csv, .json, .xlsm, and .doc auto-conversion."""
    src_dir = tmp_path / "综合文档_星辰科技"
    src_dir.mkdir(parents=True, exist_ok=True)

    # 1. Markdown (UTF-8)
    (src_dir / "星辰科技_说明.md").write_text(
        "# 星辰科技有限公司项目纪要\n\n负责人：张三丰\n", encoding="utf-8"
    )
    # 2. Plain text (GB18030 / GBK encoding common on Windows)
    (src_dir / "星辰科技_清单.txt").write_bytes(
        "客户：星辰科技\r\n联系人：张三丰\r\n".encode("gb18030")
    )
    # 3. CSV & JSON
    (src_dir / "星辰科技_名单.csv").write_text(
        "company,owner\n星辰科技有限公司,张三丰\n", encoding="utf-8"
    )
    (src_dir / "config_星辰科技.json").write_text(
        json.dumps({"client": "星辰科技", "contact": "张三丰"}, ensure_ascii=False),
        encoding="utf-8",
    )

    # 4. .xlsm (macro-enabled workbook)
    xlsm_path = src_dir / "星辰科技_报表.xlsm"
    _create_sample_xlsx(xlsm_path)

    # 5. Real legacy .doc file (generated via macOS textutil if available)
    created_legacy_doc = False
    if sys.platform == "darwin" and Path("/usr/bin/textutil").exists():
        tmp_docx = tmp_path / "seed.docx"
        _create_sample_docx(tmp_docx)
        legacy_doc = src_dir / "星辰科技_旧版合同.doc"
        proc = subprocess.run(
            ["/usr/bin/textutil", "-convert", "doc", str(tmp_docx), "-output", str(legacy_doc)],
            capture_output=True,
        )
        if proc.returncode == 0 and legacy_doc.exists():
            created_legacy_doc = True

    output_dir = tmp_path / "out_masked"
    restored_dir = tmp_path / "out_restored"
    cfg_path = tmp_path / "task.json"
    cfg_path.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(output_dir),
                "rules": [
                    {"find": "星辰科技有限公司", "replace": "主体甲"},
                    {"find": "星辰科技", "replace": "公司甲"},
                    {"find": "张三丰", "replace": "人物A"},
                ],
                "options": {
                    "rename_files": True,
                    "rename_dirs": True,
                    "replace_content": True,
                    "clear_metadata": True,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # Apply
    rc, apply_events, stderr = _run_cli("apply", "--config", str(cfg_path))
    assert rc == 0, f"apply failed: {stderr}"

    # Verify Markdown, GB18030 txt, CSV, JSON
    md_out = output_dir / "公司甲_说明.md"
    assert md_out.read_text(encoding="utf-8") == "# 主体甲项目纪要\n\n负责人：人物A\n"

    txt_out = output_dir / "公司甲_清单.txt"
    # Preserved GB18030 encoding!
    assert txt_out.read_bytes().decode("gb18030") == "客户：公司甲\r\n联系人：人物A\r\n"

    csv_out = output_dir / "公司甲_名单.csv"
    assert "主体甲,人物A" in csv_out.read_text(encoding="utf-8")

    json_out = output_dir / "config_公司甲.json"
    parsed_json = json.loads(json_out.read_text(encoding="utf-8"))
    assert parsed_json == {"client": "公司甲", "contact": "人物A"}

    # Verify .xlsm
    xlsm_out = output_dir / "公司甲_报表.xlsm"
    assert xlsm_out.exists()
    wb = load_workbook(str(xlsm_out), data_only=False)
    try:
        assert wb.sheetnames == ["公司甲_汇总"]
        assert wb["公司甲_汇总"]["A1"].value == "客户：主体甲"
    finally:
        wb.close()

    # Verify legacy .doc was auto-converted to .docx, redacted, and unmasked .doc removed
    if created_legacy_doc:
        assert not (output_dir / "公司甲_旧版合同.doc").exists()
        assert not (output_dir / "星辰科技_旧版合同.doc").exists()
        converted_docx = output_dir / "公司甲_旧版合同.docx"
        assert converted_docx.exists()
        c_doc = Document(str(converted_docx))
        full_text = "\n".join(p.text for p in c_doc.paragraphs)
        assert "人物A" in full_text
        assert "张三丰" not in full_text
        assert "星辰科技" not in full_text
        warning_codes = {e["code"] for e in apply_events if e["type"] == "warning"}
        assert "legacy_office_converted" in warning_codes

    # Verify restore brings back plain text & xlsm content + filenames
    assert not (output_dir / "cloak_map.json").exists()
    apply_result = next(e for e in apply_events if e["type"] == "result")["data"]
    map_path = Path(apply_result["map_path"])
    rc, _, stderr = _run_cli("restore", "--map", str(map_path), "--target", str(restored_dir))
    assert rc == 0, f"restore failed: {stderr}"
    assert "星辰科技有限公司" in (restored_dir / "星辰科技_说明.md").read_text(encoding="utf-8")
    assert "张三丰" in (restored_dir / "星辰科技_清单.txt").read_bytes().decode("gb18030")


def test_restore_sibling_map_never_copies_parent_dir_and_protects_saved_map(
    tmp_path: Path,
) -> None:
    """Regression test for v0.5.2 self-review findings:
    1. If a sibling *_cloak_map.json's masked dir is missing, restore MUST NOT fall back to parent dir.
    2. If both masked dir and *_cloak_map.json are moved together, restore finds the sibling dir.
    3. Auto-increment skips <src>_masked when <src>_masked_cloak_map.json exists even if dir was deleted.
    """
    import shutil

    desktop_like = tmp_path / "Desktop"
    desktop_like.mkdir()
    (desktop_like / "unrelated_secret.txt").write_text("do not copy me", encoding="utf-8")

    src_dir = desktop_like / "合同"
    src_dir.mkdir()
    (src_dir / "星辰科技.txt").write_text("星辰科技", encoding="utf-8")

    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "rules": [{"find": "星辰科技", "replace": "公司甲"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # First run creates 合同_masked and 合同_masked_cloak_map.json
    rc, events, stderr = _run_cli("apply", "--config", str(cfg_path))
    assert rc == 0, stderr
    res1 = next(e for e in events if e["type"] == "result")["data"]
    out1 = Path(res1["output_dir"])
    map1 = Path(res1["map_path"])
    assert out1.name == "合同_masked"
    assert map1.name == "合同_masked_cloak_map.json"

    # Case 2: Move both out1 and map1 together into a new folder -> restore still works via sibling inference
    moved_parent = tmp_path / "MovedArchive"
    moved_parent.mkdir()
    moved_out = moved_parent / out1.name
    moved_map = moved_parent / map1.name
    shutil.move(str(out1), str(moved_out))
    shutil.copy2(str(map1), str(moved_map))
    # Delete original out1 (already moved) while keeping map1 on desktop_like

    restored_moved = tmp_path / "restored_moved"
    rc_mv, _, stderr_mv = _run_cli(
        "restore", "--map", str(moved_map), "--target", str(restored_moved)
    )
    assert rc_mv == 0, f"restore after move failed: {stderr_mv}"
    assert (restored_moved / "星辰科技.txt").exists()

    # Case 1: Restore using orphaned map1 on desktop_like (where 合同_masked no longer exists)
    # MUST fail cleanly and NEVER copy desktop_like/unrelated_secret.txt!
    bad_restore_target = tmp_path / "should_not_copy_desktop"
    rc_bad, events_bad, _ = _run_cli(
        "restore", "--map", str(map1), "--target", str(bad_restore_target)
    )
    assert rc_bad != 0
    assert any(e["type"] == "error" for e in events_bad)
    assert not (bad_restore_target / "unrelated_secret.txt").exists()

    # Case 3: Re-running apply with omitted output_dir while map1 still exists on desktop_like
    # MUST auto-increment to 合同_masked_2 so map1 is never overwritten!
    rc2, events2, stderr2 = _run_cli("apply", "--config", str(cfg_path))
    assert rc2 == 0, stderr2
    res2 = next(e for e in events2 if e["type"] == "result")["data"]
    assert Path(res2["output_dir"]).name == "合同_masked_2"
    assert Path(res2["map_path"]).name == "合同_masked_2_cloak_map.json"
    assert map1.exists()


