"""Cross-platform build script to package the Python engine into a Tauri v2 Sidecar binary.

Works on both macOS and Windows (used locally and in GitHub Actions).
Outputs:
  src-tauri/binaries/doc-engine-<target-triple>[.exe]
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = PROJECT_ROOT / "engine"
BINARIES_DIR = PROJECT_ROOT / "src-tauri" / "binaries"
PYINSTALLER_WORK_DIR = PROJECT_ROOT / "build" / "pyinstaller"


def detect_target_triple() -> str:
    """Detect Rust host target triple via rustc, with safe OS/arch fallback."""
    env_triple = os.environ.get("TAURI_ENV_TARGET_TRIPLE") or os.environ.get(
        "TARGET_TRIPLE"
    )
    if env_triple:
        return env_triple.strip()

    try:
        out = subprocess.check_output(
            ["rustc", "--print", "host-tuple"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            return out
    except Exception:
        pass

    try:
        out = subprocess.check_output(
            ["rustc", "-vV"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for line in out.splitlines():
            if line.startswith("host:"):
                return line.split(":", 1)[1].strip()
    except Exception:
        pass

    system = platform.system().lower()
    machine = platform.machine().lower()
    if system == "darwin":
        arch = "aarch64" if machine in {"arm64", "aarch64"} else "x86_64"
        return f"{arch}-apple-darwin"
    if system == "windows":
        arch = "aarch64" if machine in {"arm64", "aarch64"} else "x86_64"
        return f"{arch}-pc-windows-msvc"
    arch = "aarch64" if machine in {"arm64", "aarch64"} else "x86_64"
    return f"{arch}-unknown-linux-gnu"


def clean_stale_tauri_sidecar_cache() -> None:
    """Remove stale cached doc-engine binaries in src-tauri/target/{debug,release}."""
    target_root = PROJECT_ROOT / "src-tauri" / "target"
    if not target_root.exists():
        return
    for profile in ("debug", "release"):
        profile_dir = target_root / profile
        if not profile_dir.exists():
            continue
        for item in profile_dir.glob("doc-engine*"):
            if item.is_file():
                item.unlink(missing_ok=True)
                print(f"[clean] Removed stale cache: {item}")


def main() -> int:
    triple = detect_target_triple()
    ext = ".exe" if "windows" in triple else ""
    binary_name = f"doc-engine-{triple}"
    final_binary = BINARIES_DIR / f"{binary_name}{ext}"

    BINARIES_DIR.mkdir(parents=True, exist_ok=True)
    PYINSTALLER_WORK_DIR.mkdir(parents=True, exist_ok=True)

    entry_script = ENGINE_DIR / "sidecar_entry.py"
    dist_dir = PYINSTALLER_WORK_DIR / "dist"
    work_dir = PYINSTALLER_WORK_DIR / "work"
    spec_dir = PYINSTALLER_WORK_DIR / "spec"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--clean",
        "--noconfirm",
        "--name",
        binary_name,
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(spec_dir),
        "--paths",
        str(PROJECT_ROOT),
        # Ensure dynamic handler imports & XML/Office templates are bundled cleanly
        "--hidden-import",
        "engine.handlers.docx_handler",
        "--hidden-import",
        "engine.handlers.xlsx_handler",
        "--hidden-import",
        "engine.handlers.pptx_handler",
        "--hidden-import",
        "engine.handlers.pdf_handler",
        "--hidden-import",
        "engine.handlers.text_handler",
        "--hidden-import",
        "engine.handlers.legacy_converter",
        "--hidden-import",
        "engine.handlers.image_handler",
        "--hidden-import",
        "engine.privacy_detector",
        "--hidden-import",
        "engine.table_profiler",
        "--hidden-import",
        "lxml._elementpath",
        "--hidden-import",
        "xlrd",
        "--collect-data",
        "docx",
        "--collect-data",
        "pptx",
        str(entry_script),
    ]

    print(f"[build_sidecar] Target triple: {triple}")
    print(f"[build_sidecar] Running: {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=True)

    built_artifact = dist_dir / f"{binary_name}{ext}"
    if not built_artifact.exists():
        raise FileNotFoundError(f"PyInstaller output not found: {built_artifact}")

    shutil.copy2(built_artifact, final_binary)
    if ext == "":
        final_binary.chmod(0o755)

    clean_stale_tauri_sidecar_cache()

    # Smoke test the compiled standalone binary
    print(f"[build_sidecar] Smoke-testing {final_binary} --help ...")
    smoke = subprocess.run(
        [str(final_binary), "--help"],
        capture_output=True,
        text=True,
    )
    if smoke.returncode != 0:
        if "semctl: Operation not permitted" in smoke.stderr:
            print(
                "[build_sidecar] Warning: skipped smoke test inside restricted sandbox "
                "(SysV semctl blocked); run in a regular terminal to verify."
            )
        else:
            sys.stderr.write(smoke.stderr)
            raise subprocess.CalledProcessError(
                smoke.returncode, [str(final_binary), "--help"]
            )

    size_mb = final_binary.stat().st_size / (1024 * 1024)
    print(f"[build_sidecar] Success! Sidecar ready: {final_binary} ({size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
