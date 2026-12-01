"""Deterministic rule-based sentence splitter for clinic letters.

Contract (property-tested): spans are ordered and non-overlapping; ``span.text`` equals
``text[span.start:span.end]``; every non-whitespace character belongs to exactly one span.
Every newline is a sentence boundary (letters are short, line-oriented documents; headers and
list items are accounted for as their own sentences). Hard-wrapped prose would be split at the
wrap; that limitation is documented, and coverage still holds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TERMINATOR = re.compile(r"[.!?]+[\"'\u201d\u2019)\]]*(?=\s)")
_LINE = re.compile(r"[^\n]+")
_OPENERS = frozenset("\"'\u201c\u2018([")
_BINDING_ABBREVIATIONS = frozenset(
    {
        "dr", "mr", "mrs", "ms", "prof", "st", "vs", "e.g", "i.e", "approx", "ca", "fig", "cf",
        "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
    }
)  # fmt: skip


@dataclass(frozen=True)
class Span:
    """A sentence: character offsets into the source text and the exact slice."""

    start: int
    end: int
    text: str


def _previous_token(line: str, upto: int) -> str:
    parts = line[:upto].rsplit(None, 1)
    token = parts[-1] if parts else ""
    return token.strip("()[]\"'\u201c\u201d\u2018\u2019").lower()


def _is_boundary(line: str, match: re.Match[str], segment_start: int) -> bool:
    rest = line[match.end() :].lstrip()
    if not rest:
        return False  # end of line is handled by the line itself
    nxt = rest[0]
    if not (nxt.isupper() or nxt.isdigit() or nxt in _OPENERS):
        return False
    if match.group().startswith("."):
        token = _previous_token(line, match.start())
        if token in _BINDING_ABBREVIATIONS:
            return False
        if len(token) == 1 and token.isalpha() and line[match.start() - 1].isupper():
            return False  # an initial such as "J."
        segment = line[segment_start : match.start()].strip()
        if segment.isdigit() and len(segment) <= 2:
            return False  # a list marker such as "1."
    return True


def _emit(spans: list[Span], text: str, start: int, end: int) -> None:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if end > start:
        spans.append(Span(start, end, text[start:end]))


def split_sentences(text: str) -> list[Span]:
    """Split ``text`` into ordered sentence spans (see module docstring for the contract)."""
    spans: list[Span] = []
    for line_match in _LINE.finditer(text):
        line, base = line_match.group(), line_match.start()
        segment_start = 0
        for match in _TERMINATOR.finditer(line):
            if _is_boundary(line, match, segment_start):
                _emit(spans, text, base + segment_start, base + match.end())
                segment_start = match.end()
        _emit(spans, text, base + segment_start, base + len(line))
    return spans
