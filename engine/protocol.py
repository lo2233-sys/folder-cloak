"""JSON Lines communication protocol and task configuration models."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def ensure_utf8_stdio() -> None:
    """Force UTF-8 stdout/stderr to prevent CJK garbling on Windows/macOS."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def emit_event(event_type: str, **payload: Any) -> None:
    """Emit a single JSON Lines event to stdout with immediate flush."""
    record: dict[str, Any] = {"type": event_type, **payload}
    sys.stdout.write(json.dumps(record, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def emit_progress(
    stage: str,
    current: int,
    total: int,
    path: str = "",
    message: str = "",
) -> None:
    emit_event(
        "progress",
        stage=stage,
        current=current,
        total=total,
        percent=round((current / total) * 100, 1) if total > 0 else 100.0,
        path=path,
        message=message,
    )


def emit_warning(code: str, message: str, path: str = "", **extra: Any) -> None:
    emit_event("warning", code=code, message=message, path=path, **extra)


def emit_result(command: str, data: dict[str, Any]) -> None:
    emit_event("result", command=command, data=data)


def emit_error(code: str, message: str, detail: str = "") -> None:
    payload: dict[str, Any] = {"code": code, "message": message}
    if detail:
        payload["detail"] = detail
    emit_event("error", **payload)


@dataclass(slots=True)
class ReplacementRule:
    find: str
    replace: str
    case_sensitive: bool = False


@dataclass(slots=True)
class TaskOptions:
    rename_files: bool = True
    rename_dirs: bool = True
    replace_content: bool = True
    clear_metadata: bool = True
    case_sensitive: bool = False
    anonymous_mode: bool = False
    anonymous_file_prefix: str = "File_"
    anonymous_dir_prefix: str = "Dir_"
    scanned_pdf_min_chars: int = 20
    pdf_redact_fallback: str = "***"
    auto_detect: bool = False
    auto_detect_types: list[str] = field(
        default_factory=lambda: [
            "id_number",
            "phone",
            "bank_card",
            "email",
            "person",
            "org",
            "address",
            "other",
        ]
    )
    whitelist: list[str] = field(default_factory=list)


def default_output(source: Path, name: str, suffix: str = "_masked") -> Path:
    if not suffix or "/" in suffix or "\\" in suffix or "\0" in suffix:
        raise ValueError("副本后缀不能包含路径分隔符。")
    base = f"{name}{suffix}"
    candidate = source.parent / base
    number = 2
    while candidate.exists() or (source.parent / f"{candidate.name}_cloak_map.json").exists():
        candidate = source.parent / f"{base}_{number}"
        number += 1
    return candidate


@dataclass(slots=True)
class TaskConfig:
    source_dir: Path
    output_dir: Path
    rules: list[ReplacementRule] = field(default_factory=list)
    options: TaskOptions = field(default_factory=TaskOptions)
    exclude_paths: set[str] = field(default_factory=set)
    table_column_strategies: list[dict[str, Any]] = field(default_factory=list)
    source_revision: str | None = None
    automatic_suffix: str | None = None

    @classmethod
    def from_file(cls, config_path: Path) -> "TaskConfig":
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        return cls.from_dict(raw)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "TaskConfig":
        source_str = raw.get("source_dir")
        if not source_str:
            raise ValueError("Missing required field 'source_dir' in task config.")
        selected = Path(source_str).expanduser()
        if selected.is_symlink() and selected.is_file():
            raise ValueError("请选择原始文件，不能通过符号链接处理单个文件。")
        source_dir = selected.resolve()

        output_str = raw.get("output_dir")
        if output_str:
            output_dir = Path(output_str).expanduser().resolve()
        else:
            output_dir = default_output(
                source_dir, "File" if source_dir.is_file() else source_dir.name,
                str(raw.get("output_suffix") or "_masked"),
            )

        opts_raw = raw.get("options", {}) or {}
        anonymous_mode = bool(
            opts_raw.get("anonymous_mode", raw.get("anonymous_mode", False))
        )
        default_case_sensitive = bool(
            opts_raw.get("case_sensitive", raw.get("case_sensitive", False))
        )

        auto_types_raw = opts_raw.get("auto_detect_types")
        auto_detect_types = (
            [str(t) for t in auto_types_raw]
            if isinstance(auto_types_raw, list)
            else [
                "id_number",
                "phone",
                "bank_card",
                "email",
                "person",
                "org",
                "address",
                "other",
            ]
        )
        whitelist_raw = opts_raw.get("whitelist") or raw.get("whitelist") or []
        whitelist = [str(w).strip() for w in whitelist_raw if str(w).strip()]

        options = TaskOptions(
            rename_files=bool(opts_raw.get("rename_files", True)),
            rename_dirs=bool(opts_raw.get("rename_dirs", True)),
            replace_content=bool(opts_raw.get("replace_content", True)),
            clear_metadata=bool(opts_raw.get("clear_metadata", True)),
            case_sensitive=default_case_sensitive,
            anonymous_mode=anonymous_mode,
            anonymous_file_prefix=str(opts_raw.get("anonymous_file_prefix", "File_")),
            anonymous_dir_prefix=str(opts_raw.get("anonymous_dir_prefix", "Dir_")),
            scanned_pdf_min_chars=int(opts_raw.get("scanned_pdf_min_chars", 20)),
            pdf_redact_fallback=str(opts_raw.get("pdf_redact_fallback", "***")),
            auto_detect=bool(opts_raw.get("auto_detect", False)),
            auto_detect_types=auto_detect_types,
            whitelist=whitelist,
        )

        rules: list[ReplacementRule] = []
        for item in raw.get("rules", []) or []:
            find_text = str(item.get("find", ""))
            if not find_text:
                continue
            replace_text = str(item.get("replace", ""))
            rule_cs = item.get("case_sensitive")
            rules.append(
                ReplacementRule(
                    find=find_text,
                    replace=replace_text,
                    case_sensitive=(
                        default_case_sensitive if rule_cs is None else bool(rule_cs)
                    ),
                )
            )

        exclude_raw = raw.get("exclude_paths") or opts_raw.get("exclude_paths") or []
        exclude_paths = {
            Path(p).as_posix().lstrip("./") for p in exclude_raw if str(p).strip()
        }

        table_column_strategies = list(raw.get("table_column_strategies", []) or [])

        return cls(
            source_dir=source_dir,
            output_dir=output_dir,
            rules=rules,
            options=options,
            exclude_paths=exclude_paths,
            table_column_strategies=table_column_strategies,
            source_revision=raw.get("source_revision"),
            automatic_suffix=None if output_str else str(raw.get("output_suffix") or "_masked"),
        )

    def to_serializable_rules(self) -> list[dict[str, Any]]:
        return [
            {
                "find": r.find,
                "replace": r.replace,
                "case_sensitive": r.case_sensitive,
            }
            for r in self.rules
        ]
