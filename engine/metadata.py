"""Metadata cleanup helpers for Office (.docx/.xlsx/.pptx) and PDF documents."""

from __future__ import annotations

from typing import Any


def clear_docx_metadata(doc: Any) -> bool:
    """Clear core metadata properties on a python-docx Document."""
    props = doc.core_properties
    changed = False
    for attr in (
        "author",
        "last_modified_by",
        "comments",
        "keywords",
        "subject",
        "title",
        "category",
        "content_status",
        "identifier",
        "version",
    ):
        if getattr(props, attr, None):
            setattr(props, attr, "")
            changed = True
    return changed


def clear_xlsx_metadata(wb: Any) -> bool:
    """Clear core & custom metadata properties on an openpyxl Workbook."""
    props = wb.properties
    changed = False
    for attr in (
        "creator",
        "lastModifiedBy",
        "title",
        "subject",
        "description",
        "keywords",
        "category",
        "company",
        "manager",
        "contentStatus",
    ):
        if getattr(props, attr, None):
            setattr(props, attr, "")
            changed = True

    # Also clear custom document properties (docProps/custom.xml, e.g. Company=SECRET)
    custom_props = getattr(wb, "custom_doc_props", None)
    if custom_props is not None:
        prop_list = getattr(custom_props, "props", None)
        if prop_list:
            prop_list.clear()
            changed = True
    return changed


def clear_pptx_metadata(prs: Any) -> bool:
    """Clear core metadata properties on a python-pptx Presentation."""
    props = prs.core_properties
    changed = False
    for attr in (
        "author",
        "last_modified_by",
        "comments",
        "keywords",
        "subject",
        "title",
        "category",
        "content_status",
        "identifier",
        "version",
    ):
        if getattr(props, attr, None):
            setattr(props, attr, "")
            changed = True
    return changed


def clear_pdf_metadata(doc: Any) -> bool:
    """Clear standard Info dictionary and XMP XML metadata on a PyMuPDF Document."""
    existing = doc.metadata or {}
    had_info = any(v for k, v in existing.items() if k not in {"format", "encryption"})
    doc.set_metadata(
        {
            "author": "",
            "creator": "",
            "producer": "",
            "title": "",
            "subject": "",
            "keywords": "",
        }
    )
    had_xmp = False
    try:
        if doc.get_xml_metadata():
            doc.del_xml_metadata()
            had_xmp = True
    except Exception:
        pass
    return had_info or had_xmp
