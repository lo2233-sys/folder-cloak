"""Install and exercise both release packages on a disposable Windows Actions runner."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

import pymupdf

from engine.tests.test_review_flow import make_sample_folder
from scripts.verify_installed import fingerprint, matches_windows_build, verify

RELEASE = Path("src-tauri/target/release").resolve()


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def run_installer(command: list[str] | str) -> None:
    completed = subprocess.run(command, timeout=240)
    if completed.returncode not in (0, 3010):
        raise RuntimeError(f"Installer failed with exit code {completed.returncode}")


def find_program(expected: Path, kind: str) -> Path:
    built = (RELEASE / "folder-cloak.exe").read_bytes()
    roots = [
        expected,
        Path(os.environ["LOCALAPPDATA"]) / "Folder Cloak",
        Path(os.environ["ProgramFiles"]) / "Folder Cloak",
    ]
    for root in roots:
        if not root.is_dir():
            continue
        for engine in root.rglob("doc-engine.exe"):
            if digest(engine) != digest(RELEASE / "doc-engine.exe"):
                continue
            for desktop in engine.parent.glob("*.exe"):
                if desktop != engine and matches_windows_build(built, desktop.read_bytes(), kind):
                    return desktop
    print("Build files:", [p.name for p in RELEASE.glob("*.exe")])
    print("Installed files:", [str(p) for root in roots if root.is_dir() for p in root.rglob("*.exe")])
    raise RuntimeError(f"Could not find both installed executables from the current build in {roots}")


def exercise_desktop(program: Path, work: Path) -> None:
    # Automate only the actual installed window, without a debugging listener.
    src = make_sample_folder(work)
    pdf = next(src.rglob("*.pdf"))
    baseline = fingerprint(src)
    env = os.environ.copy()
    env.pop("FOLDER_CLOAK_DEV_PYTHON", None)
    env["WEBVIEW2_USER_DATA_FOLDER"] = str(work / "webview")
    env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = "--force-renderer-accessibility"
    app = subprocess.Popen([str(program)], cwd=work, env=env)
    try:
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-File",
                str(Path(__file__).with_name("verify_windows_ui.ps1").resolve()),
                "-AppProcess",
                str(app.pid),
                "-Document",
                str(pdf),
            ],
            check=True,
            timeout=220,
        )
        with pymupdf.open(pdf.parent / "File_masked" / pdf.name) as output:
            text = output[0].get_text()
            assert "联系人甲" in text and "周小雨" not in text
            assert "郑文博" in text and "13800138000" not in text
        assert all((src / p).is_file() and digest(src / p) == h.hex() for p, h in baseline.items())
        print("Verified desktop output, unchecked name and untouched originals", flush=True)
    finally:
        if app.poll() is None:
            app.terminate()
            app.wait(timeout=15)


def main() -> None:
    if sys.platform != "win32" or os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Installer test requires a disposable Windows Actions runner")
    version = json.loads(Path("package.json").read_text(encoding="utf-8"))["version"]
    (msi,) = (RELEASE / "bundle/msi").glob(f"*_{version}_x64*.msi")
    (setup,) = (RELEASE / "bundle/nsis").glob(f"*_{version}_x64-setup.exe")
    temp = Path(tempfile.mkdtemp(prefix="fc-install-", dir=os.environ["RUNNER_TEMP"])).resolve()
    errors = []
    for package in (msi, setup):
        work = temp / package.suffix[1:]
        work.mkdir()
        destination = work / "installed"
        print(f"Installing {package.name} SHA256={digest(package)}", flush=True)
        if package == msi:
            run_installer(
                ["msiexec.exe", "/i", str(package), "/qn", "/norestart", f"INSTALLDIR={destination}"]
            )
        else:
            # NSIS requires /D= to be the final, unquoted argument.
            run_installer(f'"{package}" /S /D={destination}')
        try:
            desktop = find_program(destination, package.suffix[1:])
            print(f"Verified installed binaries for {package.name}", flush=True)
            verify(desktop.with_name("doc-engine.exe"), work / "engine-test")
            exercise_desktop(desktop, work / "desktop-test")
        except Exception as exc:
            exc.add_note(f"Installed package: {package.name}")
            errors.append(exc)
        finally:
            if package == msi:
                run_installer(["msiexec.exe", "/x", str(msi), "/qn", "/norestart"])

    if errors:
        raise ExceptionGroup("Windows installation checks failed", errors)


if __name__ == "__main__":
    main()
