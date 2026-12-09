"""End-to-end pytest for offline image OCR scan, copy-and-redact, and EXIF cleanup."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from engine.handlers import image_handler
from engine.handlers.image_handler import OcrLine, _load_cjk_font, process_image
from engine.protocol import ReplacementRule, TaskOptions
from engine.rules import ReplacementEngine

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
        parsed = json.loads(line)
        assert "type" in parsed
        events.append(parsed)
    return proc.returncode, events, proc.stderr


def test_image_dry_run_and_visual_redaction(tmp_path: Path, monkeypatch: Any) -> None:
    """Verify image Dry-Run hit detection, pixel redaction + replacement text, and original safety."""
    img_path = tmp_path / "星辰科技_合同截图.png"
    im = Image.new("RGB", (900, 320), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    font = _load_cjk_font(40)
    draw.text((40, 60), "Client: ACME_SECRET Corp", fill=(15, 23, 42), font=font)
    draw.text((40, 160), "甲方单位：星辰科技有限公司", fill=(15, 23, 42), font=font)
    im.save(str(img_path))
    orig_bytes = img_path.read_bytes()

    # Use live native OCR if available with both EN+ZH recognition; otherwise stub deterministically for CI/sandbox
    live_probe = image_handler.recognize_image_text(img_path, 900, 320)
    joined_probe = "\n".join(line.text for line in (live_probe or []))
    if not live_probe or "ACME_SECRET" not in joined_probe or "星辰科技有限公司" not in joined_probe:
        monkeypatch.setattr(
            image_handler,
            "recognize_image_text",
            lambda _p, _w, _h: [
                OcrLine(text="Client: ACME_SECRET Corp", box=(40, 60, 560, 110)),
                OcrLine(text="甲方单位：星辰科技有限公司", box=(40, 160, 560, 215)),
            ],
        )

    engine = ReplacementEngine(
        [
            ReplacementRule(find="星辰科技有限公司", replace="主体甲"),
            ReplacementRule(find="ACME_SECRET", replace="PROJECT_X"),
        ]
    )
    opts = TaskOptions(replace_content=True, clear_metadata=True)

    # 1. Dry-Run must report hits without touching the image bytes
    dry_res = process_image(img_path, engine, opts, dry_run=True)
    assert dry_res.hits.get("ACME_SECRET", 0) >= 1
    assert dry_res.hits.get("星辰科技有限公司", 0) >= 1
    assert img_path.read_bytes() == orig_bytes

    # 2. Apply on a copy (mimicking renamer copytree) must redact pixels and leave original untouched
    copy_path = tmp_path / "copy_masked.png"
    copy_path.write_bytes(orig_bytes)

    apply_res = process_image(copy_path, engine, opts, dry_run=False)
    assert apply_res.modified is True
    assert img_path.read_bytes() == orig_bytes
    assert copy_path.read_bytes() != orig_bytes

    # Verify dark redaction mask was actually drawn over the target region
    with Image.open(copy_path) as out_im:
        rgb = out_im.convert("RGB")
        # Sample inside the redacted "星辰科技有限公司" region
        sample_px = rgb.getpixel((380, 185))
        assert sample_px != (255, 255, 255)


def test_image_cli_copy_preserves_original_and_renames(tmp_path: Path) -> None:
    """Verify CLI scan -> apply -> restore keeps original image untouched and renames/restores cleanly."""
    src_dir = tmp_path / "截图资料_星辰科技"
    src_dir.mkdir(parents=True, exist_ok=True)
    img_path = src_dir / "星辰科技_发票.png"
    Image.new("RGB", (300, 120), (255, 255, 255)).save(str(img_path))
    orig_bytes = img_path.read_bytes()

    out_dir = tmp_path / "masked"
    restored_dir = tmp_path / "restored"
    cfg_path = tmp_path / "task.json"
    cfg_path.write_text(
        json.dumps(
            {
                "source_dir": str(src_dir),
                "output_dir": str(out_dir),
                "rules": [{"find": "星辰科技", "replace": "公司甲"}],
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

    rc, apply_events, stderr = _run_cli("apply", "--config", str(cfg_path))
    assert rc == 0, f"apply failed: {stderr}"
    assert img_path.read_bytes() == orig_bytes
    assert (out_dir / "公司甲_发票.png").exists()
    assert not (out_dir / "cloak_map.json").exists()

    apply_res = next(e for e in apply_events if e["type"] == "result")["data"]
    rc, _, stderr = _run_cli(
        "restore", "--map", str(apply_res["map_path"]), "--target", str(restored_dir)
    )
    assert rc == 0, f"restore failed: {stderr}"
    assert (restored_dir / "星辰科技_发票.png").exists()


def test_f03_image_proportional_font_redaction_and_word_boxes(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """F03: Line-only OCR redacts conservatively across full line so zero pixels leak."""
    img_path = tmp_path / "proportional.png"
    im = Image.new("RGB", (600, 120), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    font = _load_cjk_font(36)
    draw.text((30, 35), "Client: TOKEN_ALPHA", fill=(0, 0, 0), font=font)
    im.save(str(img_path))

    monkeypatch.setattr(
        image_handler,
        "recognize_image_text",
        lambda _p, _w, _h: [
            OcrLine(text="Client: TOKEN_ALPHA", box=(30, 35, 480, 80)),
        ],
    )
    engine = ReplacementEngine([ReplacementRule(find="TOKEN_ALPHA", replace="MASKED")])
    opts = TaskOptions(replace_content=True, clear_metadata=True)

    res = process_image(img_path, engine, opts, dry_run=False)
    assert res.modified is True
    with Image.open(img_path) as out_im:
        rgb = out_im.convert("RGB")
        assert rgb.getpixel((170, 55)) != (255, 255, 255)
        assert rgb.getpixel((60, 55)) != (255, 255, 255)


def test_f15_image_auto_privacy_detection_in_scan(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """F15: Auto-detect scan must extract OCR text from images and surface privacy entities."""
    from engine.protocol import TaskConfig
    from engine.scanner import scan_directory

    src_dir = tmp_path / "img_privacy"
    src_dir.mkdir()
    img_path = src_dir / "receipt.png"
    Image.new("RGB", (400, 120), (255, 255, 255)).save(str(img_path))

    monkeypatch.setattr(
        image_handler,
        "recognize_image_text",
        lambda _p, _w, _h: [
            OcrLine(text="Contact: 13812345678 / alice@example.com", box=(10, 10, 380, 60))
        ],
    )

    cfg = TaskConfig(
        source_dir=src_dir,
        output_dir=tmp_path / "img_privacy_out",
        rules=[],
        options=TaskOptions(auto_detect=True),
    )
    res = scan_directory(cfg)
    detected_vals = {e["value"] for e in res["detected_entities"]}
    assert "13812345678" in detected_vals
    assert "alice@example.com" in detected_vals


def test_f18_multipage_tiff_preserves_all_frames(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """F18: Multi-frame TIFF redaction must preserve all pages."""
    tiff_path = tmp_path / "multipage.tiff"
    f1 = Image.new("RGB", (300, 100), (255, 255, 255))
    f2 = Image.new("RGB", (300, 100), (240, 240, 240))
    f3 = Image.new("RGB", (300, 100), (220, 220, 220))
    f1.save(str(tiff_path), save_all=True, append_images=[f2, f3])

    monkeypatch.setattr(
        image_handler,
        "recognize_image_text",
        lambda _p, _w, _h: [OcrLine(text="CONFIDENTIAL_ITEM", box=(10, 20, 260, 60))],
    )

    engine = ReplacementEngine([ReplacementRule(find="CONFIDENTIAL_ITEM", replace="MASK")])
    opts = TaskOptions(replace_content=True, clear_metadata=True)
    res = process_image(tiff_path, engine, opts, dry_run=False)
    assert res.modified is True

    with Image.open(tiff_path) as out_im:
        assert getattr(out_im, "n_frames", 1) == 3

