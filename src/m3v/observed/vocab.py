"""Closed vocabulary for observed data: analytes, units, view names.

Everything here is information a clinician could legitimately see. Nothing in this
module may depend on hidden state, fault labels or generator internals.
"""

from __future__ import annotations

from enum import Enum


class UnitError(ValueError):
    """Raised when a unit is unknown for an analyte. Units are never silently coerced."""


class ViewName(str, Enum):
    """The three observed views of a patient."""

    LABS = "labs"
    IMAGE = "image"
    LETTER = "letter"


class Analyte(str, Enum):
    """Blood markers modelled in v1 (faecal calprotectin is excluded: stool, not blood)."""

    CRP = "crp"
    ALBUMIN = "albumin"
    HEMOGLOBIN = "hemoglobin"
    PLATELETS = "platelets"


CANONICAL_UNIT: dict[Analyte, str] = {
    Analyte.CRP: "mg/L",
    Analyte.ALBUMIN: "g/L",
    Analyte.HEMOGLOBIN: "g/L",
    Analyte.PLATELETS: "10^9/L",
}

# Accepted reported units and the multiplicative factor to the canonical unit.
# A lab may legitimately report in another unit; a *wrong* unit label is a fault that the
# checker must handle, so the label is accepted here and converted explicitly.
UNIT_FACTORS: dict[Analyte, dict[str, float]] = {
    Analyte.CRP: {"mg/L": 1.0, "mg/dL": 10.0},
    Analyte.ALBUMIN: {"g/L": 1.0, "g/dL": 10.0},
    Analyte.HEMOGLOBIN: {"g/L": 1.0, "g/dL": 10.0},
    Analyte.PLATELETS: {"10^9/L": 1.0},
}

# Hard sanity bounds on canonical values (physical plausibility, NOT clinical reference ranges).
PLAUSIBLE_CANONICAL_RANGE: dict[Analyte, tuple[float, float]] = {
    Analyte.CRP: (0.0, 500.0),
    Analyte.ALBUMIN: (5.0, 60.0),
    Analyte.HEMOGLOBIN: (30.0, 220.0),
    Analyte.PLATELETS: (5.0, 2000.0),
}


def to_canonical(analyte: Analyte, value: float, unit: str) -> float:
    """Convert ``value`` reported in ``unit`` to the canonical unit of ``analyte``.

    Raises:
        UnitError: if ``unit`` is not an accepted unit for ``analyte``.
    """
    factors = UNIT_FACTORS[analyte]
    if unit not in factors:
        raise UnitError(f"unit {unit!r} is not accepted for {analyte.value}; accepted: {sorted(factors)}")
    return value * factors[unit]
