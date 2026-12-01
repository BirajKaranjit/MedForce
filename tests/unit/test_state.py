from __future__ import annotations

import pytest
from pydantic import ValidationError

from m3v.domain.state import LatentStateV1


def _state(**over: float) -> LatentStateV1:
    base = dict(patient_id="P1", day=10.0, activity_a=0.4, fibrosis_f=0.1, drug_effect_e=0.5)
    base.update(over)
    return LatentStateV1(**base)  # type: ignore[arg-type]


def test_valid_state_and_immutability() -> None:
    s = _state()
    with pytest.raises(ValidationError):
        s.activity_a = 0.9  # type: ignore[misc]


@pytest.mark.parametrize(
    "field,value",
    [("activity_a", 1.1), ("fibrosis_f", -0.1), ("drug_effect_e", 2.0), ("day", -1.0),
     ("activity_a", float("nan"))],
)  # fmt: skip
def test_out_of_range_is_rejected(field: str, value: float) -> None:
    with pytest.raises(ValidationError):
        _state(**{field: value})
