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

    # Auto-number the sanitized root without disturbing either previous output.
    first_default = sample_workspace.parent / f"{sample_workspace.name}_masked"
    first_default.mkdir(parents=True, exist_ok=True)
    (first_default / "keep.txt").write_text("keep", encoding="utf-8")

    safe_base = sample_workspace.name.replace("星辰科技", "公司甲")
    masked_default = sample_workspace.parent / f"{safe_base}_masked"
    masked_default.mkdir()
    (masked_default / "keep.txt").write_text("existing copy", encoding="utf-8")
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
    assert Path(res2["output_dir"]).name == f"{safe_base}_masked_2"
    assert "星辰科技" not in Path(res2["map_path"]).name
    assert (first_default / "keep.txt").read_text(encoding="utf-8") == "keep"
    assert (masked_default / "keep.txt").read_text(encoding="utf-8") == "existing copy"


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


def test_f01_docx_50x3_table_all_cells_replaced(tmp_path: Path) -> None:
    """F01: 50x3 plain Word table must replace all 150 cells with 0 remaining."""
    src_dir = tmp_path / "docx_table"
    src_dir.mkdir()
    docx_path = src_dir / "table50.docx"

    doc = Document()
    table = doc.add_table(rows=50, cols=3)
    for r in range(50):
        for c in range(3):
            table.cell(r, c).text = "星辰标的"
    doc.save(str(docx_path))

    out_dir = tmp_path / "docx_table_out"
    cfg = tmp_path / "cfg.json"
    cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [{"find": "星辰标的", "replace": "脱敏值"}],
                "options": {"replace_content": True, "clear_metadata": True},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    rc, _, stderr = _run_cli("apply", "--config", str(cfg))
    assert rc == 0, stderr

    out_doc = Document(str(out_dir / "table50.docx"))
    remaining = sum(
        1 for r in range(50) for c in range(3) if "星辰标的" in out_doc.tables[0].cell(r, c).text
    )
    replaced = sum(
        1 for r in range(50) for c in range(3) if out_doc.tables[0].cell(r, c).text == "脱敏值"
    )
    assert remaining == 0
    assert replaced == 150


def test_f20_docx_mixed_run_preserves_inline_image(tmp_path: Path) -> None:
    """F20: Mixed Run containing text + inline image must preserve the inline image."""
    import io
    from PIL import Image

    src_dir = tmp_path / "docx_img"
    src_dir.mkdir()
    docx_path = src_dir / "inline_img.docx"

    doc = Document()
    img_buf = io.BytesIO()
    Image.new("RGB", (40, 20), (10, 120, 200)).save(img_buf, format="PNG")
    img_buf.seek(0)
    p = doc.add_paragraph()
    run = p.add_run("Before 星辰标的 ")
    run.add_picture(img_buf)
    doc.save(str(docx_path))

    out_dir = tmp_path / "docx_img_out"
    cfg = tmp_path / "cfg.json"
    cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [{"find": "星辰标的", "replace": "脱敏值"}],
                "options": {"replace_content": True, "clear_metadata": True},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    rc, _, stderr = _run_cli("apply", "--config", str(cfg))
    assert rc == 0, stderr

    out_doc = Document(str(out_dir / "inline_img.docx"))
    assert "脱敏值" in out_doc.paragraphs[0].text
    assert "星辰标的" not in out_doc.paragraphs[0].text
    assert len(out_doc.inline_shapes) == 1


def test_f02_f21_pdf_ocr_image_pixel_redaction_and_case_sensitive_multiline(
    tmp_path: Path,
) -> None:
    """F02: OCR PDF erases embedded image pixels. F21: Case-sensitive multi-line phrase match."""
    import io
    from PIL import Image, ImageDraw

    src_dir = tmp_path / "pdf_audit"
    src_dir.mkdir()
    pdf_path = src_dir / "scan_ocr.pdf"

    scan_im = Image.new("RGB", (400, 120), (255, 255, 255))
    draw = ImageDraw.Draw(scan_im)
    draw.rectangle((40, 30, 260, 70), fill=(0, 0, 0))
    img_bytes = io.BytesIO()
    scan_im.save(img_bytes, format="PNG")

    doc = pymupdf.open()
    page = doc.new_page(width=400, height=260)
    page.insert_image(pymupdf.Rect(0, 0, 400, 120), stream=img_bytes.getvalue())
    page.insert_text((50, 60), "ALPHA_LABEL", fontsize=18, render_mode=3)
    page.insert_text((40, 160), "Project Alpha", fontsize=12)
    page.insert_text((40, 176), "BravoTag", fontsize=12)
    page.insert_text((40, 210), "project alpha", fontsize=12)
    page.insert_text((40, 226), "bravotag", fontsize=12)
    doc.save(str(pdf_path))
    doc.close()

    with pymupdf.open(str(pdf_path)) as orig_pdf:
        orig_xref = orig_pdf[0].get_images()[0][0]
        orig_img_bytes = orig_pdf.extract_image(orig_xref)["image"]

    out_dir = tmp_path / "pdf_audit_out"
    cfg = tmp_path / "cfg.json"
    cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [
                    {"find": "ALPHA_LABEL", "replace": "MASKED", "case_sensitive": True},
                    {"find": "Project Alpha BravoTag", "replace": "MASKED_P", "case_sensitive": True},
                ],
                "options": {"replace_content": True, "clear_metadata": True},
            }
        ),
        encoding="utf-8",
    )
    rc, _, stderr = _run_cli("apply", "--config", str(cfg))
    assert rc == 0, stderr

    with pymupdf.open(str(out_dir / "scan_ocr.pdf")) as out_pdf:
        p = out_pdf[0]
        txt = p.get_text("text")
        assert "ALPHA_LABEL" not in txt
        assert "BravoTag" not in txt
        assert "bravotag" in txt
        imgs = p.get_images()
        if imgs:
            new_img_bytes = out_pdf.extract_image(imgs[0][0])["image"]
            assert new_img_bytes != orig_img_bytes


def test_f09_f14_f19_xlsx_comments_links_sheet_formula_sync_and_pptx_chart_notes(
    tmp_path: Path,
) -> None:
    """F09/F14: Excel comments, hyperlinks, sheet rename formula sync. F09/F19: PPT chart & single-pass notes."""
    from openpyxl.comments import Comment
    from openpyxl.workbook.defined_name import DefinedName
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE

    src_dir = tmp_path / "office_audit"
    src_dir.mkdir()

    xlsx_path = src_dir / "report.xlsx"
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "星辰数据"
    ws1["A1"] = 100
    ws1["A2"] = "链接"
    ws1["A2"].hyperlink = "docs/星辰_附件.pdf"
    ws1["A2"].comment = Comment("星辰批注", "张三丰")
    ws2 = wb.create_sheet("汇总")
    ws2["B1"] = "='星辰数据'!A1*2"
    wb.defined_names.add(DefinedName("TotalRef", attr_text="'星辰数据'!$A$1"))
    wb.save(str(xlsx_path))
    wb.close()

    pptx_path = src_dir / "deck.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chart_data = CategoryChartData()
    chart_data.categories = ["星辰部门", "其他"]
    chart_data.add_series("星辰营收", (10.0, 20.0))
    chart_shape = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(4), Inches(3), chart_data
    )
    chart_shape.chart.has_title = True
    chart_shape.chart.chart_title.text_frame.text = "星辰图表标题"
    slide.notes_slide.notes_text_frame.text = "Notes for Alpha"
    prs.save(str(pptx_path))

    out_dir = tmp_path / "office_audit_out"
    cfg = tmp_path / "cfg.json"
    cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [
                    {"find": "星辰", "replace": "公司甲"},
                    {"find": "Alpha", "replace": "Beta"},
                    {"find": "Beta", "replace": "Gamma"},
                ],
                "options": {"replace_content": True, "clear_metadata": True},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    rc, _, stderr = _run_cli("apply", "--config", str(cfg))
    assert rc == 0, stderr

    out_wb = load_workbook(str(out_dir / "report.xlsx"), data_only=False)
    try:
        assert "公司甲数据" in out_wb.sheetnames
        assert out_wb["汇总"]["B1"].value == "='公司甲数据'!A1*2"
        assert "公司甲数据" in out_wb.defined_names["TotalRef"].attr_text
        c_ws = out_wb["公司甲数据"]
        assert c_ws["A2"].hyperlink.target == "docs/公司甲_附件.pdf"
        assert c_ws["A2"].comment.text == "公司甲批注"
        assert "张三丰" not in str(c_ws["A2"].comment.author or "")
        assert c_ws["A2"].comment.author in ("", "None", None)
    finally:
        out_wb.close()

    out_prs = Presentation(str(out_dir / "deck.pptx"))
    out_slide = out_prs.slides[0]
    assert out_slide.notes_slide.notes_text_frame.text == "Notes for Beta"
    chart_xml = out_slide.shapes[0].chart._chartSpace.xml
    assert "星辰" not in chart_xml
    assert "公司甲图表标题" in chart_xml
    assert "公司甲营收" in chart_xml
    assert "公司甲部门" in chart_xml


def test_f04_f05_f06_f08_f11_f12_f13_security_and_restore_hardening(
    tmp_path: Path,
) -> None:
    """Verify F04 auto-detect direct apply, F05 scoped restore, F06 path safety,
    F08 converter naming, F11 map overwrite block, F12 historical map exclusion, F13 ambiguous restore."""
    from engine.handlers.legacy_converter import _pick_non_colliding_target
    from engine.renamer import _validate_single_entry_name

    # F08: non-colliding target helper
    coll_dir = tmp_path / "f08_coll"
    coll_dir.mkdir()
    (coll_dir / "contract.docx").write_text("existing", encoding="utf-8")
    picked, had_collision = _pick_non_colliding_target(coll_dir / "contract.doc", ".docx")
    assert had_collision is True
    assert picked.name == "contract_converted.docx"

    # F06: entry name validation rejects path separators
    with pytest.raises(ValueError):
        _validate_single_entry_name("sub/name.txt")

    # F04 + F12: direct apply with auto_detect=True + historical map exclusion
    src_dir = tmp_path / "f04_src"
    src_dir.mkdir()
    (src_dir / "note.txt").write_text("手机: 13812345678, 邮箱: alice@example.com", encoding="utf-8")
    (src_dir / "old_cloak_map.json").write_text('{"version": 1}', encoding="utf-8")

    out_dir = tmp_path / "f04_out"
    cfg_f04 = tmp_path / "f04_cfg.json"
    cfg_f04.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [],
                "options": {"auto_detect": True, "replace_content": True},
            }
        ),
        encoding="utf-8",
    )
    rc, events, stderr = _run_cli("apply", "--config", str(cfg_f04))
    assert rc == 0, stderr
    out_txt = (out_dir / "note.txt").read_text(encoding="utf-8")
    assert "13812345678" not in out_txt
    assert "alice@example.com" not in out_txt
    assert not (out_dir / "old_cloak_map.json").exists()
    warn_codes = {e["code"] for e in events if e["type"] == "warning"}
    assert "historical_map_excluded" in warn_codes

    # F11: Manual output_dir blocked if sibling *_cloak_map.json already exists
    f11_out = tmp_path / "f11_out"
    f11_existing_map = tmp_path / "f11_out_cloak_map.json"
    f11_existing_map.write_text('{"keep": true}', encoding="utf-8")
    cfg_f11 = tmp_path / "f11_cfg.json"
    cfg_f11.write_text(
        json.dumps({"source_dir": str(src_dir), "output_dir": str(f11_out), "rules": []}),
        encoding="utf-8",
    )
    rc11, events11, _ = _run_cli("apply", "--config", str(cfg_f11))
    assert rc11 != 0
    assert any(e["type"] == "error" for e in events11)
    assert f11_existing_map.read_text(encoding="utf-8") == '{"keep": true}'

    # F05 + F13: Many-to-one rule skips ambiguous reverse & restore skips untouched/excluded files
    f13_src = tmp_path / "f13_src"
    f13_src.mkdir()
    (f13_src / "a.txt").write_text("Alice and Bob and UniqueX", encoding="utf-8")
    (f13_src / "untouched.txt").write_text("UniqueMask already here", encoding="utf-8")
    f13_out = tmp_path / "f13_out"
    cfg_f13 = tmp_path / "f13_cfg.json"
    cfg_f13.write_text(
        json.dumps(
            {
                "source_dir": str(f13_src),
                "output_dir": str(f13_out),
                "rules": [
                    {"find": "Alice", "replace": "SAME_MASK"},
                    {"find": "Bob", "replace": "SAME_MASK"},
                    {"find": "UniqueX", "replace": "UniqueMask"},
                ],
                "options": {"replace_content": True, "exclude_paths": ["untouched.txt"]},
            }
        ),
        encoding="utf-8",
    )
    rc13, ev13, stderr13 = _run_cli("apply", "--config", str(cfg_f13))
    assert rc13 == 0, stderr13
    map13 = Path(next(e for e in ev13 if e["type"] == "result")["data"]["map_path"])
    f13_restored = tmp_path / "f13_restored"
    rc_r13, ev_r13, stderr_r13 = _run_cli(
        "restore", "--map", str(map13), "--target", str(f13_restored)
    )
    assert rc_r13 == 0, stderr_r13
    r_warns = {e["code"] for e in ev_r13 if e["type"] == "warning"}
    assert "restore_ambiguous_rule" in r_warns
    restored_a = (f13_restored / "a.txt").read_text(encoding="utf-8")
    assert "UniqueX" in restored_a
    assert "SAME_MASK" in restored_a
    assert (f13_restored / "untouched.txt").read_text(encoding="utf-8") == "UniqueMask already here"


def test_v054_docx_footnotes_pptx_embedded_xlsx_and_xlsx_chained_formula_sync(
    tmp_path: Path,
) -> None:
    """Verify v0.5.3 re-audit fixes:
    1. Word generic-Part footnotes.xml redacted cleanly.
    2. PPTX embedded chart workbook redacted cleanly.
    3. Excel chained two-sheet rename (AlphaSheet->BetaSheet, BetaSheet->GammaSheet)
       keeps Summary formula pointing to the sheet whose value is 7 (not 99!).
    """
    import zipfile
    from docx.opc.part import Part
    from docx.opc.packuri import PackURI
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE

    src_dir = tmp_path / "v054_office"
    src_dir.mkdir()

    # 1. Word with generic-Part footnotes.xml (matches how python-docx loads real Word footnotes)
    docx_path = src_dir / "footnotes.docx"
    doc = Document()
    doc.add_paragraph("正文提及：星辰标的")
    fn_xml = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        b'<w:footnote w:id="1"><w:p><w:r><w:t>\xe9\xa1\xb5\xe5\xba\x95\xe8\x84\x9a\xe6\xb3\xa8\xef\xbc\x9a\xe6\x98\x9f\xe8\xbe\xb0\xe6\xa0\x87\xe7\x9a\x84</w:t></w:r></w:p></w:footnote>'
        b"</w:footnotes>"
    )
    fn_part = Part(
        PackURI("/word/footnotes.xml"),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
        fn_xml,
        doc.part.package,
    )
    doc.part.relate_to(
        fn_part,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes",
    )
    doc.save(str(docx_path))

    # 2. PPTX with embedded chart workbook (ppt/embeddings/*.xlsx)
    pptx_path = src_dir / "chart_deck.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    cdata = CategoryChartData()
    cdata.categories = ["星辰标的分类", "常规分类"]
    cdata.add_series("星辰标的系列", (12.0, 34.0))
    slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(4), Inches(3), cdata
    )
    prs.save(str(pptx_path))

    # 3. Excel with chained two-sheet rename: AlphaSheet (7) -> BetaSheet, BetaSheet (99) -> GammaSheet
    xlsx_path = src_dir / "chained_sheets.xlsx"
    wb = Workbook()
    ws_a = wb.active
    ws_a.title = "AlphaSheet"
    ws_a["A1"] = 7
    ws_b = wb.create_sheet("BetaSheet")
    ws_b["A1"] = 99
    ws_sum = wb.create_sheet("Summary")
    ws_sum["A1"] = "=AlphaSheet!A1"
    wb.save(str(xlsx_path))
    wb.close()

    out_dir = tmp_path / "v054_office_out"
    cfg = tmp_path / "cfg.json"
    cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [
                    {"find": "星辰标的", "replace": "脱敏主体"},
                    {"find": "AlphaSheet", "replace": "BetaSheet"},
                    {"find": "BetaSheet", "replace": "GammaSheet"},
                ],
                "options": {"replace_content": True, "clear_metadata": True},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    rc, _, stderr = _run_cli("apply", "--config", str(cfg))
    assert rc == 0, stderr

    # Verify Word footnotes.xml
    with zipfile.ZipFile(out_dir / "footnotes.docx", "r") as zf:
        fn_out = zf.read("word/footnotes.xml").decode("utf-8")
        assert "星辰标的" not in fn_out
        assert "脱敏主体" in fn_out

    # Verify PPTX embedded Excel workbook
    with zipfile.ZipFile(out_dir / "chart_deck.pptx", "r") as zf:
        embed_names = [n for n in zf.namelist() if n.startswith("ppt/embeddings/") and n.endswith(".xlsx")]
        assert embed_names, "Expected embedded chart workbook in pptx"
        embed_path = tmp_path / "extracted_chart.xlsx"
        embed_path.write_bytes(zf.read(embed_names[0]))
    ewb = load_workbook(str(embed_path), data_only=False)
    try:
        vals = [
            str(v)
            for ws in ewb.worksheets
            for row in ws.iter_rows(values_only=True)
            for v in row
            if v is not None
        ]
        joined_embed = "\n".join(vals)
        assert "星辰标的" not in joined_embed
        assert "脱敏主体" in joined_embed
    finally:
        ewb.close()

    # Verify Excel two-sheet chained rename & formula target value stays 7 (NOT 99!)
    out_wb = load_workbook(str(out_dir / "chained_sheets.xlsx"), data_only=False)
    try:
        assert set(out_wb.sheetnames) == {"BetaSheet", "GammaSheet", "Summary"}
        assert out_wb["BetaSheet"]["A1"].value == 7
        assert out_wb["GammaSheet"]["A1"].value == 99
        formula = str(out_wb["Summary"]["A1"].value)
        assert "BetaSheet" in formula
        assert "GammaSheet" not in formula
    finally:
        out_wb.close()


def test_v054_pdf_aux_content_and_excluded_or_unsupported_file_warnings(
    tmp_path: Path,
) -> None:
    """Verify PDF annotations/bookmarks/attachments redaction + excluded & unsupported warnings."""
    import zipfile

    src_dir = tmp_path / "v054_pdf_warn"
    src_dir.mkdir()

    # 1. PDF with annotation, TOC bookmark, and embedded attachment
    pdf_path = src_dir / "aux_doc.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Main body: ORCHID_ITEM", fontsize=12)
    annot = page.add_text_annot((100, 100), "Note about ORCHID_ITEM")
    annot.set_info(title="AuthorName", subject="ORCHID_ITEM subject")
    annot.update()
    doc.set_toc([[1, "Section ORCHID_ITEM", 1]])
    doc.embfile_add("ORCHID_ITEM_attach.txt", b"attachment bytes", desc="ORCHID_ITEM desc")
    doc.save(str(pdf_path))
    doc.close()

    # 2. Excluded text file + unsupported .zip file
    (src_dir / "skip_me.txt").write_text("ORCHID_ITEM untouched", encoding="utf-8")
    with zipfile.ZipFile(src_dir / "bundle.zip", "w") as zf:
        zf.writestr("inner.txt", "ORCHID_ITEM inside zip")

    out_dir = tmp_path / "v054_pdf_warn_out"
    cfg = tmp_path / "cfg.json"
    cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [{"find": "ORCHID_ITEM", "replace": "MASKED_ITEM"}],
                "options": {
                    "replace_content": True,
                    "clear_metadata": True,
                    "exclude_paths": ["skip_me.txt"],
                },
            }
        ),
        encoding="utf-8",
    )
    rc, events, stderr = _run_cli("apply", "--config", str(cfg))
    assert rc == 0, stderr

    warn_codes = {e["code"] for e in events if e["type"] == "warning"}
    assert "excluded_file_unmodified" in warn_codes
    assert "unsupported_file_unscanned" in warn_codes
    assert "pdf_embedded_attachment_review" in warn_codes

    with pymupdf.open(str(out_dir / "aux_doc.pdf")) as out_pdf:
        assert "ORCHID_ITEM" not in out_pdf[0].get_text("text")
        annots = list(out_pdf[0].annots() or [])
        assert annots
        info = annots[0].info or {}
        assert "ORCHID_ITEM" not in (info.get("content") or "")
        assert "MASKED_ITEM" in (info.get("content") or "")
        assert "ORCHID_ITEM" not in (info.get("subject") or "")
        toc = out_pdf.get_toc()
        assert toc and "ORCHID_ITEM" not in toc[0][1] and "MASKED_ITEM" in toc[0][1]
        emb_names = out_pdf.embfile_names()
        assert emb_names and all("ORCHID_ITEM" not in n for n in emb_names)


def test_v054_restore_collision_protection_and_legacy_doc_auto_detect(
    tmp_path: Path,
) -> None:
    """Verify:
    1. ORCHID / PUBLIC / orchid restore does NOT corrupt PUBLIC or orchid into ORCHID.
    2. Chained rules (TermA->TermB, TermB->TermC) emit restore_ambiguous_rule warning.
    3. Legacy .doc auto_detect redacts email after conversion (on macOS with textutil).
    """
    src_dir = tmp_path / "v054_restore_src"
    src_dir.mkdir()
    (src_dir / "mixed.txt").write_text("ORCHID / PUBLIC / orchid", encoding="utf-8")
    (src_dir / "chain.txt").write_text("TermA and TermB", encoding="utf-8")

    out_dir = tmp_path / "v054_restore_out"
    cfg = tmp_path / "cfg.json"
    cfg.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [
                    {"find": "ORCHID", "replace": "PUBLIC", "case_sensitive": False},
                    {"find": "TermA", "replace": "TermB", "case_sensitive": True},
                    {"find": "TermB", "replace": "TermC", "case_sensitive": True},
                ],
                "options": {"replace_content": True},
            }
        ),
        encoding="utf-8",
    )
    rc, ev_apply, stderr = _run_cli("apply", "--config", str(cfg))
    assert rc == 0, stderr
    map_path = Path(next(e for e in ev_apply if e["type"] == "result")["data"]["map_path"])

    restored_dir = tmp_path / "v054_restore_back"
    rc_r, ev_r, stderr_r = _run_cli(
        "restore", "--map", str(map_path), "--target", str(restored_dir)
    )
    assert rc_r == 0, stderr_r
    r_warns = [e for e in ev_r if e["type"] == "warning" and e["code"] == "restore_ambiguous_rule"]
    assert len(r_warns) >= 2
    # Must NOT have corrupted PUBLIC / orchid into ORCHID / ORCHID / ORCHID
    restored_mixed = (restored_dir / "mixed.txt").read_text(encoding="utf-8")
    assert restored_mixed != "ORCHID / ORCHID / ORCHID"

    # Legacy .doc auto_detect email redaction (macOS textutil)
    if sys.platform == "darwin" and Path("/usr/bin/textutil").exists():
        leg_src = tmp_path / "v054_leg_src"
        leg_src.mkdir()
        seed_docx = tmp_path / "seed_email.docx"
        sdoc = Document()
        sdoc.add_paragraph("联系邮箱：legacy.audit@example.com")
        sdoc.save(str(seed_docx))
        leg_doc = leg_src / "old_contact.doc"
        proc = subprocess.run(
            ["/usr/bin/textutil", "-convert", "doc", str(seed_docx), "-output", str(leg_doc)],
            capture_output=True,
        )
        if proc.returncode == 0 and leg_doc.exists():
            leg_out = tmp_path / "v054_leg_out"
            leg_cfg = tmp_path / "leg_cfg.json"
            leg_cfg.write_text(
                json.dumps(
                    {
                        "source_dir": str(leg_src),
                        "output_dir": str(leg_out),
                        "rules": [],
                        "options": {"auto_detect": True, "replace_content": True},
                    }
                ),
                encoding="utf-8",
            )
            rc_l, _, stderr_l = _run_cli("apply", "--config", str(leg_cfg))
            assert rc_l == 0, stderr_l
            conv_docx = leg_out / "old_contact.docx"
            assert conv_docx.exists()
            cdoc = Document(str(conv_docx))
            body_text = "\n".join(p.text for p in cdoc.paragraphs)
            assert "legacy.audit@example.com" not in body_text






