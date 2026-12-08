"""Auto-converter for legacy 97-2003 binary Office formats (.doc, .xls, .ppt).

Conversion cascade (100% offline, only ever executed on copied files in output_dir):
  1. LibreOffice (`soffice --headless --convert-to ...`) on macOS / Windows / Linux
  2. macOS built-in `/usr/bin/textutil` for `.doc` -> `.docx`
  3. Windows Microsoft Office COM automation via PowerShell for `.doc` / `.xls` / `.ppt`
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


def _convert_via_windows_office_com(src_path: Path, target_ext: str) -> Path | None:
    if platform.system().lower() != "windows":
        return None
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        return None

    expected = src_path.with_suffix(target_ext)
    src_escaped = str(src_path.resolve()).replace("'", "''")
    dst_escaped = str(expected.resolve()).replace("'", "''")

    if target_ext == ".docx":
        script = (
            "$app = New-Object -ComObject Word.Application; "
            "$app.Visible = $false; $app.DisplayAlerts = 0; "
            f"try {{ $doc = $app.Documents.Open('{src_escaped}', $false, $true); "
            f"$doc.SaveAs2('{dst_escaped}', 16); $doc.Close($false) }} "
            "finally { $app.Quit() }"
        )
    elif target_ext == ".xlsx":
        script = (
            "$app = New-Object -ComObject Excel.Application; "
            "$app.Visible = $false; $app.DisplayAlerts = $false; "
            f"try {{ $wb = $app.Workbooks.Open('{src_escaped}', 0, $true); "
            f"$wb.SaveAs('{dst_escaped}', 51); $wb.Close($false) }} "
            "finally { $app.Quit() }"
        )
    elif target_ext == ".pptx":
        script = (
            "$app = New-Object -ComObject PowerPoint.Application; "
            f"try {{ $prs = $app.Presentations.Open('{src_escaped}', $true, $false, $false); "
            f"$prs.SaveAs('{dst_escaped}', 24); $prs.Close() }} "
            "finally { $app.Quit() }"
        )
    else:
        return None

    proc = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode == 0 and expected.exists():
        return expected
    return None


def has_converter_for(ext: str) -> tuple[bool, str]:
    """Check whether an offline converter is available for a legacy extension."""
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
        return True, "Microsoft Office COM"
    return False, ""


def convert_legacy_office_file(src_path: Path) -> tuple[Path | None, str]:
    """Convert a copied .doc/.xls/.ppt file into .docx/.xlsx/.pptx in the same directory.

    Returns (converted_path, backend_name) on success, or (None, "") if no converter succeeded.
    """
    ext_lower = src_path.suffix.lower()
    target_ext = LEGACY_OFFICE_MAP.get(ext_lower)
    if not target_ext:
        return None, ""

    # 1. LibreOffice (highest fidelity across all 3 formats)
    soffice = find_libreoffice()
    if soffice:
        try:
            converted = _convert_via_libreoffice(soffice, src_path, target_ext)
            if converted is not None:
                return converted, "LibreOffice"
        except Exception:
            pass

    # 2. macOS built-in textutil for .doc -> .docx
    if ext_lower == ".doc" and platform.system().lower() == "darwin":
        try:
            converted = _convert_doc_via_macos_textutil(src_path)
            if converted is not None:
                return converted, "macOS textutil"
        except Exception:
            pass

    # 3. Windows Microsoft Office COM automation
    if platform.system().lower() == "windows":
        try:
            converted = _convert_via_windows_office_com(src_path, target_ext)
            if converted is not None:
                return converted, "Microsoft Office COM"
        except Exception:
            pass

    return None, ""
