"""Document format handlers registry and shared result structures."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.protocol import TaskOptions
from engine.rules import ReplacementEngine


@dataclass(slots=True)
class HandlerResult:
    hits: dict[str, int] = field(default_factory=dict)
    modified: bool = False
    metadata_cleared: bool = False
    warnings: list[dict[str, Any]] = field(default_factory=list)

    @property
    def total_hits(self) -> int:
        return sum(self.hits.values())


SUPPORTED_EXTENSIONS = {".docx", ".xlsx", ".pptx", ".pdf"}


def process_document(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
) -> HandlerResult | None:
    """Dispatch a supported document to its format handler."""
    ext = file_path.suffix.lower()
    if ext == ".docx":
        from engine.handlers.docx_handler import process_docx

        return process_docx(file_path, engine, options, dry_run=dry_run)
    if ext == ".xlsx":
        from engine.handlers.xlsx_handler import process_xlsx

        return process_xlsx(file_path, engine, options, dry_run=dry_run)
    if ext == ".pptx":
        from engine.handlers.pptx_handler import process_pptx

        return process_pptx(file_path, engine, options, dry_run=dry_run)
    if ext == ".pdf":
        from engine.handlers.pdf_handler import process_pdf

        return process_pdf(file_path, engine, options, dry_run=dry_run)
    return None
