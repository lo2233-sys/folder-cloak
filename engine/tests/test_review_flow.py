"""Portable, fictional review fixtures. No network or business documents required."""

from __future__ import annotations

import base64
import io
from hashlib import sha256
from pathlib import Path

import pymupdf as fitz
import pytest
from docx import Document
from openpyxl import Workbook, load_workbook
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from engine.contacts import contact_key
from engine.handlers import image_handler
from engine.handlers.image_handler import OcrLine
from engine.handlers.pdf_text import native_page_text, ocr_page_text
from engine.preview import preview_page
from engine.privacy_detector import PrivacyDetector
from engine.protocol import TaskConfig
from engine.renamer import apply_task
from engine.scanner import scan_directory


def _write(page: fitz.Page, x: int, y: int, text: str, size: int = 13):
    page.insert_text((x, y), text, fontsize=size, fontname="china-s", color=(0.1, 0.15, 0.23))


def _roster(page: fitz.Page):
    _write(page, 52, 52, "办公室     /     虚构演示资料", 11)
    page.draw_line((52, 65), (448, 65), color=(0.4, 0.48, 0.56))
    _write(page, 166, 120, "项目联络清单", 26)
    _write(page, 157, 150, "综合协调组    联络信息", 13)
    _write(page, 52, 200, "一、项目联系人", 16)
    rows = [
        ("姓名", "职责", "联系电话"),
        ("周小雨", "现场协调", "13800138000"),
        ("李明华", "技术支持", "010-88880101"),
        ("郑文博", "资料整理", "010-88880102"),
        ("林晓玥", "质量检查", "010-88880103"),
    ]
    for i, row in enumerate(rows):
        box = fitz.Rect(52, 220 + i * 39, 448, 259 + i * 39)
        page.draw_rect(
            box, color=(0.65, 0.70, 0.76), fill=(0.95, 0.96, 0.98) if i == 0 else None, width=0.6
        )
        for x, t in zip([77, 175, 298], row):
            _write(page, x, 245 + i * 39, t, 12)
    for x in (145, 263):
        page.draw_line((x, 220), (x, 415), color=(0.65, 0.70, 0.76), width=0.6)
    _write(page, 52, 462, "二、联络说明", 16)
    _write(page, 52, 498, "联络信息如有变动，请及时通知办公室更新。", 13)
    _write(page, 52, 527, "工作时间以外的紧急事项，请联系当天值班人员。", 13)
    _write(page, 52, 566, "复核人：周小雨", 13)


def make_sample_folder(parent: Path) -> Path:
    src = parent / "周小雨的演示资料"
    first = src / "01_周小雨" / "周小雨的记录"
    second = src / "02_多种格式"
    first.mkdir(parents=True)
    second.mkdir()
    (first / "周小雨_交接.txt").write_text(
        "以下为虚构示例。\n" + "事项由周小雨跟进。\n" * 12 + "手机：１３８ ００１３ ８０００\n",
        encoding="utf-8",
    )
    (first / "普通名词.md").write_text(
        "工作计划 计量单位 办公室 全体 项目进度 合同条款\n"
        * 4
        + "小组成员简介\n批准手续、相关材料\n组长\t全体成员\n"
        "姓名：待填写 联系人：办公室\n传感器编号：13812345678\n",
        encoding="utf-8",
    )
    doc = Document()
    doc.add_heading("联络记录（虚构示例）", 1)
    row = doc.add_paragraph()
    row.add_run("周小").bold = True
    row.add_run("雨").italic = True
    table = doc.add_table(rows=3, cols=3)
    for i, values in enumerate(
        [
            ["姓名", "岗位", "电话"],
            ["周小雨", "协调", "138 0013 8000"],
            ["何志远", "联络", "13600001111"],
        ]
    ):
        for j, v in enumerate(values):
            table.cell(i, j).text = v
    numbers = doc.add_table(rows=1, cols=3)
    for i, v in enumerate(("20.06", "15.36", "27.54")):
        numbers.cell(0, i).text = v
    doc.sections[0].header.paragraphs[0].text = "签发：周小雨"
    doc.save(second / "周小雨_记录.docx")
    wb = Workbook()
    ws = wb.active
    ws.title = "周小雨值班表"
    ws.append(["序号", "姓名", "联系电话", "计量单位", "备注"])
    ws.append([1, "周小雨", "13800138000", "米", "请联系周小雨"])
    ws.append([2, "林晓玥", "010-88880103", "立方米", "普通记录"])
    ws.append([3, "李明华", "010-88880101", "吨", "保留格式"])
    ws = wb.create_sheet("已打码与常用词")
    ws.append(["单  位", "岗位名称", "员工编号", "备注"])
    for i in range(100):
        ws.append(["某**司", "技术员", "E" + str(i), "公开说明"])
    ws.append(["某**司", "协调员", "E100", "联系人：周小雨"])
    wb.save(second / "联络表.xlsx")
    wb.close()
    ppt = Presentation()
    slide = ppt.slides.add_slide(ppt.slide_layouts[6])
    slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1)).text = "演示联络单"
    slide.shapes.add_textbox(Inches(1), Inches(2), Inches(7), Inches(1)).text = "周小雨及相关事项"
    slide.notes_slide.notes_text_frame.text = "联系人：周小雨"
    ppt.save(second / "演示汇报.pptx")
    with fitz.open() as pdf:
        page = pdf.new_page(width=500, height=620)
        _roster(page)
        page = pdf.new_page(width=500, height=620)
        for i, t in enumerate(
            [
                "多种排版（虚构示例）",
                "姓 名：周 小 雨  电话：138 0013 8000",
                "经办人：王晓东电话：+86 139-1234-5678",
                "复核人：欧阳明月",
                "座机：（0571）82345678 转 103",
                "手机：137 1234",
                "5678",
                "姓名：待填写  联系人：办公室",
                "参会人员：陈雨欣、赵一鸣",
            ]
        ):
            _write(page, 38, 55 + 52 * i, t, 14)
        page = pdf.new_page(width=500, height=620)
        _write(page, 48, 54, "表单、批注和书签（虚构示例）")
        field = fitz.Widget()
        field.field_name = "姓名"
        field.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        field.field_value = "周小雨"
        field.rect = fitz.Rect(45, 80, 250, 115)
        widget = page.add_widget(field)
        pdf.xref_set_key(widget.xref, "DV", fitz.get_pdf_str("周小雨"))
        page.add_text_annot((50, 150), "审核人：周小雨")
        pdf.set_toc([[1, "联系人：周小雨", 3]])
        pdf.save(second / "项目联络清单.pdf")
    return src


def _config(source: Path, **options):
    return TaskConfig.from_dict(
        {
            "source_dir": str(source),
            "options": {
                "auto_detect": True,
                "auto_detect_types": ["person", "phone", "org", "email"],
                **options,
            },
        }
    )


def _hashes(src):
    return {
        p.relative_to(src): sha256(p.read_bytes()).hexdigest() for p in src.rglob("*") if p.is_file()
    }


def test_review_across_paths_pages_and_file_types(tmp_path):
    src = make_sample_folder(tmp_path)
    original = _hashes(src)
    result = scan_directory(_config(src), quiet=True)
    assert original == _hashes(src)
    ent = next(e for e in result["detected_entities"] if contact_key(e["value"]) == "周小雨")
    assert ent["count"] == len(ent["locations"]) and ent["count"] > 24
    assert {loc["source"] for loc in ent["locations"]} >= {
        "directory",
        "root",
        "name",
        "pdf",
        "field",
        "bookmark",
        "annotation",
        "excel",
        "text",
    }
    assert {loc.get("cell") for loc in ent["locations"] if loc["source"] == "excel"} >= {
        "B2",
        "E2",
        "D102",
    }
    assert sum(loc["source"] == "directory" for loc in ent["locations"]) == 2
    assert any(loc["source"] == "name" and loc["path"].endswith(".docx") for loc in ent["locations"])
    assert (
        sum(loc["path"].endswith(".txt") and loc["source"] == "text" for loc in ent["locations"]) == 12
    )
    assert {"周 小 雨", "周小雨"} <= set(ent["variants"])
    assert not any("单  位" == c["header"] for c in result["table_columns"])
    assert not any("\t" in e["value"] for e in result["detected_entities"])
    assert not any(
        e["value"] in {"全体", "简介", "手续", "当天", "办公室", "待填写"}
        for e in result["detected_entities"]
    )

    # A single review decision also covers occurrences earlier in scan order.
    cfg = TaskConfig.from_dict(
        {
            "source_dir": str(src),
            "source_revision": result["source_revision"],
            "rules": [{"find": v, "replace": "成员甲"} for v in ent["variants"]],
            "table_column_strategies": [
                dict(c, strategy=c["default_strategy"]) for c in result["table_columns"]
            ],
        }
    )
    applied = apply_task(cfg)
    output = Path(applied["output_dir"])
    assert "成员甲" in output.name
    assert original == _hashes(src)
    assert not any("周小雨" in str(p.relative_to(output)) for p in output.rglob("*"))
    assert (output / "01_成员甲" / "成员甲的记录" / "成员甲_交接.txt").read_text(
        encoding="utf-8"
    ).count("成员甲") == 12
    assert next(output.rglob("*.md")).read_bytes() == next(src.rglob("*.md")).read_bytes()
    doc = Document(next(output.rglob("*.docx")))
    assert "成员甲" in doc.paragraphs[1].text and doc.tables[0].cell(1, 0).text == "成员甲"
    assert "成员甲" in doc.sections[0].header.paragraphs[0].text
    assert [c.text for c in doc.tables[1].rows[0].cells] == ["20.06", "15.36", "27.54"]
    wb = load_workbook(next(output.rglob("*.xlsx")))
    assert wb.active["B2"].value == "成员甲" and wb.active.title == "成员甲值班表"
    assert wb.worksheets[1]["A2"].value == "某**司"
    assert "成员甲" in wb.worksheets[1]["D102"].value
    wb.close()
    ppt = Presentation(next(output.rglob("*.pptx")))
    assert "成员甲" in ppt.slides[0].notes_slide.notes_text_frame.text
    with fitz.open(next(output.rglob("*.pdf"))) as pdf:
        assert "周小雨" not in "".join(p.get_text() for p in pdf)
        assert "周 小 雨" not in pdf[1].get_text()
        assert "成员甲" in pdf[0].get_text()
        assert "成员甲" in pdf.get_toc()[0][1]
        p = pdf[2]
        assert next(p.widgets()).field_value == "成员甲"
        assert "成员甲" in p.first_annot.info["content"]


def test_manual_rule_every_occurrence_not_just_first_eight(tmp_path):
    src = tmp_path / "folder"
    src.mkdir()
    for i in range(12):
        (src / f"p{i}.txt").write_text("CODE-A CODE-A", encoding="utf-8")
    config = TaskConfig.from_dict(
        {"source_dir": str(src), "rules": [{"find": "CODE-A", "replace": "B"}]}
    )
    found = scan_directory(config, quiet=True)["detected_entities"]
    assert len(found) == 1
    assert found[0]["count"] == 24 and found[0]["file_count"] == 12
    assert len(found[0]["locations"]) == 24 and found[0]["manual_index"] == 0


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_real_preview_rectangles_and_source_protection(tmp_path, rotation):
    path = tmp_path / "example.pdf"
    with fitz.open() as pdf:
        p = pdf.new_page(width=400, height=300)
        _write(p, 40, 50, "联系人：周小雨")
        _write(p, 180, 180, "复核人：周小雨")
        p.set_rotation(rotation)
        pdf.save(path)
    original = path.read_bytes()
    ent = scan_directory(_config(path), quiet=True)["detected_entities"][0]
    assert ent["count"] == 2
    payload = {
        "source_dir": str(path),
        "path": path.name,
        "page": 1,
        "targets": [dict(item, id=i) for i, item in enumerate(ent["locations"])],
    }
    rendered = preview_page(payload)
    assert rendered["marks"]["0"] != rendered["marks"]["1"]
    img = Image.open(io.BytesIO(base64.b64decode(rendered["image"].split(",")[1]))).convert("L")
    for rectangles in rendered["marks"].values():
        for x, y, w, h in rectangles:
            assert (
                0 <= x <= 1
                and 0 <= y <= 1
                and w > 0
                and h > 0
                and x + w <= 1.00001
                and y + h <= 1.00001
            )
            region = img.crop(
                (
                    int(x * img.width),
                    int(y * img.height),
                    int((x + w) * img.width),
                    int((y + h) * img.height),
                )
            )
            assert region.getextrema()[0] < 100
    assert original == path.read_bytes()
    for invalid in ("../example.pdf", "elsewhere.pdf", str(path)):
        with pytest.raises(ValueError):
            preview_page(dict(payload, path=invalid))
    with pytest.raises(ValueError):
        preview_page(dict(payload, page=2))


def test_office_table_boundaries_and_ordinary_lists():
    normal = (
        "组长\t全体成员\n项目组成员简介\n批准手续、职责分工\n20.06\t15.36\t27.54\n"
        "对比（周边、江面、林地、山坡），记录完成。\n本表列明：日期、林地、水域、田地。"
    )
    assert not PrivacyDetector().extract(normal)
    assert {
        e.value
        for e in PrivacyDetector().extract("拟稿：周小雨 李明华     联系电话：1234567  审核：何志远")
    } == {"周小雨", "李明华", "何志远", "1234567"}


def test_math_symbols_do_not_trigger_whole_page_ocr(monkeypatch):
    with fitz.open() as pdf:
        page = pdf.new_page()
        text = "普通测算页面"
        _write(page, 10, 55, text)
        page.insert_text((22, 120), "a=b+c", fontname="symb")
        layout = native_page_text(page)
        layout.text += "\uf0b4\uf061"
        monkeypatch.setattr(
            image_handler, "recognize_image_text", lambda *_: pytest.fail("Symbol font is readable")
        )
        assert ocr_page_text(page, layout) == (None, None)
        layout.unreadable = True
        monkeypatch.setattr(
            image_handler,
            "recognize_image_text",
            lambda *_: [OcrLine("姓名：王小川", (32, 80, 255, 145))],
        )
        img, code = ocr_page_text(page, layout)
        assert img is not None and code == "pdf_ocr_review"


@pytest.mark.parametrize(
    ("change_dirs", "change_files", "change_content"),
    [
        (True, True, True),
        (True, False, False),
        (False, True, False),
        (False, False, True),
    ],
)
def test_dir_file_body_scope_is_independent(tmp_path, change_dirs, change_files, change_content):
    src = tmp_path / "DEMO-test"
    sub = src / "DEMO-x"
    sub.mkdir(parents=True)
    (sub / "DEMO.txt").write_text("DEMO / DEMO", encoding="utf-8")
    cfg = TaskConfig.from_dict(
        {
            "source_dir": str(src),
            "rules": [{"find": "DEMO", "replace": "SAFE"}],
            "options": {
                "rename_dirs": change_dirs,
                "rename_files": change_files,
                "replace_content": change_content,
            },
        }
    )
    result = scan_directory(cfg, quiet=True)
    assert (
        result["detected_entities"][0]["count"] == 2 * change_dirs + change_files + 2 * change_content
    )
    apply_task(cfg)
    assert ("SAFE" in cfg.output_dir.name) == change_dirs
    file = next(cfg.output_dir.rglob("*.txt"))
    assert (file.parent.name == "SAFE-x") == change_dirs
    assert (file.name == "SAFE.txt") == change_files
    assert ("SAFE" in file.read_text(encoding="utf-8")) == change_content


@pytest.mark.parametrize(
    "field",
    [
        "上游最大水位",
        "最大入库流量",
        "逐时降水量",
        "近三日平均流量",
        "同期发电量",
        "峰值负荷",
        "年初库容",
        "预计发电量",
        "电站发电量",
        "流域平均降水量",
        "本月累计发电量",
        "来水流量",
        "用水流量",
        "取水口水位",
        "闸门流量",
        "溢洪道流量",
        "出口流量",
        "库尾水位",
        "年度水利工程",
        "总工程师",
        "项目经理",
        "施工项目",
        "建设项目",
        "质量改进项目",
        "抽水蓄能电站",
        "径流式水电站",
        "梯级水库",
        "中型水库",
        "两座水库",
        "沿线水库",
        "自动监测点",
        "固定监测点",
        "设置监测点",
        "现场监测点",
        "卫星数据中心",
        "应急指挥中心",
        "机房数据中心",
        "办公软件",
        "分布式光伏电站",
        "Station Name",
        "Project Status",
        "Site Number",
        "Total Rainfall",
    ],
)
def test_other_never_exposes_a_piece_of_an_ordinary_sentence(field):
    detector = PrivacyDetector(enabled_types=["other"])
    contexts = [
        field,
        f"{field}（单位）",
        f"请记录{field}和相关变化。",
        f"按月核对{field}并填写。",
        f"对于{field}，应按规定执行。",
        f"检查人员认为需要重新计算{field}。",
        f"序号\t{field}\t备注",
        f"2026年{field}统计",
        f"{field}\n{field}",
    ]
    for text in contexts:
        assert not detector.extract(text), text


def test_other_suggestions_need_real_names_including_late_rows(tmp_path):
    src = tmp_path / "公开记录"
    src.mkdir()
    wb = Workbook()
    ws = wb.active
    ws.append(["站名", "月平均水位", "当前流量"])
    for i in range(110):
        ws.append(["北辰" if i == 109 else "云栖", i, i + 1])
    wb.save(src / "汇总.xlsx")
    wb.close()
    (src / "合同条款.txt").write_text(
        "位于清泉水文站，靠近东湖水库。\n项目代号：星野\n"
        "单位为 m3/s500库容。\n" + "设备维护 可靠运行 流程检查 日期通知\n" * 50,
        encoding="utf-8",
    )
    cfg = _config(src, auto_detect_types=["other"])
    scan = scan_directory(cfg, quiet=True)
    terms = {e["value"]: e for e in scan["detected_entities"]}
    assert set(terms) == {"北辰", "云栖", "清泉", "东湖", "星野"}
    assert all(e["review_only"] for e in terms.values())
    assert terms["云栖"]["count"] == 109
    assert terms["北辰"]["locations"][0]["cell"] == "A111"
    hashes = _hashes(src)
    apply_task(cfg)
    assert _hashes(src) == hashes
    assert (cfg.output_dir / "合同条款.txt").read_bytes() == (src / "合同条款.txt").read_bytes()


def test_many_locations_and_numeric_phone_are_counted_and_masked_once(tmp_path):
    src = tmp_path / "资料夹"
    src.mkdir()
    (src / "联络.txt").write_text("联系人：王小川，手机：13800138000", encoding="utf-8")
    wb = Workbook()
    ws = wb.active
    ws.append(["姓名", "手机号", "备注"])
    for n in range(3010):
        ws.append(["王小川", 13800138000, "王小川" if n < 25 else "不变"])
    wb.save(src / "记录.xlsx")
    wb.close()
    result = scan_directory(_config(src), quiet=True)
    terms = {e["value"]: e for e in result["detected_entities"]}
    assert terms["王小川"]["count"] == 3036
    assert terms["13800138000"]["count"] == 3011
    assert len(terms["王小川"]["locations"]) == 3036
    cfg = TaskConfig.from_dict(
        {
            "source_dir": str(src),
            "rules": [
                {"find": "王小川", "replace": "联系人A"},
                {"find": "13800138000", "replace": "电话甲"},
            ],
            "table_column_strategies": [
                dict(c, strategy="partial_mask") for c in result["table_columns"]
            ],
        }
    )
    receipt = apply_task(cfg)
    assert receipt["stats"]["content_hits_by_rule"] == {"王小川": 3036, "13800138000": 3011}
    output = load_workbook(cfg.output_dir / "记录.xlsx", read_only=True)
    assert output.active["A3011"].value == "联系人A"
    assert output.active["B3011"].value == "电话甲"
    output.close()


def test_clean_office_chart_and_pdf_are_byte_identical_without_replacements(tmp_path):
    from openpyxl.chart import LineChart, Reference

    src = tmp_path / "source"
    src.mkdir()
    book = Workbook()
    sheet = book.active
    sheet.append(["月份", "值"])
    sheet.append(["六月", 10])
    sheet.append(["七月", 12])
    chart = LineChart()
    chart.title = "公开记录"
    chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=3), titles_from_data=True)
    sheet.add_chart(chart, "E1")
    book.properties.creator = ""
    book.properties.lastModifiedBy = None
    book.save(src / "图表.xlsx")
    book.close()
    with fitz.open() as document:
        _write(document.new_page(), 55, 70, "本页为没有个人信息的公开记录。")
        document.save(src / "空白元数据.pdf")
    texts = Document()
    texts.add_paragraph("无需改动记录")
    for k in ("author", "comments", "last_modified_by", "title", "subject"):
        setattr(texts.core_properties, k, "")
    texts.save(src / "说明.docx")
    config = TaskConfig.from_dict(
        {"source_dir": str(src), "rules": [{"find": "不存在的替换词", "replace": "示例"}]}
    )
    result = apply_task(config)
    assert _hashes(src) == _hashes(config.output_dir)
    assert result["stats"]["files_modified"] == 0
    assert result["stats"]["metadata_cleared"] == 0
