"""Auto-converter for legacy 97-2003 Office (.doc/.xls/.ppt) and WPS (.wps/.et/.dps) formats.

Conversion cascade (100% offline, only ever executed on copied files in output_dir):
  1. LibreOffice (`soffice --headless --convert-to ...`) on macOS / Windows / Linux
  2. macOS built-in `/usr/bin/textutil` for `.doc` -> `.docx`
  3. Windows Office / WPS Office COM automation via PowerShell:
     - Microsoft Office: Word.Application / Excel.Application / PowerPoint.Application
     - WPS Office:       KWPS.Application / KET.Application / KWPP.Application

Safety: Always converts into an isolated temporary directory first, then assigns a
guaranteed non-colliding filename in `src_path.parent` so an existing modern document
with the same stem (e.g. Contract.docx alongside Contract.doc) is NEVER overwritten.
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


def _pick_non_colliding_target(src_path: Path, target_ext: str) -> tuple[Path, bool]:
    """Return (target_path, had_collision) in src_path.parent without clobbering existing files."""
    preferred = src_path.with_suffix(target_ext)
    if not preferred.exists():
        return preferred, False

    stem = src_path.stem
    candidate = src_path.parent / f"{stem}_converted{target_ext}"
    idx = 2
    while candidate.exists():
        candidate = src_path.parent / f"{stem}_converted_{idx}{target_ext}"
        idx += 1
    return candidate, True


def _convert_via_libreoffice(
    soffice_bin: str, src_path: Path, target_ext: str, out_dir: Path
) -> Path | None:
    fmt = target_ext.lstrip(".")
    expected = out_dir / f"{src_path.stem}{target_ext}"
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
            str(out_dir),
            str(src_path),
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode == 0 and expected.exists() and expected.stat().st_size > 0:
            return expected
    return None


def _convert_doc_via_macos_textutil(src_path: Path, out_dir: Path) -> Path | None:
    textutil = shutil.which("textutil") or (
        "/usr/bin/textutil" if Path("/usr/bin/textutil").exists() else None
    )
    if not textutil:
        return None
    expected = out_dir / f"{src_path.stem}.docx"
    proc = subprocess.run(
        [textutil, "-convert", "docx", str(src_path), "-output", str(expected)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode == 0 and expected.exists() and expected.stat().st_size > 0:
        return expected
    return None


def _convert_via_windows_com(
    src_path: Path, target_ext: str, out_dir: Path
) -> tuple[Path | None, str]:
    """Convert via Windows Microsoft Office or WPS Office COM automation into out_dir."""
    if platform.system().lower() != "windows":
        return None, ""
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        return None, ""

    expected = out_dir / f"{src_path.stem}{target_ext}"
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
            if proc.returncode == 0 and expected.exists() and expected.stat().st_size > 0:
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
            if proc.returncode == 0 and expected.exists() and expected.stat().st_size > 0:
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
            if proc.returncode == 0 and expected.exists() and expected.stat().st_size > 0:
                return expected, label

    return None, ""


def _has_xlrd() -> bool:
    try:
        import xlrd  # noqa: F401

        return True
    except Exception:
        return False


def _convert_xls_via_xlrd(src_path: Path, out_dir: Path) -> Path | None:
    """Pure-Python offline fallback for legacy .xls -> .xlsx using xlrd + openpyxl.

    Works on macOS & Windows even when neither LibreOffice nor Excel is installed.
    """
    try:
        import xlrd
        from openpyxl import Workbook
    except Exception:
        return None

    book = xlrd.open_workbook(str(src_path), formatting_info=False)
    wb = Workbook()
    default_ws = wb.active
    wb.remove(default_ws)

    for sheet_idx in range(book.nsheets):
        src_ws = book.sheet_by_index(sheet_idx)
        dst_ws = wb.create_sheet(title=src_ws.name[:31] or f"Sheet{sheet_idx + 1}")
        for r in range(src_ws.nrows):
            for c in range(src_ws.ncols):
                cell = src_ws.cell(r, c)
                ctype = cell.ctype
                val = cell.value
                if ctype == xlrd.XL_CELL_EMPTY or ctype == xlrd.XL_CELL_BLANK:
                    continue
                if ctype == xlrd.XL_CELL_DATE:
                    try:
                        val = xlrd.xldate_as_datetime(val, book.datemode)
                    except Exception:
                        pass
                elif ctype == xlrd.XL_CELL_BOOLEAN:
                    val = bool(val)
                elif ctype == xlrd.XL_CELL_ERROR:
                    val = xlrd.error_text_from_code.get(val, "#ERROR!")
                dst_ws.cell(row=r + 1, column=c + 1, value=val)

    if not wb.sheetnames:
        wb.create_sheet(title="Sheet1")

    expected = out_dir / f"{src_path.stem}.xlsx"
    wb.save(str(expected))
    wb.close()
    if expected.exists() and expected.stat().st_size > 0:
        return expected
    return None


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
    if ext_lower == ".xls" and _has_xlrd():
        return True, "内置 Python xlrd"
    return False, ""


def convert_legacy_office_file(src_path: Path) -> tuple[Path | None, str]:
    """Convert a copied .doc/.xls/.ppt/.wps/.et/.dps file into .docx/.xlsx/.pptx
    via an isolated temporary directory so existing modern files are never overwritten.

    Returns (converted_path, backend_name) on success, or (None, "") if no converter succeeded.
    """
    ext_lower = src_path.suffix.lower()
    target_ext = LEGACY_OFFICE_MAP.get(ext_lower)
    if not target_ext:
        return None, ""

    with tempfile.TemporaryDirectory(prefix="fc_conv_") as tmp_dir:
        out_dir = Path(tmp_dir)
        tmp_converted: Path | None = None
        backend_label = ""

        # 1. On Windows, prefer native Office / WPS COM for WPS proprietary formats (.wps/.et/.dps)
        if platform.system().lower() == "windows" and ext_lower in {".wps", ".et", ".dps"}:
            try:
                tmp_converted, backend_label = _convert_via_windows_com(
                    src_path, target_ext, out_dir
                )
            except Exception:
                tmp_converted = None

        # 2. LibreOffice (highest cross-platform fidelity across .doc/.xls/.ppt)
        if tmp_converted is None:
            soffice = find_libreoffice()
            if soffice:
                try:
                    tmp_converted = _convert_via_libreoffice(
                        soffice, src_path, target_ext, out_dir
                    )
                    if tmp_converted is not None:
                        backend_label = "LibreOffice"
                except Exception:
                    tmp_converted = None

        # 3. macOS built-in textutil for .doc -> .docx
        if tmp_converted is None and ext_lower == ".doc" and platform.system().lower() == "darwin":
            try:
                tmp_converted = _convert_doc_via_macos_textutil(src_path, out_dir)
                if tmp_converted is not None:
                    backend_label = "macOS textutil"
            except Exception:
                tmp_converted = None

        # 4. Windows Microsoft Office / WPS Office COM automation
        if tmp_converted is None and platform.system().lower() == "windows":
            try:
                tmp_converted, backend_label = _convert_via_windows_com(
                    src_path, target_ext, out_dir
                )
            except Exception:
                tmp_converted = None

        # 5. Pure-Python xlrd fallback for .xls -> .xlsx (works on macOS/Windows without LibreOffice)
        if tmp_converted is None and ext_lower == ".xls":
            try:
                tmp_converted = _convert_xls_via_xlrd(src_path, out_dir)
                if tmp_converted is not None:
                    backend_label = "内置 Python xlrd"
            except Exception:
                tmp_converted = None

        if tmp_converted is None or not tmp_converted.exists():
            return None, ""

        final_target, _had_collision = _pick_non_colliding_target(src_path, target_ext)
        shutil.move(str(tmp_converted), str(final_target))
        return final_target, backend_label
