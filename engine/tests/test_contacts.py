"""Recognition and physical output checks using generated documents only."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
import pytest
from openpyxl import Workbook, load_workbook

from engine.contacts import contact_key
from engine.handlers import image_handler
from engine.handlers.image_handler import OcrLine, OcrWord
from engine.privacy_detector import PrivacyDetector
from engine.protocol import TaskConfig
from engine.renamer import apply_task
from engine.scanner import scan_directory


def _config(src, **options):
    return TaskConfig.from_dict({"source_dir": str(src), "options": {"auto_detect": True, **options}})


def _values(text, **options):
    return {(e.entity_type, e.value) for e in PrivacyDetector(**options).extract(text)}


@pytest.mark.parametrize(
    ("line", "person", "number"),
    [
        ("姓 名：张 三 丰  联系电话：１３８ ００１３ ８０００", "张 三 丰", "１３８ ００１３ ８０００"),
        ("项目负责人 李明华 座机 010-87654321", "李明华", "010-87654321"),
        ("经办人：王晓东电话：+86 139-1234-5678", "王晓东", "+86 139-1234-5678"),
        ("周小雨  158 0000 1111", "周小雨", "158 0000 1111"),
        ("姓名：郑文博办公电话：010-8800 1357", "郑文博", "010-8800 1357"),
        ("复核人：欧阳明月\n电话：137 1234\n5678", "欧阳明月", "137 1234\n5678"),
        ("咨询电话：（028）12345678-8001（李雷）", "李雷", "（028）12345678-8001"),
        ("陈 建 国  1 3 8 0 0 1 3 8 0 0 0", "陈 建 国", "1 3 8 0 0 1 3 8 0 0 0"),
        ("申请人姓名：石小明  办公电话：+86 (10) 6388 8877", "石小明", "+86 (10) 6388 8877"),
        ("请联系王海（13512345678）办理。", "王海", "13512345678"),
        ("联系人\n李四\n座机：8765432", "李四", "8765432"),
        ("刘敏（电话：021 6666 8888 转 302）", "刘敏", "021 6666 8888 转 302"),
        ("值班员：张小明  电话：0086 138 0013 8000", "张小明", "0086 138 0013 8000"),
    ],
)
def test_contact_boundaries(line, person, number):
    expected = {("person", person), ("phone", number)}
    assert _values(line) == expected
    assert _values(line, enabled_types=["person"]) == {("person", person)}
    assert _values(line, enabled_types=["phone"]) == {("phone", number)}
    assert not _values(line, whitelist=[contact_key(number), contact_key(person)])
    assert person in line and number in line


@pytest.mark.parametrize(
    "text",
    [
        "联系人：办公室 负责人：待填写 姓名：张贴处",
        "联系人：值班室 姓名：同上 经办人：暂未填写 审核人：见附件",
        "姓名 性别 年龄 部门 职务 联系电话 联系人信息 姓名及电话",
        "请填写姓名和联系电话，负责人签字，签名盖章。",
        "管理制度 设计方案 设备运行 维护记录 计量单位 安全措施 合同条款 预算清单",
        "项目建设 总工程师 项目负责人 编制时间 复核日期 审核结果",
        "水位 流量 最低水位 来水情况 降雨情况 开户银行 评标委员会 应急管理局",
        "金额（元）：13800000000 订单编号：138-0013-8000 流水号：913101011234567890",
        "日期：2026-12-26 12:01:30 统一社会信用代码：913101011234567890",
        "Product Name: Blue Horizon  File Name: Annual Report",
    ],
)
def test_normal_terms_are_not_personal_data(text):
    assert not _values(text)


def test_signatures_lists_and_ambiguous_names(tmp_path):
    assert _values("工作安排：请联系陈雨欣确认发货日期。") == {("person", "陈雨欣")}
    assert _values("报告由张三编制，李四审核，王五批准。") == {
        ("person", "张三"),
        ("person", "李四"),
        ("person", "王五"),
    }
    assert _values("参会人员：王小红、李四、陈静") == {
        ("person", "王小红"),
        ("person", "李四"),
        ("person", "陈静"),
    }
    (tmp_path / "资料汇编.txt").write_text(
        "王小红 李四 陈静\n合同条款 设备运行\n合同条款 设备运行\n",
        encoding="utf-8",
    )
    cfg = _config(tmp_path)
    cfg.output_dir = tmp_path.parent / (tmp_path.name + "_out")
    result = scan_directory(cfg)
    assert {e["value"] for e in result["detected_entities"]} == {"王小红", "李四", "陈静"}
    assert all(e["review_only"] for e in result["detected_entities"])
    apply_task(cfg)
    assert (cfg.output_dir / "资料汇编.txt").read_bytes() == (tmp_path / "资料汇编.txt").read_bytes()


def test_reading_order_variants_and_pdf_auxiliary_text(tmp_path):
    src = tmp_path / "input"
    src.mkdir()
    path = src / "资料汇编.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        for i, line in enumerate(
            [
                "姓 名：张 三 丰  联系电话：１３８ ００１３ ８０００",
                "负责人 李明华 座机 010-87654321",
                "经办人：王晓东电话：+86 139-1234-5678",
                "周小雨  158 0000 1111",
                "复核人：欧阳明月",
                "电话：137 1234",
                "5678",
                "姓名：待填写  联系人：办公室",
            ]
        ):
            page.insert_text((35, 50 + i * 35), line, fontname="china-s", fontsize=14)
        page.add_text_annot((35, 390), "联系人：赵明 18812345678")
        page = doc.new_page()
        for x, values in zip(
            (25, 115, 210, 310),
            (
                ["序号", "1", "2"],
                ["姓名", "张三丰", "吴晓敏"],
                ["岗位", "调度员", "总工程师"],
                ["联系方式", "13800138000", "18500003333"],
            ),
        ):
            for i, cell in enumerate(values):
                page.insert_text((x, 50 + i * 40), cell, fontname="china-s", fontsize=14)
        doc.set_toc([[1, "负责人：何志远", 2]])
        doc.save(path)
    original = path.read_bytes()
    cfg = _config(src)
    scan = scan_directory(cfg)
    ents = {contact_key(e["value"]): e for e in scan["detected_entities"]}
    assert set(ents) == {
        "张三丰",
        "李明华",
        "王晓东",
        "周小雨",
        "欧阳明月",
        "吴晓敏",
        "赵明",
        "何志远",
        "13800138000",
        "01087654321",
        "13912345678",
        "15800001111",
        "13712345678",
        "18500003333",
        "18812345678",
    }
    assert {loc["page"] for loc in ents["张三丰"]["locations"]} == {1, 2}
    assert ents["13800138000"]["count"] == 2
    assert ents["赵明"]["locations"][0]["source"] == "annotation"
    assert ents["何志远"]["locations"][0]["source"] == "bookmark"
    assert scan["files"][0]["auto_entity_count"] == len(ents)
    apply_task(cfg)
    assert path.read_bytes() == original
    with fitz.open(cfg.output_dir / path.name) as masked:
        first = masked[0]
        text = first.get_text() + masked[1].get_text()
        assert "办公室" in text and "待填写" in text and "总工程师" in text
        for v in (
            "张三丰",
            "张 三 丰",
            "１３８",
            "13800138000",
            "李明华",
            "王晓东",
            "137 1234",
            "18500003333",
        ):
            assert v not in text
        assert "赵明" not in first.first_annot.info["content"]
        assert "何志远" not in masked.get_toc()[0][1]


def _image_pdf(path: Path, mixed: bool, rotation: int):
    with fitz.open() as doc:
        page = doc.new_page(width=400, height=260)
        if mixed:
            page.insert_text((10, 30), "A long searchable heading must not hide an image below.")
        pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 400, 120), False)
        pix.clear_with(255)
        pix.set_rect(fitz.IRect(60, 20, 130, 40), (0, 0, 0))
        pix.set_rect(fitz.IRect(60, 70, 210, 90), (0, 0, 0))
        pix.set_rect(fitz.IRect(270, 70, 300, 90), (0, 0, 0))
        pix.set_rect(fitz.IRect(60, 98, 210, 107), (0, 0, 0))
        page.insert_image(fitz.Rect(0, 80, 400, 200), pixmap=pix)
        page.set_rotation(rotation)
        doc.save(path)


@pytest.mark.parametrize(("mixed", "rotation"), [(False, 0), (True, 0), (True, 90), (True, 270)])
def test_scanned_and_mixed_pages_remove_source_pixels(tmp_path, monkeypatch, mixed, rotation):
    src = tmp_path / "input"
    src.mkdir()
    path = src / "原稿.pdf"
    _image_pdf(path, mixed, rotation)
    with fitz.open(path) as original:
        transform = original[0].rotation_matrix * fitz.Matrix(3, 3)

    def box(*coords):
        return tuple(fitz.IRect(fitz.Rect(*coords) * transform))

    def recognize(png, w, h):
        assert png.exists() and sorted([w, h]) == [780, 1200]
        return [
            OcrLine(
                "联系人：赵文静",
                box(0, 100, 130, 120),
                [
                    OcrWord("联系人：", box(0, 100, 59, 120)),
                    OcrWord("赵文静", box(60, 100, 130, 120)),
                ],
            ),
            OcrLine(
                "电话：135 0000 1111",
                box(0, 150, 210, 170),
                [
                    OcrWord("电话：", box(0, 150, 59, 170)),
                    OcrWord("135 0000 1111", box(60, 150, 210, 170)),
                ],
            ),
        ]

    monkeypatch.setattr(image_handler, "recognize_image_text", recognize)
    cfg = _config(src)
    scan = scan_directory(cfg)
    assert {e["value"] for e in scan["detected_entities"]} == {"赵文静", "135 0000 1111"}
    assert all(e["locations"][0]["source"] == "ocr" for e in scan["detected_entities"])
    # The desktop submits only reviewed rules, with auto-detection turned off.
    cfg = TaskConfig.from_dict(
        {
            "source_dir": str(src),
            "rules": [
                {"find": e["value"], "replace": e["suggested_mask"]} for e in scan["detected_entities"]
            ],
        }
    )
    result = apply_task(cfg)
    assert "pdf_ocr_review" in {w["code"] for w in result["warnings"]}
    with fitz.open(cfg.output_dir / path.name) as masked:
        page = masked[0]
        if mixed:
            assert "searchable heading" in page.get_text()
        # Inspect the embedded image itself, without the black overlay.
        pix = fitz.Pixmap(masked, page.get_images()[0][0])
        assert pix.pixel(80, 30)[:3] == (255, 255, 255)
        assert pix.pixel(80, 80)[:3] == (255, 255, 255)
        assert pix.pixel(280, 80)[:3] == (0, 0, 0)
        assert pix.pixel(95, 103)[:3] == (0, 0, 0)


@pytest.mark.parametrize(
    ("outcome", "code"),
    [(None, "pdf_ocr_unavailable"), ([], "pdf_ocr_empty"), (TimeoutError(), "pdf_ocr_error")],
)
def test_ocr_failure_is_visible_on_mixed_page(tmp_path, monkeypatch, outcome, code):
    src = tmp_path / "input"
    src.mkdir()
    _image_pdf(src / "scan.pdf", True, 0)

    def offline(*args):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(image_handler, "recognize_image_text", offline)
    cfg = _config(src)
    for data in (scan_directory(cfg), apply_task(cfg)):
        assert any(
            w["code"] == code and w["page"] == 1 and w["path"] == "scan.pdf" for w in data["warnings"]
        )


def test_ordinary_headers_and_column_skip_do_not_become_global_rules(tmp_path):
    src = tmp_path / "资料"
    src.mkdir()
    path = src / "合同条款.xlsx"
    wb = Workbook()
    sheet = wb.active
    sheet.append(["员工编号", "计量单位", "项目名称", "公司代码", "联系人姓名", "联系人电话", "备注"])
    for i in range(100):
        sheet.append(["E01", "米", "设备维护", "A01", "陈明", "138 0013 8000", "项目进度"])
    sheet.append(["E02", "吨", "设备维护", "A02", "李华", "13900001111", "电话：136-1111-2222"])
    wb.save(path)
    wb.close()
    scan = scan_directory(_config(src))
    columns = scan["table_columns"]
    assert [(c["col_index"], c["entity_type"]) for c in columns] == [(5, "person"), (6, "phone")]
    assert {e["value"] for e in scan["detected_entities"]} == {"136-1111-2222"}
    cfg = TaskConfig.from_dict(
        {
            "source_dir": str(src),
            "options": {"auto_detect": True},
            "table_column_strategies": [dict(c, strategy="skip") for c in columns],
        }
    )
    apply_task(cfg)
    masked = load_workbook(cfg.output_dir / path.name)
    assert masked.active["F2"].value == "138 0013 8000"
    assert "136-1111-2222" not in masked.active["G102"].value
    masked.close()


def test_single_file_includes_form_values_and_defaults_but_never_siblings(tmp_path):
    path = tmp_path / "contact.pdf"
    (tmp_path / "private.txt").write_text("联系人：张晓华 13512345678", encoding="utf-8")
    with fitz.open() as doc:
        page = doc.new_page()
        for i, (label, value, default) in enumerate(
            [
                ("姓名", "陈心怡", "赵文静"),
                ("联系电话", "138 0013 8000", "138 0013 8000"),
                ("职务", "项目工程师", "项目工程师"),
            ]
        ):
            widget = fitz.Widget()
            widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            widget.field_name = label
            widget.field_value = value
            widget.rect = fitz.Rect(30, 50 + i * 70, 320, 83 + i * 70)
            annot = page.add_widget(widget)
            doc.xref_set_key(annot.xref, "DV", fitz.get_pdf_str(default))
        doc.save(path)
    original = path.read_bytes()
    cfg = _config(path)
    scan = scan_directory(cfg)
    assert scan["summary"]["total_files_scanned"] == 1
    assert {e["value"] for e in scan["detected_entities"]} == {"陈心怡", "赵文静", "138 0013 8000"}
    assert all(e["locations"][0]["source"] == "field" for e in scan["detected_entities"])
    cfg.source_revision = scan["source_revision"]
    (tmp_path / "unrelated.txt").write_text("Phone: 13800139000", encoding="utf-8")
    apply_task(cfg)
    assert path.read_bytes() == original
    assert list(cfg.output_dir.iterdir()) == [cfg.output_dir / path.name]
    with fitz.open(cfg.output_dir / path.name) as doc:
        page = doc[0]
        values = [(w.field_value, doc.xref_get_key(w.xref, "DV")[1]) for w in page.widgets()]
        assert values == [
            ("陈*怡", "赵*静"),
            ("138****8000", "138****8000"),
            ("项目工程师", "项目工程师"),
        ]
        assert page.get_text().count("138****8000") == 1
        assert not any(v in page.get_text() for v in ("陈心怡", "赵文静", "138 0013 8000"))


@pytest.mark.parametrize("single", [False, True])
def test_changed_source_invalidates_review_before_copy(tmp_path, single):
    folder = tmp_path / "source"
    folder.mkdir()
    path = folder / "test.txt"
    path.write_text("姓名：张三", encoding="utf-8")
    cfg = _config(path if single else folder)
    cfg.source_revision = scan_directory(cfg)["source_revision"]
    if single:
        path.write_text("姓名：王小林", encoding="utf-8")
    else:
        (folder / "new.txt").write_text("新文件", encoding="utf-8")
    with pytest.raises(ValueError, match="重新扫描"):
        apply_task(cfg)
    assert not cfg.output_dir.exists()


def test_ambiguous_business_terms_need_context_and_ocr_typos_need_review():
    words = "水源 水平 水情 水利 高峰 白天 安康 广东 开户银行 质量管理局 姓名及职务"
    assert not _values(words.replace(" ", "\n"))
    assert _values("姓名：高峰") == {("person", "高峰")}
    assert _values("审核人签字：沈安") == {("person", "沈安")}
    detector = PrivacyDetector()
    raw = "138O0138O00"
    assert not detector.extract(raw, ocr=True)
    assert not detector.extract(f"电话：{raw}")
    (suggestion,) = detector.extract(f"电话：{raw}", ocr=True)
    assert suggestion.entity_type == "phone" and suggestion.review_only
    assert suggestion.value == raw and suggestion.suggested_mask == "****"


def test_name_only_scope_and_variant_whitelist(tmp_path):
    src = tmp_path / "folder"
    src.mkdir()
    path = src / "张三_13800138000.txt"
    path.write_text("姓名：李小明 13500001111", encoding="utf-8")
    cfg = _config(src, replace_content=False, clear_metadata=False)
    result = scan_directory(cfg)
    assert {e["value"] for e in result["detected_entities"]} == {"张三", "13800138000"}
    apply_task(cfg)
    (masked,) = cfg.output_dir.iterdir()
    assert "张三" not in masked.name and "13800138000" not in masked.name
    assert masked.read_bytes() == path.read_bytes()
    assert not _values(
        "姓 名：张 三 电话：＋８６ １３８ ００１３ ８０００", whitelist=["张三", "13800138000"]
    )


@pytest.mark.parametrize("eol", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_contact_rows_keep_original_line_breaks_and_offsets(tmp_path, eol):
    src = tmp_path / "资料"
    src.mkdir()
    path = src / "联络记录.txt"
    original = eol.join(
        [
            "项目计划  具体要求",
            "王小红 李四 陈静",
            "合同条款 设备运行",
            "签发人：",
            "欧阳明月",
            "联系电话：138 0013",
            "8000",
            "陈志远",
        ]
    )
    path.write_bytes(original.encode("utf-8"))
    scan = scan_directory(_config(src), quiet=True)
    entities = {e["value"]: e for e in scan["detected_entities"]}
    expected_phone = f"138 0013{eol}8000"
    assert set(entities) == {"王小红", "李四", "陈静", "欧阳明月", "陈志远", expected_phone}
    for value, item in entities.items():
        loc = item["locations"][0]
        assert original[loc["offset"] : loc["offset"] + len(value)] == value
        assert item["review_only"] == (value not in {"欧阳明月", expected_phone})

    cfg = _config(src)
    apply_task(cfg)
    expected = original.replace("欧阳明月", "欧**月").replace(expected_phone, "138****8000")
    assert (cfg.output_dir / path.name).read_bytes() == expected.encode("utf-8")
    assert path.read_bytes() == original.encode("utf-8")
