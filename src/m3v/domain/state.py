"""Typed, versioned hidden disease state for Crohn's disease of the terminal ileum.

Units and ranges (ADR-002): dimensionless indices on [0, 1].
* ``activity_a``: inflammatory activity A. 0 = endoscopic remission, ~0.3 mild, ~0.6 moderate,
  1 = severe (anchors are an engineering assumption, see ledger).
* ``fibrosis_f``: fibrostenotic burden F. 0 = none, ~0.5 established stricture. Non-decreasing
  over a patient's course (invariant checked by the simulator, not by this single-time record).
* ``drug_effect_e``: effective drug exposure E in [0, 1].
"""

from __future__ import annotations

import math
from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TreatmentKind(str, Enum):
    """Treatment events modelled in v1: one anti-TNF course, a steroid bridge, a switch."""

    ANTI_TNF_START = "anti_tnf_start"
    ANTI_TNF_STOP = "anti_tnf_stop"
    SECOND_LINE_START = "second_line_start"
    STEROID_BRIDGE_START = "steroid_bridge_start"
    STEROID_BRIDGE_END = "steroid_bridge_end"


class TreatmentEvent(_Strict):
    """A dated treatment change."""

    kind: TreatmentKind
    on: date


class LatentStateV1(_Strict):
    """Hidden state of one patient at one time (``day`` = days since the index date)."""

    schema_version: Literal["latent_state.v1"] = "latent_state.v1"
    patient_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    day: float = Field(ge=0)
    activity_a: float = Field(ge=0, le=1)
    fibrosis_f: float = Field(ge=0, le=1)
    drug_effect_e: float = Field(ge=0, le=1)

    @field_validator("day", "activity_a", "fibrosis_f", "drug_effect_e")
    @classmethod
    def _finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("state values must be finite")
        return v
