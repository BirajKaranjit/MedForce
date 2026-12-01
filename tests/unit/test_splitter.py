from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from m3v.checker.audit.splitter import split_sentences


def _texts(text: str) -> list[str]:
    return [s.text for s in split_sentences(text)]


def test_abbreviations_decimals_initials_and_headers() -> None:
    text = (
        "Dear Dr Smith,\n"
        "Thank you for seeing Mr J. Patel. His CRP was 1.8 mg/L on 12 Mar. 2025. Albumin 38 g/L.\n"
        "Plan: continue adalimumab."
    )
    assert _texts(text) == [
        "Dear Dr Smith,",
        "Thank you for seeing Mr J. Patel.",
        "His CRP was 1.8 mg/L on 12 Mar. 2025.",
        "Albumin 38 g/L.",
        "Plan: continue adalimumab.",
    ]


def test_inline_numbered_list_markers_bind_to_their_item() -> None:
    assert _texts("1. Continue adalimumab. 2. Repeat bloods in 8 weeks.") == [
        "1. Continue adalimumab.",
        "2. Repeat bloods in 8 weeks.",
    ]


def test_question_and_exclamation_and_blank_lines() -> None:
    assert _texts("Is CRP up? Yes!\n\n\nNo change.") == ["Is CRP up?", "Yes!", "No change."]


def test_empty_and_whitespace_only() -> None:
    assert split_sentences("") == []
    assert split_sentences(" \n\t ") == []


@given(st.text())
def test_coverage_contract_holds_for_any_text(text: str) -> None:
    spans = split_sentences(text)
    covered = [False] * len(text)
    previous_end = 0
    for span in spans:
        assert span.start >= previous_end, "spans must be ordered and non-overlapping"
        assert text[span.start : span.end] == span.text
        assert span.text == span.text.strip() and span.text
        for i in range(span.start, span.end):
            covered[i] = True
        previous_end = span.end
    for i, ch in enumerate(text):
        if not ch.isspace():
            assert covered[i], f"non-whitespace char {i} not in any sentence"
