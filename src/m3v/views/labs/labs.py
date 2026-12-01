"""Blood-test view: four markers from the hidden state (ledger R-LAB-*).

Each marker sees activity A through its own first-order lag ``m_v``::

    CRP   = crp0 * exp(g * m_crp) * lognormal noise        (CRP-silent patients: tiny g)
    Alb   = alb0 - gain * m_alb + patient offset + noise    (BCP-equivalent scale)
    Hb    = Hb0(sex) - gain * m_hb + patient offset + noise
    Plt   = plt0 + gain * m_plt + noise

A laboratory era carries a method: a BCG albumin laboratory reads higher than a BCP one by a
bias that grows at low albumin and with CRP (direction sourced, size assumed). A change of
era is the assay-transition mechanism; the fault profile decides whether it is benign.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal

import numpy as np

from m3v.observed.schema import LabResult
from m3v.observed.vocab import PLAUSIBLE_CANONICAL_RANGE, Analyte, to_canonical
from m3v.sim.dynamics import Trajectory, Values, lag_filter
from m3v.sim.schedule import VisitPlan

ChangeVariant = Literal["benign", "albumin_assay", "hb_calibration", "crp_unit_slip"]
_NONCANON = {Analyte.CRP: "mg/dL", Analyte.ALBUMIN: "g/dL", Analyte.HEMOGLOBIN: "g/dL"}


@dataclass(frozen=True)
class LabChangeSpec:
    """A laboratory change at ``visit_index``. ``magnitude`` is the signed Hb offset (g/L)."""

    variant: ChangeVariant
    visit_index: int
    magnitude: float = 0.0


@dataclass(frozen=True)
class LabEra:
    """One laboratory's behaviour."""

    lab_id: str
    albumin_method: Literal["BCG", "BCP"]
    hb_offset: float
    crp_scale: float
    units: dict[Analyte, str]


@dataclass
class LabTruth:
    """Hidden per-result record (evaluator/test use only)."""

    result_id: str
    analyte: Analyte
    true_value: float
    measured_canonical: float
    lab_id: str


@dataclass
class LabOutput:
    """Observed results plus hidden truth and the era list."""

    results: list[LabResult]
    truth: dict[str, LabTruth]
    eras: list[tuple[int, LabEra]] = field(default_factory=list)


def albumin_bcg_bias(v: Values, alb_eq: float, crp_true: float) -> float:
    """BCG minus BCP albumin bias (g/L): mean + level dependence + CRP dependence."""
    return (
        v["views.albumin_bcg_bias_mean_g_per_l"]
        + v["views.albumin_bcg_bias_low_alb_slope"] * max(0.0, 40.0 - alb_eq)
        + v["views.albumin_bcg_bias_per_crp"] * crp_true
    )


def build_eras(v: Values, rng: np.random.Generator, change: LabChangeSpec | None) -> list[tuple[int, LabEra]]:
    """Laboratory eras: LAB-A from the start, and LAB-B from the change visit if there is one."""

    def units(force_crp_canonical: bool = False) -> dict[Analyte, str]:
        out: dict[Analyte, str] = {}
        for analyte, alt in _NONCANON.items():
            slip = force_crp_canonical and analyte is Analyte.CRP
            out[analyte] = (
                alt
                if (not slip and rng.random() < v["views.lab_noncanonical_unit_prob"])
                else ("mg/L" if analyte is Analyte.CRP else "g/L")
            )
        out[Analyte.PLATELETS] = "10^9/L"
        return out

    method: Literal["BCG", "BCP"] = "BCG" if rng.random() < 0.5 else "BCP"
    eras = [(0, LabEra("LAB-A", method, 0.0, 1.0, units()))]
    if change is not None:
        other: Literal["BCG", "BCP"] = "BCP" if method == "BCG" else "BCG"
        eras.append(
            (
                change.visit_index,
                LabEra(
                    "LAB-B",
                    other if change.variant == "albumin_assay" else method,
                    change.magnitude if change.variant == "hb_calibration" else 0.0,
                    0.1 if change.variant == "crp_unit_slip" else 1.0,
                    units(force_crp_canonical=change.variant == "crp_unit_slip"),
                ),
            )
        )
    return eras


def format_lab(v: Values, analyte: Analyte, canonical: float, unit: str) -> tuple[float, Literal["=", "<"]]:
    """Round and unit-convert a canonical value the way a laboratory would report it."""
    lo, hi = PLAUSIBLE_CANONICAL_RANGE[analyte]
    canonical = min(max(canonical, lo + 1e-9 if lo > 0 else 0.0), hi)
    if analyte is Analyte.CRP:
        lod = v["views.crp_lod_mg_per_l"]
        if canonical < lod:
            return (lod / 10.0 if unit == "mg/dL" else lod), "<"
        if unit == "mg/dL":
            return round(canonical / 10.0, 2), "="
        return (float(round(canonical)) if canonical >= 10 else round(canonical, 1)), "="
    if analyte is Analyte.PLATELETS:
        return float(round(canonical)), "="
    return (round(canonical / 10.0, 1) if unit == "g/dL" else float(round(canonical))), "="


def generate_labs(
    v: Values,
    rng: np.random.Generator,
    traj: Trajectory,
    visits: list[VisitPlan],
    patient_id: str,
    change: LabChangeSpec | None,
    rng_eras: np.random.Generator | None = None,
) -> LabOutput:
    """Generate every lab result for a patient (observed schema objects + hidden truth)."""
    m_crp = lag_filter(traj.a, v["views.tau_crp_days"])
    m_alb = lag_filter(traj.a, v["views.tau_alb_days"])
    m_hb = lag_filter(traj.a, v["views.tau_hb_days"])
    m_plt = lag_filter(traj.a, v["views.tau_plt_days"])
    eras = build_eras(v, rng_eras if rng_eras is not None else rng, change)
    out = LabOutput([], {}, eras)
    tr = traj.traits
    for visit in visits:
        era = [e for start, e in eras if start <= visit.index][-1]
        if rng.random() < v["views.panel_missing_prob"]:
            continue
        lead = int(rng.integers(0, int(v["views.lab_collect_lead_days_max"]) + 1))
        cd = max(0, visit.day - lead)
        collected = traj.date_of(cd)
        reported = collected + timedelta(days=int(rng.integers(0, int(v["views.lab_report_delay_days_max"]) + 1)))
        gain = v["views.crp_silent_gain"] if tr.crp_silent else v["views.crp_gain"]
        crp_true = v["views.crp_baseline_mg_per_l"] * math.exp(gain * float(m_crp[cd]))
        alb_true = v["views.alb_baseline_g_per_l"] - v["views.alb_gain_g_per_l"] * float(m_alb[cd]) + tr.alb_offset
        hb_base = v["views.hb_baseline_female"] if tr.sex == "F" else v["views.hb_baseline_male"]
        hb_true = hb_base - v["views.hb_gain"] * float(m_hb[cd]) + tr.hb_offset
        plt_true = v["views.plt_baseline"] + v["views.plt_gain"] * float(m_plt[cd])
        alb_eq = alb_true + float(rng.normal(0.0, v["views.alb_noise_sd"]))
        measured = {
            Analyte.CRP: crp_true * math.exp(float(rng.normal(0.0, v["views.crp_noise_logsd"]))) * era.crp_scale,
            Analyte.ALBUMIN: alb_eq + (albumin_bcg_bias(v, alb_eq, crp_true) if era.albumin_method == "BCG" else 0.0),
            Analyte.HEMOGLOBIN: hb_true + float(rng.normal(0.0, v["views.hb_noise_sd"])) + era.hb_offset,
            Analyte.PLATELETS: plt_true + float(rng.normal(0.0, v["views.plt_noise_sd"])),
        }
        truths = {Analyte.CRP: crp_true, Analyte.ALBUMIN: alb_true, Analyte.HEMOGLOBIN: hb_true,
                  Analyte.PLATELETS: plt_true}  # fmt: skip
        for analyte, canonical in measured.items():
            if rng.random() < v["views.missing_value_prob"]:
                continue
            unit = era.units[analyte]
            value, qualifier = format_lab(v, analyte, canonical, unit)
            rid = f"{patient_id}-V{visit.index:02d}-{analyte.value}"
            out.results.append(
                LabResult(
                    result_id=rid,
                    visit_id=f"{patient_id}-V{visit.index:02d}",
                    analyte=analyte,
                    value=value,
                    qualifier=qualifier,
                    unit=unit,
                    lab_id=era.lab_id,
                    collected_on=collected,
                    reported_on=reported,
                )
            )
            out.truth[rid] = LabTruth(rid, analyte, truths[analyte], to_canonical(analyte, value, unit), era.lab_id)
    return out
