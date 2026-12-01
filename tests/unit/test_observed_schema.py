from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from m3v.observed.schema import LabResult, LetterDoc, ObservedBundle, Visit
from m3v.observed.vocab import Analyte, UnitError, to_canonical


def _lab(**over: object) -> LabResult:
    base: dict[str, object] = dict(
        result_id="r1", visit_id="V1", analyte=Analyte.CRP, value=5.0, unit="mg/L",
        lab_id="LAB-A", collected_on=date(2025, 1, 1), reported_on=date(2025, 1, 2),
    )  # fmt: skip
    base.update(over)
    return LabResult(**base)  # type: ignore[arg-type]


def test_valid_bundle(sample_bundle: ObservedBundle) -> None:
    assert len(sample_bundle.visits) == 3 and len(sample_bundle.letters) == 2


def test_extra_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        LetterDoc.model_validate(
            {"letter_id": "L1", "visit_id": "V1", "written_on": "2025-01-01", "text": "x",
             "latent_a": 0.4}
        )  # fmt: skip


def test_unit_slip_label_is_accepted_but_converted_explicitly() -> None:
    lab = _lab(value=1.8, unit="mg/dL")
    assert to_canonical(lab.analyte, lab.value, lab.unit) == pytest.approx(18.0)


def test_unknown_unit_is_rejected_not_coerced() -> None:
    with pytest.raises(UnitError):
        to_canonical(Analyte.CRP, 1.0, "mmol/L")
    with pytest.raises(ValidationError):
        _lab(unit="mmol/L")


@pytest.mark.parametrize("value", [-1.0, float("nan"), float("inf"), 9999.0])
def test_implausible_values_are_rejected(value: float) -> None:
    with pytest.raises(ValidationError):
        _lab(value=value)


def test_reported_before_collected_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _lab(reported_on=date(2024, 12, 31))


def test_unknown_visit_reference_is_rejected(sample_bundle: ObservedBundle) -> None:
    bad = _lab(visit_id="NOPE", result_id="r9")
    with pytest.raises(ValidationError):
        ObservedBundle(
            patient_pseudo_id="P1",
            visits=sample_bundle.visits,
            labs=(bad,),
        )


def test_visits_must_increase_in_date() -> None:
    with pytest.raises(ValidationError):
        ObservedBundle(
            patient_pseudo_id="P1",
            visits=(
                Visit(visit_id="V1", visit_date=date(2025, 2, 1)),
                Visit(visit_id="V2", visit_date=date(2025, 1, 1)),
            ),
        )


def test_digest_changes_when_a_lab_value_changes(sample_bundle: ObservedBundle) -> None:
    changed_labs = (
        sample_bundle.labs[0].model_copy(update={"value": 1.9}),
        *sample_bundle.labs[1:],
    )
    other = sample_bundle.model_copy(update={"labs": changed_labs})
    assert other.digest() != sample_bundle.digest()
    assert sample_bundle.digest() == sample_bundle.model_copy().digest()
