"""Checker configuration: model parameters (ledger-linked) and decision thresholds (tuned on dev)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

from m3v.config.params import load_preset, preset_values


class Thresholds(BaseModel):
    """Decision thresholds. All are tuned on development seeds, never on held-out data."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["checker_thresholds.v1"] = "checker_thresholds.v1"
    ghost_corr: float
    banding_std: float
    dropout_gap: float
    colon_amp_mm: float
    colon_mean_lumen_mm: float
    z_image: float
    z_lag: float
    z_low: float
    lag_sep: float
    lag_gain: float
    z_step_lab: float
    step_sd_floor: float
    z_outlier_lab: float
    f_dimension: float
    tol_rel_lab: float
    tol_img_mm: float
    stale_days: float
    letter_min_conf: float
    remission_a: float
    active_a: float
    status_support_p: float
    status_contradict_p: float


def load_thresholds(path: Path) -> Thresholds:
    """Load and validate thresholds."""
    return Thresholds.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def thresholds_digest(path: Path) -> str:
    """SHA-256 of the thresholds file (used to prove they were frozen before held-out runs)."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_model(path: Path) -> dict[str, float]:
    """Flat ``{section.name: value}`` checker model."""
    return preset_values(load_preset(path))
