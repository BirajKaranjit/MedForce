"""The public render context (everything a letter renderer may see) and hidden fact truth.

``RenderContext`` is the interface contract for ALL renderers: the deterministic template
renderer, an optional local Hugging Face renderer, and the independent Part 4 renderer. It
holds observed facts (including any planted wrong number, which looks like any other value),
never hidden state or fault labels. ``ContextTruth`` is evaluator-side only.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from m3v.observed.vocab import Analyte


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StyleProfile(_Strict):
    """Per-clinician writing conventions."""

    clinician_id: str
    date_format: Literal["dmy_text", "dmy_short", "dmy_slash", "iso", "ordinal"]
    abbreviate: bool
    unit_style: Literal["slash", "lower", "words"]


class LabFact(_Strict):
    """A laboratory value as the clinician will quote it (``decimals`` = digits to show)."""

    fact_id: str
    analyte: Analyte
    value: float
    qualifier: Literal["=", "<", ">"] = "="
    unit: str
    collected_on: date
    decimals: int = Field(ge=0, le=3)


class ImagingFact(_Strict):
    """A radiology report summary for one MRE."""

    fact_id: str
    acquired_on: date
    wall_mm: float
    active: bool
    oedema: Literal["none", "mild", "marked"]
    ulcers: bool
    stricture: bool
    dilatation: bool


class CarriedFact(_Strict):
    """An earlier finding copied forward; ``present_as`` says whether its date is kept."""

    fact_id: str
    kind: Literal["lab", "imaging"]
    lab: LabFact | None = None
    imaging: ImagingFact | None = None
    original_date: date
    present_as: Literal["dated", "undated"]


Plan = Literal["repeat_bloods", "repeat_mre", "switch_therapy", "continue_therapy", "colonoscopy", "dietitian"]
Counsel = Literal["nsaids", "smoking", "adherence", "vaccination"]


class RenderContext(_Strict):
    """Everything needed to write one clinic letter."""

    schema_version: Literal["render_context.v1"] = "render_context.v1"
    context_id: str
    patient_ref: str
    title: Literal["Mr", "Ms"]
    surname: str
    age: int
    visit_date: date
    letter_date: date
    treatment: Literal["none", "adalimumab", "ustekinumab"]
    treatment_event: Literal["none", "started_today", "switched_today"] = "none"
    steroid_taper: bool = False
    symptoms: Literal["well", "mild", "active"]
    labs: tuple[LabFact, ...] = ()
    labs_pending: bool = False
    missing_analytes: tuple[Analyte, ...] = ()
    imaging: ImagingFact | None = None
    imaging_pending: bool = False
    carried: tuple[CarriedFact, ...] = ()
    opinion: Literal["pleased", "concerned", "flare_suspected", "stable", "stricture_concern"]
    opinion_hedged: bool = True
    plans: tuple[Plan, ...] = ()
    counselling: tuple[Counsel, ...] = ()
    style: StyleProfile


class FactTruth(_Strict):
    """Hidden record for one planted letter error."""

    fact_id: str
    kind: Literal["digit_swap", "decimal_shift", "proportional"]
    original_value: float
    shown_value: float


class ContextTruth(_Strict):
    """Evaluator-side truth about a context: planted errors by fact ID."""

    context_id: str
    injected: tuple[FactTruth, ...] = ()
    carried_stale: tuple[str, ...] = ()  # fact_ids of undated carried facts that are stale
