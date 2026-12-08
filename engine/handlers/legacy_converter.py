"""Auto-converter for legacy 97-2003 Office (.doc/.xls/.ppt) and WPS (.wps/.et/.dps) formats.

Conversion cascade (100% offline, only ever executed on copied files in output_dir):
  1. LibreOffice (`soffice --headless --convert-to ...`) on macOS / Windows / Linux
  2. macOS built-in `/usr/bin/textutil` for `.doc` -> `.docx`
  3. Windows Office / WPS Office COM automation via PowerShell:
     - Microsoft Office: Word.Application / Excel.Application / PowerPoint.Application
     - WPS Office:       KWPS.Application / KET.Application / KWPP.Application
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

LEGACY_OFFICE_MAP: dict[str, str] = {
    ".doc": ".docx",
    ".xls": ".xlsx",
    ".ppt": ".pptx",
    ".wps": ".docx",
    ".et": ".xlsx",
    ".dps": ".pptx",
}


def find_libreoffice() -> str | None:
    """Locate LibreOffice `soffice` executable across macOS, Windows, and Linux."""
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found

    candidates = [
        Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
        Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
        Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    return None


def _convert_via_libreoffice(
    soffice_bin: str, src_path: Path, target_ext: str
) -> Path | None:
    fmt = target_ext.lstrip(".")
    expected = src_path.with_suffix(target_ext)
    with tempfile.TemporaryDirectory(prefix="fc_lo_profile_") as profile_dir:
        profile_uri = Path(profile_dir).as_uri()
        cmd = [
            soffice_bin,
            f"-env:UserInstallation={profile_uri}",
            "--headless",
            "--norestore",
            "--convert-to",
            fmt,
            "--outdir",
            str(src_path.parent),
            str(src_path),
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode == 0 and expected.exists():
            return expected
    return None


def _convert_doc_via_macos_textutil(src_path: Path) -> Path | None:
    textutil = shutil.which("textutil") or (
        "/usr/bin/textutil" if Path("/usr/bin/textutil").exists() else None
    )
    if not textutil:
        return None
    expected = src_path.with_suffix(".docx")
    proc = subprocess.run(
        [textutil, "-convert", "docx", str(src_path), "-output", str(expected)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode == 0 and expected.exists():
        return expected
    return None


def _convert_via_windows_com(src_path: Path, target_ext: str) -> tuple[Path | None, str]:
    """Convert via Windows Microsoft Office or WPS Office COM automation."""
    if platform.system().lower() != "windows":
        return None, ""
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        return None, ""

    expected = src_path.with_suffix(target_ext)
    src_escaped = str(src_path.resolve()).replace("'", "''")
    dst_escaped = str(expected.resolve()).replace("'", "''")

    if target_ext == ".docx":
        candidates = [
            ("Microsoft Word COM", "Word.Application", 16),
            ("WPS Office COM", "KWPS.Application", 16),
            ("WPS Office COM", "WPS.Application", 16),
        ]
        for label, prog_id, fmt_code in candidates:
            script = (
                f"$app = New-Object -ComObject '{prog_id}'; "
                "$app.Visible = $false; $app.DisplayAlerts = 0; "
                f"try {{ $doc = $app.Documents.Open('{src_escaped}', $false, $true); "
                f"try {{ $doc.SaveAs2('{dst_escaped}', {fmt_code}) }} "
                f"catch {{ $doc.SaveAs('{dst_escaped}', 12) }}; "
                "$doc.Close($false) } "
                "finally { $app.Quit() }"
            )
            proc = subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode == 0 and expected.exists():
                return expected, label

    elif target_ext == ".xlsx":
        candidates = [
            ("Microsoft Excel COM", "Excel.Application", 51),
            ("WPS Spreadsheets COM", "KET.Application", 51),
            ("WPS Spreadsheets COM", "ET.Application", 51),
        ]
        for label, prog_id, fmt_code in candidates:
            script = (
                f"$app = New-Object -ComObject '{prog_id}'; "
                "$app.Visible = $false; $app.DisplayAlerts = $false; "
                f"try {{ $wb = $app.Workbooks.Open('{src_escaped}', 0, $true); "
                f"$wb.SaveAs('{dst_escaped}', {fmt_code}); $wb.Close($false) }} "
                "finally { $app.Quit() }"
            )
            proc = subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode == 0 and expected.exists():
                return expected, label

    elif target_ext == ".pptx":
        candidates = [
            ("Microsoft PowerPoint COM", "PowerPoint.Application", 24),
            ("WPS Presentation COM", "KWPP.Application", 24),
            ("WPS Presentation COM", "WPP.Application", 24),
        ]
        for label, prog_id, fmt_code in candidates:
            script = (
                f"$app = New-Object -ComObject '{prog_id}'; "
                f"try {{ $prs = $app.Presentations.Open('{src_escaped}', $true, $false, $false); "
                f"$prs.SaveAs('{dst_escaped}', {fmt_code}); $prs.Close() }} "
                "finally { $app.Quit() }"
            )
            proc = subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode == 0 and expected.exists():
                return expected, label

    return None, ""


def has_converter_for(ext: str) -> tuple[bool, str]:
    """Check whether an offline converter is available for a legacy/WPS extension."""
    ext_lower = ext.lower()
    if ext_lower not in LEGACY_OFFICE_MAP:
        return False, ""

    if find_libreoffice():
        return True, "LibreOffice"
    if ext_lower == ".doc" and platform.system().lower() == "darwin":
        if shutil.which("textutil") or Path("/usr/bin/textutil").exists():
            return True, "macOS textutil"
    if platform.system().lower() == "windows" and (
        shutil.which("powershell") or shutil.which("pwsh")
    ):
        return True, "Microsoft Office / WPS COM"
    return False, ""


def convert_legacy_office_file(src_path: Path) -> tuple[Path | None, str]:
    """Convert a copied .doc/.xls/.ppt/.wps/.et/.dps file into .docx/.xlsx/.pptx.

    Returns (converted_path, backend_name) on success, or (None, "") if no converter succeeded.
    """
    ext_lower = src_path.suffix.lower()
    target_ext = LEGACY_OFFICE_MAP.get(ext_lower)
    if not target_ext:
        return None, ""

    # 1. On Windows, prefer native Office / WPS COM for WPS proprietary formats (.wps/.et/.dps)
    if platform.system().lower() == "windows" and ext_lower in {".wps", ".et", ".dps"}:
        try:
            converted, label = _convert_via_windows_com(src_path, target_ext)
            if converted is not None:
                return converted, label
        except Exception:
            pass

    # 2. LibreOffice (highest cross-platform fidelity across .doc/.xls/.ppt)
    soffice = find_libreoffice()
    if soffice:
        try:
            converted = _convert_via_libreoffice(soffice, src_path, target_ext)
            if converted is not None:
                return converted, "LibreOffice"
        except Exception:
            pass

    # 3. macOS built-in textutil for .doc -> .docx
    if ext_lower == ".doc" and platform.system().lower() == "darwin":
        try:
            converted = _convert_doc_via_macos_textutil(src_path)
            if converted is not None:
                return converted, "macOS textutil"
        except Exception:
            pass

    # 4. Windows Microsoft Office / WPS Office COM automation
    if platform.system().lower() == "windows":
        try:
            converted, label = _convert_via_windows_com(src_path, target_ext)
            if converted is not None:
                return converted, label
        except Exception:
            pass

    return None, ""
