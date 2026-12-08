"""Plain-text document handler (.txt, .md, .csv, .json, .yaml, .xml, .html, .log, etc.)."""

from __future__ import annotations

from pathlib import Path

from engine.handlers import HandlerResult
from engine.protocol import TaskOptions
from engine.rules import ReplacementEngine

TEXT_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".txt",
        ".md",
        ".markdown",
        ".csv",
        ".tsv",
        ".json",
        ".yaml",
        ".yml",
        ".xml",
        ".html",
        ".htm",
        ".ini",
        ".cfg",
        ".conf",
        ".log",
        ".rst",
        ".tex",
        ".sql",
    }
)

_ENCODING_CANDIDATES = ("utf-8-sig", "utf-8", "gb18030", "utf-16")


def _read_text_with_encoding(file_path: Path) -> tuple[str, str]:
    """Decode text preserving original encoding (supports UTF-8, UTF-8 BOM, GB18030/GBK, UTF-16)."""
    raw = file_path.read_bytes()
    # Preserve explicit UTF-8 BOM if present
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"

    for enc in ("utf-8", "gb18030", "utf-16"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue

    return raw.decode("latin-1"), "latin-1"


def process_text_file(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
) -> HandlerResult:
    result = HandlerResult()
    if not (options.replace_content and engine.has_rules):
        return result

    content, encoding = _read_text_with_encoding(file_path)
    new_content, counts = engine.replace_text(content)
    if counts:
        result.hits.update(counts)
        if not dry_run and new_content != content:
            file_path.write_bytes(new_content.encode(encoding))
            result.modified = True

    return result
