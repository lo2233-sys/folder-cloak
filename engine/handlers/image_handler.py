"""Image OCR scanning & visual redaction handler (.png, .jpg, .jpeg, .webp, .bmp, .tif, .tiff).

Uses 100% offline OS-native OCR (zero extra model downloads, zero Sidecar bloat):
  - macOS: Apple Vision (VNRecognizeTextRequest via built-in /usr/bin/osascript JXA)
  - Windows: Windows.Media.Ocr (WinRT OcrEngine via built-in PowerShell)
"""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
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
class OcrLine:
    text: str
    # Pixel bounding box (x0, y0, x1, y1) with top-left origin
    box: tuple[int, int, int, int]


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
            results.push({
                text: text,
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

$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImgPath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$ocrRes = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])

$lines = @()
foreach ($line in $ocrRes.Lines) {
    $minX = [double]::MaxValue; $minY = [double]::MaxValue
    $maxX = 0.0; $maxY = 0.0
    foreach ($w in $line.Words) {
        $r = $w.BoundingRect
        if ($r.X -lt $minX) { $minX = $r.X }
        if ($r.Y -lt $minY) { $minY = $r.Y }
        if (($r.X + $r.Width) -gt $maxX) { $maxX = $r.X + $r.Width }
        if (($r.Y + $r.Height) -gt $maxY) { $maxY = $r.Y + $r.Height }
    }
    if ($maxX -gt $minX -and $maxY -gt $minY) {
        $lines += [PSCustomObject]@{
            text = $line.Text
            x0 = [int][Math]::Floor($minX)
            y0 = [int][Math]::Floor($minY)
            x1 = [int][Math]::Ceiling($maxX)
            y1 = [int][Math]::Ceiling($maxY)
        }
    }
}
$lines | ConvertTo-Json -Compress | Set-Content -Path $OutJsonPath -Encoding UTF8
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
        for item in raw_items:
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            # Apple Vision uses normalized bottom-left coordinates (0..1)
            x0 = max(0, int(item["x"] * width))
            x1 = min(width, int((item["x"] + item["w"]) * width))
            y0 = max(0, int((1.0 - (item["y"] + item["h"])) * height))
            y1 = min(height, int((1.0 - item["y"]) * height))
            if x1 > x0 and y1 > y0:
                lines.append(OcrLine(text=text, box=(x0, y0, x1, y1)))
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
            lines.append(
                OcrLine(
                    text=text,
                    box=(
                        int(item["x0"]),
                        int(item["y0"]),
                        int(item["x1"]),
                        int(item["y1"]),
                    ),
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


def _char_weight(ch: str) -> float:
    return 2.0 if ord(ch) > 127 else 1.0


def _sub_box_for_span(
    text: str,
    line_box: tuple[int, int, int, int],
    start: int,
    end: int,
    img_w: int,
    img_h: int,
) -> tuple[int, int, int, int]:
    """Estimate exact pixel sub-box for a matched substring inside an OCR line."""
    x0, y0, x1, y1 = line_box
    total_w = sum(_char_weight(c) for c in text) or 1.0
    prefix_w = sum(_char_weight(c) for c in text[:start])
    match_w = sum(_char_weight(c) for c in text[start:end])

    line_px = max(1, x1 - x0)
    pad_x = max(3, int((y1 - y0) * 0.12))
    pad_y = max(2, int((y1 - y0) * 0.10))

    sx0 = max(0, int(x0 + (prefix_w / total_w) * line_px) - pad_x)
    sx1 = min(img_w, int(x0 + ((prefix_w + match_w) / total_w) * line_px) + pad_x)
    sy0 = max(0, y0 - pad_y)
    sy1 = min(img_h, y1 + pad_y)
    return (sx0, sy0, sx1, sy1)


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


def process_image(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
) -> HandlerResult:
    result = HandlerResult()

    with Image.open(file_path) as im:
        width, height = im.size
        has_exif = bool(im.info.get("exif"))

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
                        sub_box = _sub_box_for_span(
                            line.text, line.box, m.start, m.end, width, height
                        )
                        redactions.append((sub_box, m.replacement or "***"))

        if dry_run:
            return result

        needs_save = False
        working = im.convert("RGBA") if redactions else im.copy()

        if redactions:
            draw = ImageDraw.Draw(working)
            for (sx0, sy0, sx1, sy1), rep_text in redactions:
                box_h = max(12, sy1 - sy0)
                box_w = max(12, sx1 - sx0)
                # Solid dark mask covering the sensitive word
                draw.rounded_rectangle(
                    [sx0, sy0, sx1, sy1],
                    radius=max(2, min(6, box_h // 5)),
                    fill=(17, 24, 39, 255),
                )
                # Render replacement text centered inside the masked box
                font_size = max(10, int(box_h * 0.68))
                font = _load_cjk_font(font_size)
                # Shrink font if replacement text is wider than box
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

            result.modified = True
            needs_save = True

        if options.clear_metadata and has_exif:
            result.metadata_cleared = True
            needs_save = True

        if needs_save:
            ext = file_path.suffix.lower()
            out_img = working
            if ext in {".jpg", ".jpeg", ".bmp"} and out_img.mode == "RGBA":
                out_img = out_img.convert("RGB")
            # Saving without passing exif= strips camera/GPS metadata cleanly
            save_kwargs: dict[str, Any] = {}
            if ext in {".jpg", ".jpeg"}:
                save_kwargs["quality"] = 95
            out_img.save(str(file_path), **save_kwargs)

    return result
