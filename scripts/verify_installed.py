"""Exercise the packaged sidecar as a subprocess using only fictional documents."""

from __future__ import annotations

import base64
import io
import json
import re
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

import pymupdf
from docx import Document
from openpyxl import load_workbook
from PIL import Image
from pptx import Presentation

from engine.tests.test_review_flow import make_sample_folder


def matches_windows_build(built: bytes, installed: bytes, kind: str) -> bool:
    """Tauri records one bundle type in each packaged executable (tauri-utils/platform.rs)."""
    tag = b"__TAURI_BUNDLE_TYPE_VAR_" + {"msi": b"MSI", "exe": b"NSS"}[kind]
    if len(installed) != len(built) or tag not in installed:
        return False
    if installed == built:
        return True
    # All bytes outside a single known tag must agree, even if other marker
    # constants are present in the program's read-only strings.
    for match in re.finditer(rb"__TAURI_BUNDLE_TYPE_VAR_(?:UNK|MSI|NSS)", built):
        if (
            installed[match.start() : match.end()] == tag
            and installed[: match.start()] == built[: match.start()]
            and installed[match.end() :] == built[match.end() :]
        ):
            return True
    return False


def fingerprint(folder: Path) -> dict[Path, bytes]:
    return {
        p.relative_to(folder): sha256(p.read_bytes()).digest() for p in folder.rglob("*") if p.is_file()
    }


def invoke(binary: Path, action: str, config: dict, work: Path) -> dict:
    task = work / f"{action}.json"
    task.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run(
        [str(binary), action, "--config", str(task)],
        cwd=work,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    if proc.returncode:
        raise RuntimeError(
            f"{action} failed ({proc.returncode}): {proc.stderr[-800:]} {proc.stdout[-800:]}"
        )
    events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    assert events[-1]["type"] == "result" and events[-1]["command"] == action
    assert not any(event["type"] == "error" for event in events)
    return events[-1]["data"]


def verify(binary: Path, work: Path) -> None:
    src = make_sample_folder(work)
    baseline = fingerprint(src)
    config = {
        "source_dir": str(src),
        "options": {
            "auto_detect": True,
            "auto_detect_types": ["phone", "person", "org", "email"],
        },
    }
    scan = invoke(binary, "scan", config, work)
    items = scan["detected_entities"]
    person = next(item for item in items if "周小雨" in item.get("variants", [item["value"]]))
    assert person["count"] == len(person["locations"]) > 24
    assert {"root", "directory", "name", "pdf", "field", "excel", "text"} <= {
        loc["source"] for loc in person["locations"]
    }
    assert all(e["value"] not in {"办公室", "简介", "全体", "待填写"} for e in items)
    mobile = next(e for e in items if "13800138000" in e.get("variants", [e["value"]]))
    hits = [loc for loc in person["locations"] if loc["source"] == "pdf" and loc["page"] == 1]
    assert len(hits) == 2
    frame = invoke(
        binary,
        "preview",
        {
            "source_dir": str(src),
            "path": hits[0]["path"],
            "page": 1,
            "targets": [dict(loc, id=i) for i, loc in enumerate(hits)],
        },
        work,
    )
    assert frame["pages"] == 3 and frame["marks"]["0"] != frame["marks"]["1"]
    with Image.open(io.BytesIO(base64.b64decode(frame["image"].split(",", 1)[1]))) as image:
        assert image.size == (frame["width"], frame["height"])
        image.verify()

    applied = invoke(
        binary,
        "apply",
        {
            "source_dir": str(src),
            "source_revision": scan["source_revision"],
            "rules": [
                {"find": spelling, "replace": alias}
                for item, alias in [(person, "成员甲"), (mobile, "138****8000")]
                for spelling in item.get("variants", [item["value"]])
            ],
        },
        work,
    )
    assert fingerprint(src) == baseline
    out = Path(applied["output_dir"])
    assert out.parent == work and "成员甲" in out.name
    assert Path(applied["map_path"]).parent == work
    assert not any("周小雨" in str(p) or "cloak_map.json" in p.name for p in out.rglob("*"))
    assert next(out.rglob("*.txt")).read_text(encoding="utf-8").count("成员甲") == 12
    assert next(out.rglob("*.md")).read_bytes() == next(src.rglob("*.md")).read_bytes()
    with pymupdf.open(next(out.rglob("*.pdf"))) as doc:
        text = "".join(p.get_text() for p in doc)
        assert "周小雨" not in text and "周 小 雨" not in text and "13800138000" not in text
        assert "成员甲" in text and "138****8000" in text and "办公室" in text
        assert "成员甲" in doc.get_toc()[0][1]
        page = doc[2]
        field = next(page.widgets())
        assert field.field_value == "成员甲" and doc.xref_get_key(field.xref, "DV")[1] == "成员甲"
    book = load_workbook(next(out.rglob("*.xlsx")), read_only=True)
    try:
        assert book.active.title == "成员甲值班表" and book.active["B2"].value == "成员甲"
        assert book.active["C2"].value == "138****8000"
    finally:
        book.close()
    assert Document(next(out.rglob("*.docx"))).tables[0].cell(1, 0).text == "成员甲"
    slide = Presentation(next(out.rglob("*.pptx"))).slides[0]
    assert "成员甲" in slide.notes_slide.notes_text_frame.text
    print(
        f"Verified installed engine: {len(baseline)} files, {person['count']} repeated name hits, "
        "PDF preview + form, Office/text readback, renamed paths and unchanged originals."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="fc-verify-") as folder:
        verify(Path(sys.argv[1]).resolve(strict=True), Path(folder).resolve())
