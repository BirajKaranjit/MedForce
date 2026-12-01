"""Machine-checkable invariants on checker output (usable by the evaluator and in tests)."""

from __future__ import annotations

from m3v.checker.schemas import CheckerOutput
from m3v.observed.schema import ObservedBundle


class InvariantError(AssertionError):
    """An output invariant was violated."""


def assert_sentence_coverage(bundle: ObservedBundle, output: CheckerOutput) -> None:
    """Every non-whitespace character of every letter lies in exactly one audited sentence.

    Also checks: audits are in original order per letter, ``text`` equals the source slice,
    sentence IDs are unique, and no audit refers to an unknown letter.

    Raises:
        InvariantError: on the first violation, with an actionable message.
    """
    letters = {letter.letter_id: letter for letter in bundle.letters}
    seen_ids: set[str] = set()
    by_letter: dict[str, list[tuple[int, int]]] = {lid: [] for lid in letters}
    last_index: dict[str, int] = {}
    for audit in output.sentence_audits:
        if audit.letter_id not in letters:
            raise InvariantError(f"audit {audit.sentence_id} refers to unknown letter")
        if audit.sentence_id in seen_ids:
            raise InvariantError(f"duplicate sentence id {audit.sentence_id}")
        seen_ids.add(audit.sentence_id)
        if audit.index != last_index.get(audit.letter_id, -1) + 1:
            raise InvariantError(f"{audit.sentence_id}: sentence indices are not consecutive")
        last_index[audit.letter_id] = audit.index
        source = letters[audit.letter_id].text
        if source[audit.char_start : audit.char_end] != audit.text:
            raise InvariantError(f"{audit.sentence_id}: text does not equal the source slice")
        by_letter[audit.letter_id].append((audit.char_start, audit.char_end))
    for letter_id, spans in by_letter.items():
        text = letters[letter_id].text
        covered = [False] * len(text)
        for start, end in spans:
            for pos in range(start, end):
                if covered[pos] and not text[pos].isspace():
                    raise InvariantError(f"{letter_id}: overlapping sentences at char {pos}")
                covered[pos] = True
        missing = [i for i, ch in enumerate(text) if not ch.isspace() and not covered[i]]
        if missing:
            raise InvariantError(f"{letter_id}: uncovered characters at {missing[:5]}")
