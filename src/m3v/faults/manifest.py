"""Evaluator-only record of injected faults and genuine disease changes (ADR-004, ADR-009)."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from m3v.observed.vocab import ViewName


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FaultType(str, Enum):
    """Fault types required by the assignment (Part 3)."""

    LETTER_NUMBER_ERROR = "letter_number_error"
    LAB_SHIFT = "lab_shift"
    IMAGE_ARTEFACT = "image_artefact"
    IMAGE_WRONG_REGION = "image_wrong_region"


class GenuineChangeType(str, Enum):
    """Genuine disease changes that must NOT be flagged as faults."""

    FLARE_LAGGED_IMAGE = "G1_flare_lagged_image"
    RESPONSE_LAGGED_IMAGE = "G2_response_lagged_image"
    REMISSION_PERSISTENT_STRICTURE = "G3_remission_persistent_stricture"


class FaultEvent(_Strict):
    """One injected fault. ``active_visit_ids`` is ordered; the first entry is the onset visit."""

    fault_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    fault_type: FaultType
    patient_id: str
    view: ViewName
    active_visit_ids: tuple[str, ...] = Field(min_length=1)
    severity: float = Field(ge=0)
    parameters: dict[str, float | str] = Field(default_factory=dict)

    @property
    def onset_visit_id(self) -> str:
        """The first visit at which the fault is present in the observed data."""
        return self.active_visit_ids[0]


class GenuineChange(_Strict):
    """A genuine disease change (not a fault) with the visits where views may disagree."""

    change_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    change_type: GenuineChangeType
    patient_id: str
    visit_ids: tuple[str, ...] = Field(min_length=1)


class Quirk(_Strict):
    """A benign real-world quirk that must NOT be treated as a fault."""

    kind: str
    visit_ids: tuple[str, ...]


class FaultManifest(_Strict):
    """All faults and genuine changes of one patient."""

    schema_version: Literal["fault_manifest.v1"] = "fault_manifest.v1"
    patient_id: str
    faults: tuple[FaultEvent, ...] = ()
    genuine_changes: tuple[GenuineChange, ...] = ()
    quirks: tuple[Quirk, ...] = ()

    @model_validator(mode="after")
    def _unique_ids(self) -> FaultManifest:
        ids = [f.fault_id for f in self.faults] + [g.change_id for g in self.genuine_changes]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate fault/change id")
        return self
