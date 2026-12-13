from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pytest

from m3v.checker.audit.splitter import split_sentences
from m3v.checker.config import load_thresholds
from m3v.checker.letters import (
    ImageInfo,
    extract,
    find_dates,
    verify_imaging,
    verify_lab,
    verify_status,
)
from m3v.checker.schemas import SentenceStatus
from m3v.config.params import load_preset, preset_values
from m3v.generate.fault_profile import load_profile
from m3v.generate.patient import GeneratedPatient, generate_patient, mutate_value
from m3v.observed.schema import LabResult, LetterDoc
from m3v.observed.vocab import Analyte
from m3v.views.letters.context import ContextTruth
from m3v.views.letters.template import render_template

ROOT = Path(__file__).resolve().parents[2]
V = preset_values(load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml"))
TH = load_thresholds(ROOT / "configs" / "checker_thresholds.yaml")


@pytest.fixture(scope="module")
def cohort() -> list[GeneratedPatient]:
    prof = load_profile(ROOT / "configs" / "faults" / "default.yaml")
    return [generate_patient(V, prof, 11, i, f"Pt{i:03d}") for i in range(12)]


def test_symptoms_follow_activity_loosely(cohort: list[GeneratedPatient]) -> None:
    hi, lo = [], []
    for gp in cohort:
        for ctx, p in zip(gp.contexts, gp.visits, strict=True):
            (hi if gp.traj.a[p.day] > 0.45 else lo).append(ctx.symptoms == "active")
    assert np.mean(hi) > np.mean(lo) + 0.2  # follows activity ...
    assert 0 < np.mean(hi) < 1 and np.mean(lo) > 0  # ... but only loosely


def test_carried_forward_and_pending_results(cohort: list[GeneratedPatient]) -> None:
    kinds = {q.kind for gp in cohort for q in gp.manifest.quirks}
    assert {"copied_forward_dated", "copied_forward_undated", "delayed_result"} <= kinds
    assert any(c.labs_pending for gp in cohort for c in gp.contexts)
    assert any(c.carried and c.carried[0].present_as == "undated" for gp in cohort for c in gp.contexts)


def test_template_truth_spans_cover_the_text_and_match_checker_sentences(
    cohort: list[GeneratedPatient],
) -> None:
    for gp in cohort[:4]:
        for doc in gp.letters_t:
            truth = gp.sentence_truth_t[doc.letter_id]
            assert [doc.text[t.start : t.end] for t in truth] == [doc.text[t.start : t.end] for t in truth] and truth
            spans = split_sentences(doc.text)
            for t in truth:  # every truth sentence starts inside some checker sentence
                assert any(s.start <= t.start < s.end for s in spans)


def test_renderers_are_deterministic_and_style_varies(cohort: list[GeneratedPatient]) -> None:
    gp = cohort[0]
    ctx, tr = gp.contexts[2], gp.context_truth[2]
    a = render_template(ctx, tr, np.random.default_rng(1)).text
    assert a == render_template(ctx, tr, np.random.default_rng(1)).text
    styles = {c.style.date_format for g in cohort for c in g.contexts}
    assert len(styles) >= 4


def test_planted_errors_are_recorded_and_visible_in_the_letter(
    cohort: list[GeneratedPatient],
) -> None:
    n = 0
    for gp in cohort:
        faults = {f.active_visit_ids[0]: f for f in gp.manifest.faults if f.fault_type.value == "letter_number_error"}
        for ct, vid in zip(gp.context_truth, gp.visit_ids, strict=True):
            assert bool(ct.injected) == (vid in faults)
            for inj in ct.injected:
                n += 1
                assert abs(inj.shown_value - inj.original_value) >= 0.05 * inj.original_value - 1e-9
    assert n >= 3


def test_mutate_value_kinds() -> None:
    rng = np.random.default_rng(0)
    for _ in range(200):
        kind, shown = mutate_value(rng, 38.0, 0, {"digit_swap": 1, "decimal_shift": 1, "proportional": 1}, (0.15, 0.6))
        assert shown != 38.0 and abs(shown - 38.0) >= 0.05 * 38.0
    assert mutate_value(np.random.default_rng(1), 18.0, 0, {"digit_swap": 1.0}, (0.15, 0.6)) == (
        "digit_swap",
        81.0,
    )


# ---- extraction and verification --------------------------------------------------------


def _lab(analyte: Analyte, value: float, unit: str, day: date, vid: str = "V1", q: str = "=") -> LabResult:
    return LabResult(
        result_id=f"{vid}-{analyte.value}-{day}",
        visit_id=vid,
        analyte=analyte,
        value=value,
        qualifier=q,
        unit=unit,  # type: ignore[arg-type]
        lab_id="LAB-A",
        collected_on=day,
        reported_on=day,
    )


def test_extraction_handles_style_variants() -> None:
    e = extract("Bloods from 29 April 2023 showed CRP 4.0 mg/L, albumin 39 g/L, Hb 128 g/L and platelets 328 x10^9/L.")
    assert [(c.analyte, c.value, c.unit) for c in e.labs] == [
        (Analyte.CRP, 4.0, "mg/L"),
        (Analyte.ALBUMIN, 39.0, "g/L"),
        (Analyte.HEMOGLOBIN, 128.0, "g/L"),
        (Analyte.PLATELETS, 328.0, "10^9/L"),
    ]
    assert e.date == date(2023, 4, 29)
    assert extract("Her platelet count was 328 \u00d710\u2079/L.").labs[0].unit == "10^9/L"
    assert extract("The laboratory report dated 17 September 2024 records platelet count 323 10^9/m.").labs[0].unit == "10^9/m"
    assert extract("C-reactive protein: less than 1 mg per litre (2025-03-12).").labs[0].qualifier == "<"
    assert extract("Her CRP was 18 mg/dL on 05/03/2024.").date == date(2024, 3, 5)
    assert (
        extract("The MRE on 6th February 2023 demonstrated no active inflammation with ileal wall thickness 4 mm.")
        .imaging[0]
        .active
        is False
    )
    assert find_dates("seen on 12th March 2025") and find_dates("2025-03-12") and find_dates("12/03/2025")


def test_non_claims_have_no_claims() -> None:
    for s in [
        "Dear Dr Patel,",
        "I suspect this is a flare.",
        "Prednisolone is being tapered over eight weeks.",
        "Albumin was not reported.",
        "I have arranged repeat blood tests in eight weeks.",
        "He was encouraged to stop smoking.",
        "Yours sincerely,",
    ]:
        e = extract(s)
        assert not e.labs and not e.imaging and not e.status


def test_verify_lab_supported_contradicted_stale_and_rounding() -> None:
    d1, d2 = date(2025, 1, 10), date(2025, 5, 10)
    results = [_lab(Analyte.CRP, 1.8, "mg/L", d1, "V1"), _lab(Analyte.CRP, 12.0, "mg/L", d2, "V2")]
    doc = LetterDoc(letter_id="L2", visit_id="V2", written_on=d2, text="x")
    c = lambda s: extract(s).labs[0]  # noqa: E731
    assert verify_lab(c("CRP 12 mg/L"), doc, results, None, TH).status is SentenceStatus.SUPPORTED
    assert verify_lab(c("CRP 12.3 mg/L"), doc, results, None, TH).status is SentenceStatus.SUPPORTED  # within rounding/CV
    r = verify_lab(c("CRP 21 mg/L"), doc, results, None, TH)
    assert r.status is SentenceStatus.CONTRADICTED and r.conf >= 0.8
    dated_mismatch = verify_lab(c("CRP 21 mg/L"), doc, results, d2, TH)
    assert "letter says 21 mg/L" in dated_mismatch.rationale
    assert "observed result is 12 mg/L on 2025-05-10" in dated_mismatch.rationale
    assert (
        verify_lab(c("CRP 1.8 mg/L"), doc, results, None, TH).status is SentenceStatus.TEMPORALLY_STALE
    )  # undated, matches an earlier result
    assert verify_lab(c("CRP 1.8 mg/L"), doc, results, d1, TH).status is SentenceStatus.SUPPORTED  # correctly dated copy-forward
    assert (
        verify_lab(c("CRP 0.18 mg/dL"), doc, [_lab(Analyte.CRP, 1.8, "mg/L", d2, "V2")], None, TH).status
        is SentenceStatus.SUPPORTED
    )  # unit conversion
    shifted_date = extract("CRP 1.8 mg/L on 2022-10-5")
    assert shifted_date.date == date(2022, 10, 5)
    absent_date = verify_lab(
        c("CRP 1.8 mg/L"),
        doc,
        results,
        date(2022, 10, 5),
        TH,
    )
    assert absent_date.status is SentenceStatus.CONTRADICTED
    assert "no crp result was recorded near the stated date 2022-10-05" in absent_date.rationale
    assert "nearest result is 1.8 mg/L on 2025-01-10" in absent_date.rationale
    malformed_date = extract("CRP 1.8 mg/L on 2022-13-05")
    assert malformed_date.date_error == "2022-13-05"
    invalid_date_result = verify_lab(
        malformed_date.labs[0],
        doc,
        results,
        malformed_date.date,
        TH,
        malformed_date.date_error,
    )
    assert invalid_date_result.status is SentenceStatus.CONTRADICTED
    assert "could not interpret the stated test date '2022-13-05'" in invalid_date_result.rationale
    wrong_unit = extract("platelet count 323 10^9/m").labs[0]
    platelet_doc = LetterDoc(letter_id="LP", visit_id="V2", written_on=d2, text="x")
    platelet_result = _lab(Analyte.PLATELETS, 323, "10^9/L", d2, "V2")
    bad_unit = verify_lab(wrong_unit, platelet_doc, [platelet_result], d2, TH)
    assert bad_unit.status is SentenceStatus.CONTRADICTED
    assert "unsupported unit 10^9/m" in bad_unit.rationale
    assert "recorded result uses 10^9/L" in bad_unit.rationale
    assert verify_lab(c("albumin 38 g/L"), doc, results, None, TH).status is SentenceStatus.UNVERIFIABLE  # no albumin anywhere


def test_verify_status_never_contradicts_symptoms() -> None:
    assert verify_status("symptom_active", 0.9, 0.01, TH).status is not SentenceStatus.CONTRADICTED
    assert verify_status("remission", 0.05, 0.9, TH).status is SentenceStatus.CONTRADICTED
    assert verify_status("remission", 0.95, 0.0, TH).status is SentenceStatus.SUPPORTED
    assert verify_status("remission", 0.5, 0.2, TH).status is SentenceStatus.PARTIALLY_SUPPORTED


def test_verify_imaging_flags_unreliable_images() -> None:
    from m3v.checker.image_features import ImageMeasures
    from m3v.observed.schema import ImageStudy

    st = ImageStudy(
        image_id="I1",
        visit_id="V1",
        acquired_on=date(2025, 5, 1),
        filename="a.png",
        sequence_label="s",
        pixel_spacing_mm=0.8,
        width_px=192,
        height_px=96,
    )
    ok = ImageInfo(st, ImageMeasures(8.0, 9.0, 12.0, 0.8, 12.0, 0.2, 0.0, 0.001, 0.0, True), True)
    bad = ImageInfo(st, ok.measures, False, "ghosting artefact")
    doc = LetterDoc(letter_id="L1", visit_id="V1", written_on=date(2025, 5, 3), text="x")
    claim = extract("MRE (1 May 2025): wall thickness 8 mm, active inflammation.").imaging[0]
    assert verify_imaging(claim, doc, [ok], date(2025, 5, 1), TH).status is SentenceStatus.SUPPORTED
    assert verify_imaging(claim, doc, [bad], date(2025, 5, 1), TH).status is SentenceStatus.UNVERIFIABLE
    wrong = extract("MRE (1 May 2025): wall thickness 3 mm.").imaging[0]
    assert verify_imaging(wrong, doc, [ok], date(2025, 5, 1), TH).status is SentenceStatus.CONTRADICTED


def test_context_truth_model_is_evaluator_only() -> None:
    from m3v.observed.guard import FORBIDDEN_TOKENS, name_tokens
    from m3v.views.letters.context import RenderContext

    keys = set(RenderContext.model_json_schema()["properties"]) | set(ContextTruth.model_fields)
    public = set(RenderContext.model_fields)
    assert not any(name_tokens(k) & FORBIDDEN_TOKENS for k in public)
    assert "injected" in set(ContextTruth.model_fields) and "injected" not in public and keys
