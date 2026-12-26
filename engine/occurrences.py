"""Index actual occurrences once terms are known, including earlier files and path components."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from engine.contacts import contact_key
from engine.privacy_detector import DetectedEntity, PrivacyDetector, extract_rare_term_candidates
from engine.protocol import ReplacementRule
from engine.rules import ReplacementEngine


@dataclass(slots=True)
class Source:
    text: str
    path: str
    kind: str
    page: int | None = None
    sheet: str | None = None
    cell: str | None = None

    def location(self, start: int, end: int) -> dict[str, Any]:
        location = {
            "path": self.path,
            "source": self.kind,
            "page": self.page,
            "match": self.text[start:end],
            "offset": start,
        }
        if self.sheet:
            location.update(sheet=self.sheet, cell=self.cell)
        if self.kind not in {"name", "directory", "root"}:
            location.update(
                before=self.text[max(0, start - 65) : start], after=self.text[end : end + 65]
            )
        return location


class Occurrences:
    def __init__(self, detector: PrivacyDetector | None, manual: list[ReplacementRule]):
        self.detector = detector
        self.manual = manual
        self.sources: list[Source] = []
        self.items: dict[tuple[str, str], dict[str, Any]] = {}
        self.corpus: list[tuple[str, str, bool]] = []
        self.observed: set[tuple[str, str]] = set()

    def _add(self, ent: DetectedEntity) -> None:
        value = ent.value
        identity = contact_key(value) if ent.entity_type in {"phone", "person"} else value
        item = self.items.setdefault(
            (ent.entity_type, identity),
            {
                "entity_type": ent.entity_type,
                "value": value,
                "suggested_mask": ent.suggested_mask,
                "country": ent.country,
                "review_only": ent.review_only,
                "variants": [],
                "locations": [],
            },
        )
        item["review_only"] &= ent.review_only
        if value not in item["variants"]:
            item["variants"].append(value)

    def observe(
        self,
        text: str,
        path: str,
        page: int | None = None,
        kind: str = "text",
        *,
        discover: bool = True,
        index: bool = True,
        sheet: str = "",
        cell: str = "",
    ) -> None:
        if not text or not (self.detector or self.manual):
            return
        if index:
            self.sources.append(Source(text, path, kind, page, sheet, cell))
        if not discover or not self.detector:
            return
        is_name = kind in {"name", "directory", "root"}
        if "other" in self.detector.enabled_types:
            self.corpus.append((text, path, is_name))
        # Repeated rows are common in workbooks. Discover once, then count
        # every physical occurrence in resolve(), including the duplicates.
        if (text, kind) in self.observed:
            return
        self.observed.add((text, kind))
        for ent in self.detector.extract(
            text, ocr=kind == "ocr", standalone=not is_name and kind != "excel"
        ):
            self._add(ent)

    def resolve(self) -> tuple[list[dict[str, Any]], dict[str, int]]:
        if self.corpus and self.detector:
            existing = {v for item in self.items.values() for v in item["variants"]}
            for candidate in extract_rare_term_candidates(
                self.corpus, existing, self.detector.whitelist
            ):
                self._add(
                    DetectedEntity(
                        "other",
                        candidate["value"],
                        candidate["suggested_mask"],
                        candidate["country"],
                        True,
                    )
                )
        terms: dict[str, dict[str, Any]] = {}
        rules = list(self.manual)
        for (kind, identity), item in self.items.items():
            for value in item["variants"]:
                terms.setdefault(value, item)
            # A PDF may split the first occurrence into individual glyphs while
            # the same name appears unspaced elsewhere, including in the path.
            if kind == "person" and re.fullmatch(r"[\u3400-\u9fff]{2,4}", identity):
                terms.setdefault(identity, item)
        for index, rule in enumerate(self.manual):
            item = terms.get(rule.find)
            if item is None:
                item = {
                    "entity_type": "other",
                    "value": rule.find,
                    "suggested_mask": rule.replace,
                    "country": "global",
                    "variants": [rule.find],
                    "locations": [],
                    "review_only": False,
                }
                self.items[("manual", str(index))] = item
                terms[rule.find] = item
            if "manual_index" not in item:
                item.update(manual_index=index, suggested_mask=rule.replace, review_only=False)
        manual_values = {rule.find for rule in self.manual}
        rules.extend(ReplacementRule(value, "") for value in terms if value not in manual_values)
        if not rules:
            return [], {}
        matcher = ReplacementEngine(rules)
        match_short = lru_cache(maxsize=8192)(matcher.find_matches)
        for chunk in self.sources:
            matches = (
                match_short(chunk.text) if len(chunk.text) < 256 else matcher.find_matches(chunk.text)
            )
            for match in matches:
                item = terms[match.rule_find]
                item["locations"].append(chunk.location(match.start, match.end))
                if match.rule_find not in item["variants"]:
                    item["variants"].append(match.rule_find)
        output = []
        per_path: dict[str, int] = {}
        for item in self.items.values():
            hits = item["locations"]
            if not hits:
                continue
            paths = {loc["path"] for loc in hits}
            for path in paths:
                per_path[path] = per_path.get(path, 0) + 1
            item.update(
                count=len(hits),
                file_count=len(
                    {loc["path"] for loc in hits if loc["source"] not in {"directory", "root"}}
                ),
                path_count=len(paths),
            )
            if len(item["variants"]) < 2:
                del item["variants"]
            output.append(item)
        output.sort(key=lambda i: (i["review_only"], i["entity_type"], -i["count"], i["value"]))
        return output, per_path
