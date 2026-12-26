"""Image OCR scanning & visual redaction handler (.png, .jpg, .jpeg, .webp, .bmp, .tif, .tiff).

Uses 100% offline OS-native OCR (zero extra model downloads, zero Sidecar bloat):
  - macOS: Apple Vision (VNRecognizeTextRequest via built-in /usr/bin/osascript JXA)
  - Windows: Windows.Media.Ocr (WinRT OcrEngine via built-in PowerShell)
"""

from __future__ import annotations

import json
import math
import platform
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from engine.handlers import HandlerResult
from engine.protocol import TaskOptions
from engine.rules import ReplacementEngine

IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
)


@dataclass(slots=True)
class OcrWord:
    text: str
    box: tuple[int, int, int, int]


@dataclass(slots=True)
class OcrLine:
    text: str
    # Pixel bounding box (x0, y0, x1, y1) with top-left origin
    box: tuple[int, int, int, int]
    words: list[OcrWord] = field(default_factory=list)


_MACOS_VISION_JXA = r"""
ObjC.import("Vision");
ObjC.import("Foundation");
ObjC.import("AppKit");

function run(argv) {
    var imgPath = argv[0];
    var outJsonPath = argv[1];

    var data = $.NSData.dataWithContentsOfFile(imgPath);
    var handler = $.VNImageRequestHandler.alloc.initWithDataOptions(data, $({}));
    var req = $.VNRecognizeTextRequest.alloc.init;
    req.recognitionLevel = 0;
    req.usesLanguageCorrection = true;
    req.recognitionLanguages = $(["zh-Hans", "zh-Hant", "en-US"]);

    var errPtr = Ref();
    var ok = handler.performRequestsError($([req]), errPtr);
    if (!ok) {
        req.usesCPUOnly = true;
        errPtr = Ref();
        ok = handler.performRequestsError($([req]), errPtr);
    }
    var results = [];
    if (ok) {
        var obsList = req.results;
        var count = obsList ? obsList.count : 0;
        for (var i = 0; i < count; i++) {
            var obs = obsList.objectAtIndex(i);
            var cands = obs.topCandidates(1);
            if (!cands || cands.count === 0) continue;
            var cand = cands.objectAtIndex(0);
            var text = ObjC.unwrap(cand.string);
            var bb = obs.boundingBox;
            // Vision reports ranges in UTF-16 offsets. Use real glyph boxes, never
            // a fraction of the line width (mixed CJK and digits are common).
            var words = [];
            try {
                for (var k = 0; k < text.length; ) {
                    var size = /[\uD800-\uDBFF]/.test(text[k]) ? 2 : 1;
                    var glyph = text.substr(k, size);
                    if (!/\s/.test(glyph)) {
                        var part = cand.boundingBoxForRangeError($.NSMakeRange(k, size), Ref());
                        if (!part || part.isNil()) { words = []; break; }
                        var box = part.boundingBox;
                        if (box.size.width <= 0 || box.size.height <= 0) { words = []; break; }
                        words.push({text: glyph, x: box.origin.x, y: box.origin.y,
                                    w: box.size.width, h: box.size.height});
                    }
                    k += size;
                }
            } catch (unavailable) {
                words = [];
            }
            results.push({
                text: text,
                words: words,
                x: bb.origin.x,
                y: bb.origin.y,
                w: bb.size.width,
                h: bb.size.height
            });
        }
    }

    var payload = { ok: Boolean(ok), items: results };
    var jsonStr = JSON.stringify(payload);
    var nsStr = $.NSString.stringWithString(jsonStr);
    nsStr.writeToFileAtomicallyEncodingError(outJsonPath, true, $.NSUTF8StringEncoding, Ref());
    return "OK";
}
"""

_WINDOWS_OCR_PS = r"""
param([string]$ImgPath, [string]$OutJsonPath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]

function Await($WinRtTask, $ResultType) {
    $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() |
        Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
    exit 2
}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImgPath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$ocrRes = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])

$lines = @()
foreach ($line in $ocrRes.Lines) {
    $minX = [double]::MaxValue; $minY = [double]::MaxValue
    $maxX = 0.0; $maxY = 0.0
    $words = @()
    foreach ($w in $line.Words) {
        $r = $w.BoundingRect
        if ($r.X -lt $minX) { $minX = $r.X }
        if ($r.Y -lt $minY) { $minY = $r.Y }
        if (($r.X + $r.Width) -gt $maxX) { $maxX = $r.X + $r.Width }
        if (($r.Y + $r.Height) -gt $maxY) { $maxY = $r.Y + $r.Height }
        $words += [PSCustomObject]@{
            text = $w.Text
            x0 = [int][Math]::Floor($r.X)
            y0 = [int][Math]::Floor($r.Y)
            x1 = [int][Math]::Ceiling($r.X + $r.Width)
            y1 = [int][Math]::Ceiling($r.Y + $r.Height)
        }
    }
    if ($maxX -gt $minX -and $maxY -gt $minY) {
        $lines += [PSCustomObject]@{
            text = $line.Text
            x0 = [int][Math]::Floor($minX)
            y0 = [int][Math]::Floor($minY)
            x1 = [int][Math]::Ceiling($maxX)
            y1 = [int][Math]::Ceiling($maxY)
            words = $words
        }
    }
}
$lines | ConvertTo-Json -Depth 4 -Compress | Set-Content -Path $OutJsonPath -Encoding UTF8
"""


def _ocr_macos_vision(file_path: Path, width: int, height: int) -> list[OcrLine] | None:
    osascript = shutil.which("osascript") or (
        "/usr/bin/osascript" if Path("/usr/bin/osascript").exists() else None
    )
    if not osascript:
        return None

    with tempfile.TemporaryDirectory(prefix="fc_ocr_") as tmp_dir:
        tmp = Path(tmp_dir)
        script_path = tmp / "ocr.js"
        out_path = tmp / "out.json"
        script_path.write_text(_MACOS_VISION_JXA, encoding="utf-8")

        proc = subprocess.run(
            [osascript, "-l", "JavaScript", str(script_path), str(file_path.resolve()), str(out_path)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0 or not out_path.exists():
            return None

        parsed = json.loads(out_path.read_text(encoding="utf-8"))
        if not isinstance(parsed, dict) or not parsed.get("ok"):
            return None
        raw_items = parsed.get("items", [])
        lines: list[OcrLine] = []
        def pixel_box(item: dict[str, Any]) -> tuple[int, int, int, int]:
            # Vision uses normalized coordinates relative to the bottom left.
            return (
                max(0, math.floor(item["x"] * width)),
                max(0, math.floor((1 - item["y"] - item["h"]) * height)),
                min(width, math.ceil((item["x"] + item["w"]) * width)),
                min(height, math.ceil((1 - item["y"]) * height)),
            )

        for item in raw_items:
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            box = pixel_box(item)
            if box[2] > box[0] and box[3] > box[1]:
                words = [OcrWord(part["text"], pixel_box(part)) for part in item.get("words", [])]
                lines.append(OcrLine(text=text, box=box, words=words))
        return lines


def _ocr_windows_winrt(file_path: Path) -> list[OcrLine] | None:
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        return None

    with tempfile.TemporaryDirectory(prefix="fc_ocr_") as tmp_dir:
        tmp = Path(tmp_dir)
        script_path = tmp / "ocr.ps1"
        out_path = tmp / "out.json"
        script_path.write_text(_WINDOWS_OCR_PS, encoding="utf-8")

        proc = subprocess.run(
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                str(file_path.resolve()),
                str(out_path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0 or not out_path.exists():
            return None

        raw_text = out_path.read_text(encoding="utf-8-sig").strip()
        if not raw_text:
            return []
        parsed = json.loads(raw_text)
        if isinstance(parsed, dict):
            parsed = [parsed]
        lines: list[OcrLine] = []
        for item in parsed:
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            raw_words = item.get("words") or []
            if isinstance(raw_words, dict):
                raw_words = [raw_words]
            words = [
                OcrWord(
                    text=str(w.get("text", "")),
                    box=(
                        int(w["x0"]),
                        int(w["y0"]),
                        int(w["x1"]),
                        int(w["y1"]),
                    ),
                )
                for w in raw_words
                if str(w.get("text", "")).strip()
            ]
            lines.append(
                OcrLine(
                    text=text,
                    box=(
                        int(item["x0"]),
                        int(item["y0"]),
                        int(item["x1"]),
                        int(item["y1"]),
                    ),
                    words=words,
                )
            )
        return lines


def recognize_image_text(file_path: Path, width: int, height: int) -> list[OcrLine] | None:
    """Run OS-native offline OCR. Returns None if no OCR backend is available."""
    sys_name = platform.system().lower()
    if sys_name == "darwin":
        return _ocr_macos_vision(file_path, width, height)
    if sys_name == "windows":
        return _ocr_windows_winrt(file_path)
    return None


def extract_image_ocr_text(file_path: Path) -> list[str] | None:
    """Extract all OCR text lines across all frames of an image for auto-privacy detection.

    Returns None if OCR backend is unavailable.
    """
    chunks: list[str] = []
    with Image.open(file_path) as im:
        n_frames = max(1, int(getattr(im, "n_frames", 1)))
        if n_frames == 1:
            lines = recognize_image_text(file_path, im.width, im.height)
            if lines is None:
                return None
            return [line.text for line in lines if line.text]

        with tempfile.TemporaryDirectory(prefix="fc_ocr_frames_") as tmp_dir:
            for idx in range(n_frames):
                im.seek(idx)
                frame_path = Path(tmp_dir) / f"frame_{idx}.png"
                im.convert("RGB").save(str(frame_path), format="PNG")
                lines = recognize_image_text(frame_path, im.width, im.height)
                if lines is None:
                    return None
                chunks.extend(line.text for line in lines if line.text)
    return chunks


def _redaction_box_for_match(
    line: OcrLine,
    start: int,
    end: int,
    img_w: int,
    img_h: int,
) -> tuple[int, int, int, int]:
    """Compute a safe pixel redaction box for a matched span inside an OCR line.

    - If accurate per-word bounding boxes are available from OCR, use the exact union
      of the overlapping word boxes (with generous padding).
    - Otherwise (line-level box only), NEVER guess proportional-font sub-widths via
      character-count ratios (which can leave glyphs exposed!); conservatively redact
      the full line bounding box so zero sensitive pixels can leak.
    """
    x0, y0, x1, y1 = line.box
    # On sideways scans the height is the length of the entire line. Padding
    # based on that dimension can destroy adjacent rows of unrelated data.
    thickness = min(x1 - x0, y1 - y0)
    pad_x = max(4, int(thickness * 0.14))
    pad_y = max(3, int(thickness * 0.12))

    if line.words:
        # Map each word to its character span inside line.text
        cursor = 0
        matched_boxes: list[tuple[int, int, int, int]] = []
        for w in line.words:
            pos = line.text.find(w.text, cursor)
            if pos == -1 or line.text[cursor:pos].strip():
                matched_boxes = []
                break
            w_end = pos + len(w.text)
            cursor = w_end
            if w_end > start and pos < end:
                matched_boxes.append(w.box)

        if matched_boxes and not line.text[cursor:].strip():
            ux0 = min(b[0] for b in matched_boxes)
            uy0 = min(b[1] for b in matched_boxes)
            ux1 = max(b[2] for b in matched_boxes)
            uy1 = max(b[3] for b in matched_boxes)
            return (
                max(0, ux0 - pad_x),
                max(0, uy0 - pad_y),
                min(img_w, ux1 + pad_x),
                min(img_h, uy1 + pad_y),
            )

    # Conservative full-line redaction when word-level coordinates are unavailable
    return (
        max(0, x0 - pad_x),
        max(0, y0 - pad_y),
        min(img_w, x1 + pad_x),
        min(img_h, y1 + pad_y),
    )


def _load_cjk_font(size: int) -> Any:
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=max(10, size))
            except Exception:
                continue
    return ImageFont.load_default()


def _draw_redactions(
    img: Image.Image,
    redactions: list[tuple[tuple[int, int, int, int], str]],
) -> Image.Image:
    working = img.convert("RGBA")
    draw = ImageDraw.Draw(working)
    for (sx0, sy0, sx1, sy1), rep_text in redactions:
        box_h = max(12, sy1 - sy0)
        box_w = max(12, sx1 - sx0)
        draw.rounded_rectangle(
            [sx0, sy0, sx1, sy1],
            radius=max(2, min(6, box_h // 5)),
            fill=(17, 24, 39, 255),
        )
        font_size = max(10, int(box_h * 0.68))
        font = _load_cjk_font(font_size)
        while font_size > 10:
            bbox = draw.textbbox((0, 0), rep_text, font=font)
            tw = bbox[2] - bbox[0]
            if tw <= box_w - 6:
                break
            font_size = max(10, font_size - 2)
            font = _load_cjk_font(font_size)

        bbox = draw.textbbox((0, 0), rep_text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = sx0 + max(2, (box_w - tw) // 2)
        ty = sy0 + max(1, (box_h - th) // 2) - bbox[1]
        draw.text((tx, ty), rep_text, fill=(255, 255, 255, 255), font=font)
    return working


def process_image(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
) -> HandlerResult:
    result = HandlerResult()

    with Image.open(file_path) as im:
        n_frames = max(1, int(getattr(im, "n_frames", 1)))
        has_exif = bool(im.info.get("exif"))
        ext = file_path.suffix.lower()

        if n_frames == 1:
            width, height = im.size
            redactions: list[tuple[tuple[int, int, int, int], str]] = []
            if options.replace_content and engine.has_rules:
                ocr_lines = recognize_image_text(file_path, width, height)
                if ocr_lines is None:
                    result.warnings.append(
                        {
                            "code": "image_ocr_unavailable",
                            "message": "当前系统未检测到可用的原生离线 OCR 引擎，已跳过图片正文识别（仅处理文件名）",
                        }
                    )
                else:
                    for line in ocr_lines:
                        matches = engine.find_matches(line.text)
                        for m in matches:
                            result.hits[m.rule_find] = result.hits.get(m.rule_find, 0) + 1
                            box = _redaction_box_for_match(
                                line, m.start, m.end, width, height
                            )
                            redactions.append((box, m.replacement or "***"))

            if dry_run:
                return result

            needs_save = False
            working = _draw_redactions(im, redactions) if redactions else im.copy()
            if redactions:
                result.modified = True
                needs_save = True

            if options.clear_metadata and has_exif:
                result.metadata_cleared = True
                needs_save = True

            if needs_save:
                out_img = working
                if ext in {".jpg", ".jpeg", ".bmp"} and out_img.mode == "RGBA":
                    out_img = out_img.convert("RGB")
                save_kwargs: dict[str, Any] = {}
                if ext in {".jpg", ".jpeg"}:
                    save_kwargs["quality"] = 95
                out_img.save(str(file_path), **save_kwargs)
            return result

        # Multi-page image (e.g. multi-page TIFF): process & preserve EVERY frame!
        processed_frames: list[Image.Image] = []
        any_frame_modified = False
        ocr_warned = False

        with tempfile.TemporaryDirectory(prefix="fc_tiff_") as tmp_dir:
            for frame_idx in range(n_frames):
                im.seek(frame_idx)
                frame_copy = im.copy()
                fw, fh = frame_copy.size
                frame_redactions: list[tuple[tuple[int, int, int, int], str]] = []

                if options.replace_content and engine.has_rules:
                    tmp_frame = Path(tmp_dir) / f"page_{frame_idx}.png"
                    frame_copy.convert("RGB").save(str(tmp_frame), format="PNG")
                    ocr_lines = recognize_image_text(tmp_frame, fw, fh)
                    if ocr_lines is None:
                        if not ocr_warned:
                            result.warnings.append(
                                {
                                    "code": "image_ocr_unavailable",
                                    "message": "当前系统未检测到可用的原生离线 OCR 引擎，已跳过图片正文识别（仅处理文件名）",
                                }
                            )
                            ocr_warned = True
                    else:
                        for line in ocr_lines:
                            matches = engine.find_matches(line.text)
                            for m in matches:
                                result.hits[m.rule_find] = (
                                    result.hits.get(m.rule_find, 0) + 1
                                )
                                box = _redaction_box_for_match(
                                    line, m.start, m.end, fw, fh
                                )
                                frame_redactions.append((box, m.replacement or "***"))

                if not dry_run:
                    if frame_redactions:
                        frame_out = _draw_redactions(frame_copy, frame_redactions).convert(
                            "RGB"
                        )
                        any_frame_modified = True
                    else:
                        frame_out = frame_copy.convert("RGB")
                    processed_frames.append(frame_out)

        if dry_run:
            return result

        needs_save = any_frame_modified
        if any_frame_modified:
            result.modified = True
        if options.clear_metadata and has_exif:
            result.metadata_cleared = True
            needs_save = True

        if needs_save and processed_frames:
            processed_frames[0].save(
                str(file_path),
                save_all=True,
                append_images=processed_frames[1:],
            )

    return result
