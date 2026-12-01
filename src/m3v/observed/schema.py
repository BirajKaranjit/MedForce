"""Closed schema of everything the checker may see (``observed.v1``).

Design rules (ADR-009):
* ``extra="forbid"`` everywhere: an unexpected field is a validation error, not silently kept.
* No hidden state, fault label, seed or generator metadata may appear here.
* IDs are pseudonymous slugs; dates are calendar dates; units are explicit.
"""

from __future__ import annotations

import hashlib
import math
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from m3v.observed.vocab import PLAUSIBLE_CANONICAL_RANGE, Analyte, to_canonical

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
IMAGE_FILENAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.png$"


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Visit(_Closed):
    """A clinic visit. ``visit_date`` is the calendar date of the encounter."""

    visit_id: str = Field(pattern=ID_PATTERN)
    visit_date: date


class LabResult(_Closed):
    """One reported laboratory value.

    ``value`` is in ``unit`` as reported. ``qualifier`` "<" means below the detection limit
    ``value`` (a censored result). ``lab_id`` is permitted metadata: the checker may use a
    change of laboratory as evidence of an assay change.
    """

    result_id: str = Field(pattern=ID_PATTERN)
    visit_id: str = Field(pattern=ID_PATTERN)
    analyte: Analyte
    value: float
    qualifier: Literal["=", "<", ">"] = "="
    unit: str
    lab_id: str = Field(pattern=ID_PATTERN)
    collected_on: date
    reported_on: date

    @field_validator("value")
    @classmethod
    def _finite_non_negative(cls, v: float) -> float:
        if not math.isfinite(v) or v < 0:
            raise ValueError("lab value must be finite and non-negative")
        return v

    @model_validator(mode="after")
    def _units_and_dates(self) -> LabResult:
        canonical = to_canonical(self.analyte, self.value, self.unit)  # raises on bad unit
        lo, hi = PLAUSIBLE_CANONICAL_RANGE[self.analyte]
        if not lo <= canonical <= hi:
            raise ValueError(
                f"{self.analyte.value} value {self.value} {self.unit} is outside the plausible canonical range [{lo}, {hi}]"
            )
        if self.reported_on < self.collected_on:
            raise ValueError("reported_on must not precede collected_on")
        return self


class ImageStudy(_Closed):
    """A schematic MRE-style image. Pixel data lives in ``images/<filename>`` next to the bundle."""

    image_id: str = Field(pattern=ID_PATTERN)
    visit_id: str = Field(pattern=ID_PATTERN)
    acquired_on: date
    filename: str = Field(pattern=IMAGE_FILENAME_PATTERN)
    sequence_label: str = Field(min_length=1, max_length=64)
    pixel_spacing_mm: float = Field(gt=0, lt=10)
    width_px: int = Field(gt=0, le=4096)
    height_px: int = Field(gt=0, le=4096)


class LetterDoc(_Closed):
    """A clinic letter as free text. Sentence splitting is the checker's job."""

    letter_id: str = Field(pattern=ID_PATTERN)
    visit_id: str = Field(pattern=ID_PATTERN)
    written_on: date
    text: str = Field(min_length=1)


class ObservedBundle(_Closed):
    """Everything the checker receives for one patient."""

    schema_version: Literal["observed.v1"] = "observed.v1"
    patient_pseudo_id: str = Field(pattern=ID_PATTERN)
    visits: tuple[Visit, ...] = Field(min_length=1)
    labs: tuple[LabResult, ...] = ()
    images: tuple[ImageStudy, ...] = ()
    letters: tuple[LetterDoc, ...] = ()

    @model_validator(mode="after")
    def _cross_field(self) -> ObservedBundle:
        ids = [v.visit_id for v in self.visits]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate visit_id")
        dates = [v.visit_date for v in self.visits]
        if any(b <= a for a, b in zip(dates, dates[1:], strict=False)):
            raise ValueError("visits must be in strictly increasing date order")
        known = set(ids)
        for kind, items in (("lab", self.labs), ("image", self.images), ("letter", self.letters)):
            for item in items:
                if item.visit_id not in known:
                    raise ValueError(f"{kind} references unknown visit_id {item.visit_id!r}")
        for kind, uniq in (
            ("result_id", [r.result_id for r in self.labs]),
            ("image_id", [i.image_id for i in self.images]),
            ("letter_id", [x.letter_id for x in self.letters]),
        ):
            if len(set(uniq)) != len(uniq):
                raise ValueError(f"duplicate {kind}")
        return self

    def canonical_json(self) -> str:
        """Deterministic JSON (field order fixed by the schema) used for hashing and storage."""
        return self.model_dump_json(exclude_none=False)

    def digest(self) -> str:
        """SHA-256 of the canonical JSON; lets outputs prove which input they came from."""
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()
