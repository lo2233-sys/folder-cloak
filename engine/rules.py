"""Text matching and replacement engine with longest-first single-pass matching."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Sequence

from engine.protocol import ReplacementRule


@dataclass(slots=True)
class TextMatch:
    start: int
    end: int
    matched: str
    replacement: str
    rule_find: str


class ReplacementEngine:
    """Applies multi-rule find->replace cleanly without cascading re-replacements."""

    def __init__(self, rules: Sequence[ReplacementRule]) -> None:
        # Sort longest 'find' first so specific phrases win over shorter substrings.
        self.rules: list[ReplacementRule] = sorted(
            [r for r in rules if r.find],
            key=lambda r: len(r.find),
            reverse=True,
        )
        # Pre-compile individual patterns for mixed case-sensitivity support.
        self._compiled: list[tuple[re.Pattern[str], ReplacementRule]] = [
            (
                re.compile(
                    re.escape(r.find),
                    0 if r.case_sensitive else re.IGNORECASE,
                ),
                r,
            )
            for r in self.rules
        ]

    @property
    def has_rules(self) -> bool:
        return bool(self.rules)

    def find_matches(self, text: str) -> list[TextMatch]:
        """Return non-overlapping matches ordered by start index.

        At any position, earlier rules in self.rules (longer finds) take precedence.
        """
        if not text or not self._compiled:
            return []

        candidates: list[tuple[int, int, int, str, ReplacementRule]] = []
        for priority, (pattern, rule) in enumerate(self._compiled):
            for m in pattern.finditer(text):
                candidates.append((m.start(), m.end(), priority, m.group(0), rule))

        if not candidates:
            return []

        # Sort by start ascending, then longest match (end descending), then rule priority.
        candidates.sort(key=lambda item: (item[0], -(item[1] - item[0]), item[2]))

        selected: list[TextMatch] = []
        cursor = 0
        for start, end, _priority, matched, rule in candidates:
            if start < cursor:
                continue
            selected.append(
                TextMatch(
                    start=start,
                    end=end,
                    matched=matched,
                    replacement=rule.replace,
                    rule_find=rule.find,
                )
            )
            cursor = end
        return selected

    def replace_text(self, text: str) -> tuple[str, dict[str, int]]:
        """Replace all non-overlapping matches and return (new_text, hit_counts_by_rule)."""
        matches = self.find_matches(text)
        if not matches:
            return text, {}

        parts: list[str] = []
        counts: dict[str, int] = {}
        last = 0
        for m in matches:
            parts.append(text[last : m.start])
            parts.append(m.replacement)
            counts[m.rule_find] = counts.get(m.rule_find, 0) + 1
            last = m.end
        parts.append(text[last:])
        return "".join(parts), counts

    def replace_name(self, name: str) -> tuple[str, dict[str, int]]:
        """Use a visible full-width star in names on Windows, where * is illegal."""
        replaced, hits = self.replace_text(name)
        if hits and os.name == "nt":
            replaced = replaced.replace("*", "＊")
        return replaced, hits

    def find_reverse_ambiguities(
        self, extra_blocked_replacements: set[str] | None = None
    ) -> tuple[set[str], list[str]]:
        """Detect replacement values that cannot be unambiguously reversed:
        1. Many-to-one (multiple finds map to same replace)
        2. Empty replacement
        3. Chained rules (a rule's replace also appears as another rule's find)
        4. Case-insensitive forward rules (cannot guarantee exact original casing, e.g. ORCHID vs orchid)
        5. Pre-existing replacement collisions recorded during apply (e.g. PUBLIC already existed in doc)
        """
        by_replace: dict[str, list[str]] = {}
        empty_finds: list[str] = []
        all_finds_lower = {r.find.lower() for r in self.rules if r.find}

        for r in self.rules:
            if not r.replace:
                empty_finds.append(r.find)
                continue
            by_replace.setdefault(r.replace, []).append(r.find)

        ambiguous: set[str] = set()
        warnings: list[str] = []

        for rep, finds in by_replace.items():
            unique_finds = list(dict.fromkeys(finds))
            if len(unique_finds) > 1:
                ambiguous.add(rep)
                warnings.append(
                    f"替换词 '{rep}' 对应多个原词 {unique_finds}（多对一映射），无法准确反向还原，已跳过该词的正文还原"
                )

        # Chained replacement detection (A -> B and B -> C)
        for r in self.rules:
            if not r.replace or r.replace in ambiguous:
                continue
            if r.replace.lower() in all_finds_lower and r.replace.lower() != r.find.lower():
                ambiguous.add(r.replace)
                warnings.append(
                    f"检测到链式替换（'{r.find}' → '{r.replace}'，而 '{r.replace}' 也是另一条规则的原词），为防止还原错位，已跳过 '{r.replace}' 的正文还原"
                )

        # Pre-existing replacement or case-variant collision recorded during apply
        # (e.g. 'PUBLIC' already existed in source doc, or 'orchid' matched case-insensitive 'ORCHID')
        if extra_blocked_replacements:
            for rep in sorted(extra_blocked_replacements):
                if rep in by_replace and rep not in ambiguous:
                    ambiguous.add(rep)
                    warnings.append(
                        f"替换词 '{rep}' 在原文档中已存在或匹配了不同大小写变体，反向还原会改错原文内容，已跳过 '{rep}' 的正文还原"
                    )

        if empty_finds:
            warnings.append(
                f"原词 {empty_finds} 被替换为空字符串，无法反向还原正文"
            )
        return ambiguous, warnings

    def build_reverse_engine(
        self,
        skip_ambiguous: bool = True,
        extra_blocked_replacements: set[str] | None = None,
    ) -> "ReplacementEngine":
        """Build a reverse engine (replace -> find) for reversible text restoration."""
        ambiguous, _ = (
            self.find_reverse_ambiguities(extra_blocked_replacements)
            if skip_ambiguous
            else (set(), [])
        )
        reverse_rules: list[ReplacementRule] = []
        seen: set[str] = set()
        for r in self.rules:
            if not r.replace or r.replace in seen or r.replace in ambiguous:
                continue
            seen.add(r.replace)
            reverse_rules.append(
                ReplacementRule(
                    find=r.replace,
                    replace=r.find,
                    case_sensitive=True,
                )
            )
        return ReplacementEngine(reverse_rules)


def merge_counts(target: dict[str, int], delta: dict[str, int]) -> None:
    for key, value in delta.items():
        if value:
            target[key] = target.get(key, 0) + value
