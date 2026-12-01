"""Cohort layout (ADR-006) and opaque patient IDs."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict


class SplitCfg(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    seeds: tuple[int, ...]
    patients_per_seed: int
    max_letters_hint: int


@dataclass(frozen=True)
class Slot:
    """One patient slot: which seed and index, and its opaque ID."""

    split: str
    seed: int
    index: int
    patient_id: str


def patient_id(seed: int, index: int) -> str:
    """Opaque pseudonymous ID: reveals neither split nor seed."""
    return "P" + hashlib.sha1(f"m3v-{seed}-{index}".encode()).hexdigest()[:8]


def load_splits(path: Path) -> dict[str, SplitCfg]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {k: SplitCfg.model_validate(v) for k, v in raw.items() if k != "schema_version"}


def slots(split: str, cfg: SplitCfg, limit: int | None = None) -> list[Slot]:
    """All patient slots of a split (optionally the first ``limit``)."""
    out = [Slot(split, s, i, patient_id(s, i)) for s in cfg.seeds for i in range(cfg.patients_per_seed)]
    return out if limit is None else out[:limit]
