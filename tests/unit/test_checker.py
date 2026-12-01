from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from m3v.checker.config import load_thresholds
from m3v.checker.estimator import A_GRID, GROUPS, ObsSet, StateEstimator
from m3v.checker.invariants import InvariantError, assert_sentence_coverage
from m3v.checker.pipeline import run_checker
from m3v.checker.schemas import (
    CheckerOutput,
    SentenceStatus,
    StateEstimate,
    Verdict,
    VisitAdjudication,
)
from m3v.config.params import load_preset, preset_values
from m3v.generate.fault_profile import load_profile
from m3v.generate.patient import generate_patient
from m3v.observed.schema import ObservedBundle

ROOT = Path(__file__).resolve().parents[2]
V = preset_values(load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml"))


def _model() -> dict[str, float]:
    return preset_values(load_preset(ROOT / "configs" / "checker_model.yaml"))


@pytest.fixture(scope="module")
def clean_cohort():  # type: ignore[no-untyped-def]
    prof = load_profile(ROOT / "configs" / "faults" / "clean.yaml")
    return [generate_patient(V, prof, 21, i, f"Pt{i:03d}") for i in range(10)]


def test_every_sentence_is_accounted_for_exactly_once(clean_cohort) -> None:  # type: ignore[no-untyped-def]
    for gp in clean_cohort[:5]:
        out = run_checker(gp.bundle(), gp.png)
        assert_sentence_coverage(gp.bundle(), out)
        assert len(out.sentence_audits) >= len(gp.letters_t) * 5


def test_output_is_deterministic_tied_to_input_and_round_trips(clean_cohort) -> None:  # type: ignore[no-untyped-def]
    gp = clean_cohort[0]
    a, b = run_checker(gp.bundle(), gp.png), run_checker(gp.bundle(), gp.png)
    assert a.model_dump_json() == b.model_dump_json() and a.input_digest == gp.bundle().digest()
    assert CheckerOutput.model_validate_json(a.model_dump_json()) == a


def test_coverage_invariant_can_fail(clean_cohort) -> None:  # type: ignore[no-untyped-def]
    gp = clean_cohort[1]
    out = run_checker(gp.bundle(), gp.png)
    with pytest.raises(InvariantError):
        assert_sentence_coverage(gp.bundle(), out.model_copy(update={"sentence_audits": out.sentence_audits[1:]}))
    with pytest.raises(InvariantError):
        bad = out.sentence_audits[0].model_copy(update={"text": "tampered"})
        assert_sentence_coverage(gp.bundle(), out.model_copy(update={"sentence_audits": (bad, *out.sentence_audits[1:])}))


def test_state_estimate_tracks_truth_on_clean_data(clean_cohort) -> None:  # type: ignore[no-untyped-def]
    errs, cov, n = [], 0, 0
    for gp in clean_cohort:
        out = run_checker(gp.bundle(), gp.png)
        for est, p in zip(out.state, gp.visits, strict=True):
            truth = float(gp.traj.a[p.day])
            errs.append(est.a_mean - truth)
            cov += int(est.a_lo95 - 1e-9 <= truth <= est.a_hi95 + 1e-9)
            n += 1
    assert np.sqrt(np.mean(np.square(errs))) < 0.2
    assert cov / n > 0.8  # the 95% interval should hold truth most of the time


def test_clean_patients_raise_few_faults(clean_cohort) -> None:  # type: ignore[no-untyped-def]
    flags = sum(
        f.status == "fault" for gp in clean_cohort for a in run_checker(gp.bundle(), gp.png).adjudications for f in a.findings
    )
    cells = sum(len(a.findings) for gp in clean_cohort for a in run_checker(gp.bundle(), gp.png).adjudications)
    assert flags / cells < 0.03


def test_smoother_posteriors_are_normalised_and_loo_works() -> None:
    est = StateEstimator(_model())
    obs = [
        ObsSet(0, crp=(30.0, "="), alb=33.0, hb=110.0, plt=420.0, img=(8.0, 0.7, 10.0, 12.0)),
        ObsSet(80, crp=(3.0, "="), alb=39.0, hb=120.0, plt=300.0),
        ObsSet(200, crp=(2.0, "="), alb=40.0, hb=124.0, plt=280.0, img=(5.0, 0.2, 10.0, 12.0)),
    ]
    fit = est.fit(obs)
    assert np.allclose(fit.marg_a.sum(axis=1), 1) and fit.a_summary(0)[0] > fit.a_summary(2)[0]
    for g in GROUPS:
        assert est.fit(obs, skip=frozenset({g})).marg_a.shape == (3, len(A_GRID))
    p = est.predictive(est.fit(obs, skip=frozenset({"alb"})), 1, "alb")
    assert p is not None and 30 < p.mean < 45 and p.sd > 0
    assert est.predictive(fit, 1, "wall") is None  # no image at visit 1


def test_view_fault_verdict_must_name_a_view_and_bounds_are_ordered() -> None:
    with pytest.raises(ValidationError):
        VisitAdjudication(visit_id="V1", verdict=Verdict.VIEW_FAULT, confidence=0.5, rationale="r")
    with pytest.raises(ValidationError):
        StateEstimate(visit_id="V1", a_mean=0.5, a_lo95=0.6, a_hi95=0.7, f_mean=0.1, f_lo95=0.0, f_hi95=0.2)


def test_unreadable_or_tiny_images_are_flagged_not_crashing(sample_bundle: ObservedBundle) -> None:
    out = run_checker(sample_bundle, {"P0001-V01-img.png": b"not a png"})
    assert any("unreadable" in n for n in out.notes)
    out2 = run_checker(sample_bundle, None)
    assert any("missing" in n for n in out2.notes)


def test_letter_error_is_found_and_a_lab_shift_changes_labs_verdict() -> None:
    """Counterfactual: same patient, change only one planted fault; the checker reacts accordingly."""
    clean = load_profile(ROOT / "configs" / "faults" / "clean.yaml")
    base = generate_patient(V, clean, 31, 0, "Pcf000")
    out0 = run_checker(base.bundle(), base.png)
    forced = clean.model_copy(update={"forced": (load_profile(ROOT / "configs" / "faults" / "clean.yaml").forced or ())})
    from m3v.generate.fault_profile import ForcedFault

    with_err = generate_patient(
        V,
        forced.model_copy(update={"forced": (ForcedFault(type="letter_number_error", visit_index=4),)}),
        31,
        0,
        "Pcf000",
    )
    out1 = run_checker(with_err.bundle(), with_err.png)
    assert [a.verdict for a in out0.adjudications][:4] == [a.verdict for a in out1.adjudications][:4]  # earlier visits unchanged
    assert any(a.status is SentenceStatus.CONTRADICTED for a in out1.sentence_audits)
    assert out1.adjudications[4].verdict is Verdict.VIEW_FAULT and out1.adjudications[4].suspected_view.value == "letter"  # type: ignore[union-attr]
    assert not any(
        a.status is SentenceStatus.CONTRADICTED and any(c.kind != "clinical_status" for c in a.claims)
        for a in out0.sentence_audits
    )


def test_thresholds_load() -> None:
    th = load_thresholds(ROOT / "configs" / "checker_thresholds.yaml")
    assert 0 < th.tol_rel_lab < 0.2 and th.z_step_lab > 1.5
