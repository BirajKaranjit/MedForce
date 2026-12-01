"""Validated fault profiles (``configs/faults/*.yaml``): what to inject and how often.

Profiles are the live-change surface for faults: an interviewer's request such as "add a lab
shift" or "make letters worse" is a profile edit or a ``--fault-profile`` switch.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LetterErrorCfg(_Strict):
    per_letter_prob: float = Field(ge=0, le=1)
    kinds: dict[Literal["digit_swap", "decimal_shift", "proportional"], float]
    proportional_range: tuple[float, float] = (0.15, 0.6)
    imaging_target_prob: float = Field(default=0.25, ge=0, le=1)


class LabChangeCfg(_Strict):
    weights: dict[Literal["none", "benign", "albumin_assay", "hb_calibration", "crp_unit_slip"], float]
    hb_offset_range: tuple[float, float] = (4.0, 10.0)
    earliest_visit: int = Field(default=2, ge=1)
    min_visits_after: int = Field(default=2, ge=1)


class ImageFaultCfg(_Strict):
    per_image_prob: float = Field(ge=0, le=1)
    wrong_region_fraction: float = Field(ge=0, le=1)
    severity_range: tuple[float, float] = (0.3, 1.0)
    artefact_weights: dict[Literal["ghost", "dropout", "banding"], float]


class ForcedFault(_Strict):
    """A fault forced at a visit index (used by scripted demo scenarios)."""

    type: Literal["letter_number_error", "lab_change", "image_artefact", "image_wrong_region"]
    visit_index: int = Field(ge=0)
    variant: str | None = None
    magnitude: float | None = None


class FaultProfile(_Strict):
    schema_version: Literal["fault_profile.v1"] = "fault_profile.v1"
    name: str
    letter_error: LetterErrorCfg
    lab_change: LabChangeCfg
    image: ImageFaultCfg
    forced: tuple[ForcedFault, ...] = ()
    forced_flare_days: tuple[int, ...] = ()

    @model_validator(mode="after")
    def _weights_positive(self) -> FaultProfile:
        for weights in (
            self.letter_error.kinds,
            self.lab_change.weights,
            self.image.artefact_weights,
        ):
            if sum(weights.values()) <= 0:
                raise ValueError("weights must sum to a positive number")
        return self


def load_profile(path: Path) -> FaultProfile:
    """Load and validate a fault profile YAML."""
    return FaultProfile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
