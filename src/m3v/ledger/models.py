"""Ledger entry schema and loader.

Enforced rules (ADR-008):
* ``SOURCED_RULE`` requires a source, a supporting statement, and a verification status other
  than ``unverified``. A fact an AI gave from memory is an assumption until someone has read the
  source, so unverified candidates must be tagged ``ENGINEERING_ASSUMPTION`` with
  ``candidate_sources``.
* ``ENGINEERING_ASSUMPTION`` requires at least one stated assumption.
* Every parameter carries a rationale.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Tag(str, Enum):
    """Provenance class of a rule."""

    SOURCED_RULE = "SOURCED_RULE"
    ENGINEERING_ASSUMPTION = "ENGINEERING_ASSUMPTION"
    IMPLEMENTATION_CHOICE = "IMPLEMENTATION_CHOICE"


class VerificationStatus(str, Enum):
    """How far a source has actually been checked."""

    UNVERIFIED = "unverified"
    VERIFIED_SECONDARY = "verified_secondary"  # the cited table/passage was read in a review
    VERIFIED_PRIMARY = "verified_primary"  # the primary paper's text or abstract was read


class SourceRef(_Strict):
    """A citation with a pointer to the supporting passage (paraphrased, not quoted at length)."""

    citation: str = Field(min_length=1)
    url: str | None = None
    location: str = Field(min_length=1, description="table, section or page")
    source_type: Literal["guideline", "primary_paper", "review", "method_study", "other"]
    supports: str = Field(min_length=1, description="what the passage establishes, paraphrased")


class Verification(_Strict):
    """Verification record."""

    status: VerificationStatus = VerificationStatus.UNVERIFIED
    verified_on: date | None = None
    method: str | None = None


class LedgerParameter(_Strict):
    """A parameter value with unit and rationale. ``name`` is the dotted config path."""

    name: str = Field(min_length=1)
    value: float | int | str
    unit: str | None = None
    rationale: str = Field(min_length=1)


class LedgerEntry(_Strict):
    """One rule linking a view (or the dynamics) to the hidden state."""

    rule_id: str = Field(pattern=r"^R-[A-Z0-9]+(-[A-Z0-9]+)*$")
    view: Literal["latent", "schedule", "labs", "image", "letter", "checker"]
    variable: str = Field(min_length=1)
    equation: str = Field(min_length=1)
    tag: Tag
    source: SourceRef | None = None
    candidate_sources: tuple[SourceRef, ...] = ()
    verification: Verification = Verification()
    assumptions: tuple[str, ...] = ()
    parameters: tuple[LedgerParameter, ...] = ()
    uncertainty: str = Field(min_length=1)
    tests: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _provenance_rules(self) -> LedgerEntry:
        if self.tag is Tag.SOURCED_RULE:
            if self.source is None:
                raise ValueError(f"{self.rule_id}: SOURCED_RULE requires a source")
            if self.verification.status is VerificationStatus.UNVERIFIED:
                raise ValueError(
                    f"{self.rule_id}: SOURCED_RULE requires a verified source; unverified facts are assumptions until read"
                )
            if self.verification.verified_on is None or not self.verification.method:
                raise ValueError(f"{self.rule_id}: verification needs verified_on and method")
        if self.tag is Tag.ENGINEERING_ASSUMPTION and not self.assumptions:
            raise ValueError(f"{self.rule_id}: ENGINEERING_ASSUMPTION requires assumptions")
        return self


class Ledger(_Strict):
    """The whole ledger."""

    schema_version: Literal["ledger.v1"] = "ledger.v1"
    entries: tuple[LedgerEntry, ...]

    @model_validator(mode="after")
    def _unique(self) -> Ledger:
        ids = [e.rule_id for e in self.entries]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate rule_id in ledger")
        return self

    def by_id(self) -> dict[str, LedgerEntry]:
        """Entries keyed by rule ID."""
        return {e.rule_id: e for e in self.entries}


def load_ledger(path: Path) -> Ledger:
    """Load and validate ``ledger.yaml``.

    Raises:
        pydantic.ValidationError: if the ledger violates the schema or provenance rules.
    """
    return Ledger.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def missing_test_references(ledger: Ledger, repo_root: Path) -> list[str]:
    """Return problems with ``tests`` references.

    A reference is either ``planned:<name>`` (allowed, reported by ``status``) or
    ``<path>::<test_function>`` where the file exists and defines that function.
    """
    problems: list[str] = []
    for entry in ledger.entries:
        for ref in entry.tests:
            if ref.startswith("planned:"):
                continue
            path_part, _, func = ref.partition("::")
            file = repo_root / path_part
            if not file.is_file() or (func and f"def {func}" not in file.read_text("utf-8")):
                problems.append(f"{entry.rule_id}: test reference not found: {ref}")
    return problems
