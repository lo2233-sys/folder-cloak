<div align="center">
  <img src="docs/app-icon.png" alt="Folder Cloak Logo" width="112" height="112" />
  <h1>Folder Cloak</h1>
  <p><strong>Find sensitive data on your device, review matches and redact a copy.</strong></p>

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

Drop a file or folder into **Folder Cloak**. Review the detected terms, edit replacements and create a local copy. Selecting one PDF leaves its neighbouring files out of the scan and the copy.

Review original PDF pages on the right. Step through every occurrence of a term, including filenames, folders and spreadsheet cells. A change in the left list applies to all participating files. Check embedded objects and archives separately.

## Why Is It Safe?

- **100% Offline**: Everything runs locally on your Mac or Windows PC. Nothing is ever uploaded.
- **Originals Are Never Touched**: Folder Cloak always copies your folder to a new output directory (`<folder>_masked`) before making any changes.
- Uncertain suggestions and site names require your choice. Unchecked files are copied unchanged. Keep the separate `*_cloak_map.json` private. It cannot undo erased PDF or image content.
- **One-Click Restore**: Every run saves a `*_cloak_map.json` mapping file. Drop it into the **Restore** tab anytime to bring back original folder names, file names, and reversible Office/text contents.

## Supported Files

- **All Folder & File Names**: Works on every file extension, plus an optional **Anonymous Mode** (`File_001`, `Dir_001`).
- **Word (`.docx`)**: Replaces text in paragraphs, nested tables, headers, footers, and textboxes while **preserving bold, italic, and font styling**.
- **Excel (`.xlsx` / `.xlsm`)**: Replaces text cells and sheet names, **protects `=` formulas from breaking**, and keeps VBA macros intact in `.xlsm`.
- **PowerPoint (`.pptx`)**: Handles textboxes, tables, grouped shapes, and **speaker notes**.
- **PDF** Reads text, editable text fields and scanned images, including images on pages that also contain text. Matching text and image pixels are removed. Verify each flagged page and embedded attachment before sharing.
- **Plain Text**: `.txt`, `.md`, `.csv`, `.json`, `.yaml`, `.xml`, `.html`, `.log`, etc., preserving original encodings (UTF-8 / GBK / UTF-16).
- **Legacy Office & WPS (`.doc` / `.xls` / `.ppt` / `.wps` / `.et` / `.dps`)**: Automatically converts copied legacy files to modern formats before redacting (uses LibreOffice, macOS built-in `textutil` for `.doc`, or Windows Microsoft Office / WPS Office COM).

## Quick Start in 3 Steps

1. **Download**: Grab the installer from **[Releases](../../releases)** (`.dmg` for macOS, `.exe` / `.msi` for Windows).
2. Choose a file or folder and select the categories to detect. You can also add manual rules.
3. Click **Scan and review**, check the source page and replacement, then click **Create redacted copy**.

---

<details>
<summary><strong>For Developers (Build from Source)</strong></summary>

```bash
# Python engine setup & tests
python3.12 -m venv engine/.venv
engine/.venv/bin/pip install -r engine/requirements.txt
engine/.venv/bin/pytest -v engine/tests/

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
