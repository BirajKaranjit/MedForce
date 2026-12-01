"""Checker output schemas (``checker_output.v1``): state, per-visit verdicts, sentence audits."""

from __future__ import annotations

import math
from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from m3v.observed.vocab import Analyte, ViewName


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SentenceStatus(str, Enum):
    """Exactly one status per letter sentence (assignment Part 2.3 plus two refinements)."""

    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    PARTIALLY_SUPPORTED = "partially_supported"
    UNVERIFIABLE = "unverifiable_or_non_claim"
    TEMPORALLY_STALE = "temporally_stale"


class Verdict(str, Enum):
    """Per-visit adjudication of agreement between views (design section 7.1)."""

    AGREE = "agree"
    VIEW_FAULT = "view_fault"
    LAGGING_CHANGE = "lagging_change"
    DIFFERENT_DIMENSION = "different_dimension"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class EvidenceRef(_Out):
    """A pointer to observed evidence with its source view and timestamp."""

    view: ViewName
    source_id: str
    observed_on: date | None = None
    note: str = ""


class Claim(_Out):
    """A testable claim extracted from a sentence."""

    claim_id: str
    kind: Literal["lab_value", "imaging_finding", "treatment", "clinical_status", "trend", "other"]
    text: str
    analyte: Analyte | None = None


class SentenceAudit(_Out):
    """Audit record for one letter sentence, in original order, with character offsets."""

    sentence_id: str
    letter_id: str
    index: int = Field(ge=0)
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)
    text: str = Field(min_length=1)
    status: SentenceStatus
    claims: tuple[Claim, ...] = ()
    evidence: tuple[EvidenceRef, ...] = ()
    temporal_relevance: Literal["current", "earlier_visit", "future", "none"] | None = None
    confidence: float = Field(ge=0, le=1)
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def _offsets(self) -> SentenceAudit:
        if self.char_end <= self.char_start:
            raise ValueError("char_end must exceed char_start")
        return self


class StateEstimate(_Out):
    """Posterior summary of (A, F) at a visit with 95% credible bounds."""

    visit_id: str
    a_mean: float = Field(ge=0, le=1)
    a_lo95: float = Field(ge=0, le=1)
    a_hi95: float = Field(ge=0, le=1)
    f_mean: float = Field(ge=0, le=1)
    f_lo95: float = Field(ge=0, le=1)
    f_hi95: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _ordered(self) -> StateEstimate:
        for lo, mid, hi in (
            (self.a_lo95, self.a_mean, self.a_hi95),
            (self.f_lo95, self.f_mean, self.f_hi95),
        ):
            if not (math.isfinite(lo + mid + hi) and lo <= mid <= hi):
                raise ValueError("require finite lo95 <= mean <= hi95")
        return self


class ViewFinding(_Out):
    """The checker's finding for one view at one visit."""

    view: ViewName
    status: Literal["ok", "fault", "lagging", "different_dimension", "insufficient"]
    confidence: float = Field(ge=0, le=1)
    evidence: tuple[EvidenceRef, ...] = ()
    rationale: str = Field(min_length=1)
    next_observation: str | None = None


class Agreement(_Out):
    """Agreement scores in [0, 1] (None when a pair has no comparable observations)."""

    labs_image: float | None = None
    labs_letter: float | None = None
    image_letter: float | None = None
    overall: float | None = None


class VisitAdjudication(_Out):
    """Verdict for one visit: which view (if any) is suspect, why, and what would help."""

    visit_id: str
    verdict: Verdict
    suspected_view: ViewName | None = None
    evidence: tuple[EvidenceRef, ...] = ()
    confidence: float = Field(ge=0, le=1)
    next_observation: str | None = None
    rationale: str = Field(min_length=1)
    findings: tuple[ViewFinding, ...] = ()
    agreement: Agreement | None = None

    @model_validator(mode="after")
    def _fault_names_a_view(self) -> VisitAdjudication:
        if self.verdict is Verdict.VIEW_FAULT and self.suspected_view is None:
            raise ValueError("a view_fault verdict must name the suspected view")
        return self


class CheckerOutput(_Out):
    """Complete checker output for one patient."""

    schema_version: Literal["checker_output.v1"] = "checker_output.v1"
    checker_version: str
    patient_pseudo_id: str
    input_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    thresholds_digest: str = ""
    state: tuple[StateEstimate, ...] = ()
    adjudications: tuple[VisitAdjudication, ...] = ()
    sentence_audits: tuple[SentenceAudit, ...] = ()
    notes: tuple[str, ...] = ()
