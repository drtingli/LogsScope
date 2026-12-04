"""Column-specific regular-expression highlight rules (Qt-free)."""

from __future__ import annotations

import re

from .theme import clean_colour

MAX_COLUMN_RULES = 50
MAX_SPANS = 300
DEFAULT_FG = "#ffffff"
DEFAULT_BG = "#2563eb"


def sanitize_rules(raw) -> list[dict]:
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw[:MAX_COLUMN_RULES]:
        if not isinstance(item, dict) or not isinstance(item.get("pattern"), str):
            continue
        pattern = item["pattern"]
        if not pattern:
            continue
        rule = {
            "pattern": pattern,
            "case_sensitive": item.get("case_sensitive") is True,
            "fg": clean_colour(item.get("fg"), DEFAULT_FG),
            "bg": clean_colour(item.get("bg"), DEFAULT_BG),
            "enabled": item.get("enabled") is not False,
        }
        try:
            re.compile(pattern)
        except re.error:
            continue
        out.append(rule)
    return out


def validate_pattern(pattern: str) -> str | None:
    try:
        re.compile(pattern)
    except re.error as exc:
        return str(exc)
    return None


def merge_spans(primary: list[tuple], secondary: list[tuple], limit: int = MAX_SPANS) -> list[tuple]:
    """Primary spans win overlaps; both inputs may be sorted independently."""
    out: list[tuple] = []
    for source in (primary, secondary):
        for span in source:
            start, end = int(span[0]), int(span[1])
            if end <= start or any(start < old[1] and end > old[0] for old in out):
                continue
            out.append(span)
            if len(out) >= limit:
                return sorted(out)
    return sorted(out)


class ColumnHighlightEngine:
    def __init__(self, rules=None) -> None:
        self.rules = sanitize_rules(rules)
        self._compiled = []
        for rule in self.rules:
            if not rule["enabled"]:
                continue
            flags = 0 if rule["case_sensitive"] else re.IGNORECASE
            self._compiled.append((rule, re.compile(rule["pattern"], flags)))

    def spans(self, text: str, limit: int = MAX_SPANS) -> list[tuple[int, int, str, str]]:
        out = []
        for rule, rx in self._compiled:
            for match in rx.finditer(text):
                start, end = match.span()
                if end <= start or any(start < old_end and end > old_start
                                       for old_start, old_end, _fg, _bg in out):
                    continue
                out.append((start, end, rule["fg"], rule["bg"]))
                if len(out) >= limit:
                    return sorted(out)
        return sorted(out)
