"""Document format handlers registry and shared result structures."""

from __future__ import annotations

import zipfile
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
    converted_path: Path | None = None

    @property
    def total_hits(self) -> int:
        return sum(self.hits.values())


from engine.handlers.image_handler import IMAGE_EXTENSIONS  # noqa: E402
from engine.handlers.legacy_converter import (  # noqa: E402
    LEGACY_OFFICE_MAP,
    convert_legacy_office_file,
    has_converter_for,
)
from engine.handlers.text_handler import TEXT_EXTENSIONS  # noqa: E402


MODERN_OFFICE_EXTENSIONS: frozenset[str] = frozenset(
    {".docx", ".xlsx", ".xlsm", ".pptx"}
)
LEGACY_OFFICE_EXTENSIONS: frozenset[str] = frozenset(LEGACY_OFFICE_MAP.keys())
SUPPORTED_EXTENSIONS: frozenset[str] = (
    MODERN_OFFICE_EXTENSIONS
    | {".pdf"}
    | TEXT_EXTENSIONS
    | LEGACY_OFFICE_EXTENSIONS
    | IMAGE_EXTENSIONS
)
REVERSIBLE_CONTENT_EXTENSIONS: frozenset[str] = (
    MODERN_OFFICE_EXTENSIONS | TEXT_EXTENSIONS
)


def _embedded_review(path: Path) -> list[dict[str, Any]]:
    """Report embedded content not covered by the Office text handlers."""
    with zipfile.ZipFile(path) as package:
        names = package.namelist()
    objects = sum(name.startswith(("word/embeddings/", "xl/embeddings/")) for name in names)
    images = sum("/media/" in name and not name.endswith("/") for name in names)
    if objects or images:
        return [{
            "code": "office_embedded_review",
            "message": "文档含内嵌图片或对象，正文替换不覆盖其中内容，请单独核对",
            "images": images, "objects": objects,
        }]
    return []


def process_document(
    file_path: Path,
    engine: ReplacementEngine,
    options: TaskOptions,
    dry_run: bool = False,
) -> HandlerResult | None:
    """Dispatch a supported document to its format handler."""
    ext = file_path.suffix.lower()

    if ext in MODERN_OFFICE_EXTENSIONS:
        warnings = _embedded_review(file_path) if options.replace_content else []
        if ext == ".docx":
            from engine.handlers.docx_handler import process_docx as handler
        elif ext == ".pptx":
            from engine.handlers.pptx_handler import process_pptx as handler
        else:
            from engine.handlers.xlsx_handler import process_xlsx as handler

        result = handler(file_path, engine, options, dry_run=dry_run)
        result.warnings.extend(warnings)
        return result

    if ext == ".pdf":
        from engine.handlers.pdf_handler import process_pdf

        return process_pdf(file_path, engine, options, dry_run=dry_run)

    if ext in TEXT_EXTENSIONS:
        from engine.handlers.text_handler import process_text_file

        return process_text_file(file_path, engine, options, dry_run=dry_run)

    if ext in IMAGE_EXTENSIONS:
        from engine.handlers.image_handler import process_image

        return process_image(file_path, engine, options, dry_run=dry_run)

    if ext in LEGACY_OFFICE_EXTENSIONS:
        target_ext = LEGACY_OFFICE_MAP[ext]
        if dry_run:
            available, backend = has_converter_for(ext)
            res = HandlerResult()
            if available:
                res.warnings.append(
                    {
                        "code": "legacy_office_will_convert",
                        "message": (
                            f"检测到旧版 {ext} 文档：执行脱敏时将通过 {backend} "
                            f"自动转为 {target_ext} 后处理正文与元数据"
                        ),
                    }
                )
            else:
                res.warnings.append(
                    {
                        "code": "legacy_office_converter_missing",
                        "message": (
                            f"检测到旧版 {ext} 文档，但本机未检测到 LibreOffice 或 Office 转换环境，"
                            f"将仅处理文件名；安装 LibreOffice 后可自动转 {target_ext} 处理正文"
                        ),
                    }
                )
            return res

        # Apply mode (operating safely on copied file inside output_dir)
        converted_path, backend = convert_legacy_office_file(file_path)
        if converted_path is None:
            res = HandlerResult()
            res.warnings.append(
                {
                    "code": "legacy_office_converter_missing",
                    "message": (
                        f"无法自动转换旧版 {ext} 文档（未检测到可用的 LibreOffice / Office 转换器），"
                        "已跳过正文处理，建议安装 LibreOffice 或手动另存为新版格式"
                    ),
                }
            )
            return res

        # Remove the unmasked legacy copy inside output_dir only after verified conversion
        if file_path.exists() and file_path != converted_path:
            file_path.unlink(missing_ok=True)

        inner_res = process_document(converted_path, engine, options, dry_run=False)
        if inner_res is None:
            inner_res = HandlerResult()
        inner_res.modified = True
        inner_res.converted_path = converted_path
        renamed_note = (
            f"（因存在同名 {target_ext}，已安全另存为 {converted_path.name}）"
            if converted_path.name != file_path.with_suffix(target_ext).name
            else ""
        )
        inner_res.warnings.insert(
            0,
            {
                "code": "legacy_office_converted",
                "message": (
                    f"已通过 {backend} 自动将旧版 {ext} 转为 {target_ext}{renamed_note} 并完成正文脱敏"
                ),
            },
        )
        return inner_res

    return None
