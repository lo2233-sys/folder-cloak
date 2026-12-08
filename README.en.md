<div align="center">
  <img src="docs/app-icon.png" alt="Folder Cloak Logo" width="112" height="112" />
  <h1>Folder Cloak</h1>
  <p><strong>One-click offline redaction for folders and documents — never overwrites originals, 100% local, and reversible.</strong></p>

  <p>
    <a href="./README.md">简体中文</a> ·
    <strong>English</strong> ·
    <a href="./README.ja.md">日本語</a> ·
    <a href="./README.ko.md">한국어</a> ·
    <a href="./README.es.md">Español</a> ·
    <a href="./README.fr.md">Français</a>
  </p>
</div>

---

## What Does It Do?

Need to share contracts, spreadsheets, or project folders with an **AI assistant**, an **external partner**, or a **client** — without leaking company names, personal names, or secret project codes?

Instead of manually opening dozens of files and renaming nested folders by hand, just drop the folder into **Folder Cloak**, enter the words you want to hide (e.g. `Acme Corp → Company A`), and click start. In seconds, it masks **folder names, file names, document contents, and hidden author metadata** all at once.

## Why Is It Safe?

- **100% Offline**: Everything runs locally on your Mac or Windows PC. Nothing is ever uploaded.
- **Originals Are Never Touched**: Folder Cloak always copies your folder to a new output directory (`<folder>_masked`) before making any changes.
- **Preview Before Applying (Dry-Run)**: Review every matched file, formula warning, and suspected scanned PDF page first, and uncheck any false positives before running.
- **One-Click Restore**: Every run saves a `cloak_map.json` mapping file. Drop it into the **Restore** tab anytime to bring back original folder names, file names, and reversible Office/text contents.

## Supported Files

- **All Folder & File Names**: Works on every file extension, plus an optional **Anonymous Mode** (`File_001`, `Dir_001`).
- **Word (`.docx`)**: Replaces text in paragraphs, nested tables, headers, footers, and textboxes while **preserving bold, italic, and font styling**.
- **Excel (`.xlsx` / `.xlsm`)**: Replaces text cells and sheet names, **protects `=` formulas from breaking**, and keeps VBA macros intact in `.xlsm`.
- **PowerPoint (`.pptx`)**: Handles textboxes, tables, grouped shapes, and **speaker notes**.
- **PDF (`.pdf`)**: Performs **true physical redaction** (permanently erases underlying text so it cannot be copied or searched) and flags image-only scanned pages for manual review.
- **Plain Text**: `.txt`, `.md`, `.csv`, `.json`, `.yaml`, `.xml`, `.html`, `.log`, etc., preserving original encodings (UTF-8 / GBK / UTF-16).
- **Legacy Office & WPS (`.doc` / `.xls` / `.ppt` / `.wps` / `.et` / `.dps`)**: Automatically converts copied legacy files to modern formats before redacting (uses LibreOffice, macOS built-in `textutil` for `.doc`, or Windows Microsoft Office / WPS Office COM).

## Quick Start in 3 Steps

1. **Download**: Grab the installer from **[Releases](../../releases)** (`.dmg` for macOS, `.exe` / `.msi` for Windows).
2. **Drop Folder & Add Rules**: Drag your folder into the app and enter your find → replace rules (or import a CSV/JSON word list).
3. **Preview & Redact**: Click **Dry-Run Preview** to check hits, then click **Copy & Redact**. Use the **Restore** tab with `cloak_map.json` whenever you want to restore names and reversible documents.

---

<details>
<summary><strong>For Developers (Build from Source)</strong></summary>

```bash
# Python engine setup & tests
python3.12 -m venv engine/.venv
engine/.venv/bin/pip install -r engine/requirements.txt
engine/.venv/bin/pytest -v engine/tests/test_end_to_end.py

# Run Tauri v2 desktop app in dev mode
npm install
npm run tauri dev

# Build standalone installer
engine/.venv/bin/pip install pyinstaller
npm run build:app
```

</details>

## License

[MIT License](./LICENSE)
