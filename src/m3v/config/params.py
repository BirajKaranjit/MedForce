"""Patient preset schema. Every numeric parameter links to a ledger rule (ADR-008)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from m3v.ledger.models import Ledger


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Param(_Strict):
    """A parameter value, its unit, and the ledger rule that justifies it."""

    value: float
    unit: str = Field(min_length=1)
    ledger_id: str = Field(pattern=r"^R-[A-Z0-9]+(-[A-Z0-9]+)*$")

    @field_validator("value")
    @classmethod
    def _finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("parameter values must be finite")
        return v


class PatientPreset(_Strict):
    """A named patient/world preset. Sections map parameter names to :class:`Param`."""

    schema_version: Literal["patient_preset.v1"] = "patient_preset.v1"
    preset_name: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    time_unit: Literal["day"] = "day"
    dynamics: dict[str, Param]
    schedule: dict[str, Param] = {}
    views: dict[str, Param]

    @model_validator(mode="after")
    def _non_empty(self) -> PatientPreset:
        if not (self.dynamics and self.views):
            raise ValueError("dynamics and views must be non-empty")
        return self

    def flat_params(self) -> dict[str, Param]:
        """All parameters keyed by dotted path, e.g. ``dynamics.gamma_per_day``."""
        out: dict[str, Param] = {}
        for section in ("dynamics", "schedule", "views"):
            for name, param in getattr(self, section).items():
                out[f"{section}.{name}"] = param
        return out


def preset_values(preset: PatientPreset) -> dict[str, float]:
    """Flat ``{dotted.path: value}`` mapping used by simulators and view generators."""
    return {path: param.value for path, param in preset.flat_params().items()}


def load_preset(path: Path) -> PatientPreset:
    """Load and validate a preset YAML file."""
    return PatientPreset.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def check_preset_against_ledger(preset: PatientPreset, ledger: Ledger) -> list[str]:
    """Return problems: unknown ledger IDs, parameters missing from the ledger entry, or values
    that differ between config and ledger (drift)."""
    entries = ledger.by_id()
    problems: list[str] = []
    for path, param in preset.flat_params().items():
        entry = entries.get(param.ledger_id)
        if entry is None:
            problems.append(f"{path}: ledger_id {param.ledger_id} not found in ledger")
            continue
        recorded = {p.name: p for p in entry.parameters}
        if path not in recorded:
            problems.append(f"{path}: not listed under parameters of {param.ledger_id}")
        elif recorded[path].value != param.value:
            problems.append(f"{path}: config value {param.value} != ledger value {recorded[path].value}")
    return problems
