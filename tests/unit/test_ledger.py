from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from m3v.config.params import Param, check_preset_against_ledger, load_preset
from m3v.ledger.models import (
    Ledger,
    LedgerEntry,
    Tag,
    VerificationStatus,
    load_ledger,
    missing_test_references,
)

ROOT = Path(__file__).resolve().parents[2]


def _entry(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = dict(
        rule_id="R-X", view="labs", variable="v", equation="e",
        tag="ENGINEERING_ASSUMPTION", assumptions=["a"], uncertainty="u",
    )  # fmt: skip
    base.update(over)
    return base


SOURCE = dict(citation="c", location="Table 1", source_type="review", supports="s")


def test_real_ledger_loads_and_sourced_rules_are_verified() -> None:
    ledger = load_ledger(ROOT / "ledger" / "ledger.yaml")
    sourced = [e for e in ledger.entries if e.tag is Tag.SOURCED_RULE]
    assert sourced, "expected at least one verified sourced rule"
    assert all(e.verification.status is not VerificationStatus.UNVERIFIED for e in sourced)


def test_real_preset_matches_ledger() -> None:
    ledger = load_ledger(ROOT / "ledger" / "ledger.yaml")
    preset = load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml")
    assert check_preset_against_ledger(preset, ledger) == []
    assert len(preset.flat_params()) >= 20


def test_config_drift_is_detected() -> None:
    ledger = load_ledger(ROOT / "ledger" / "ledger.yaml")
    preset = load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml")
    drifted = preset.model_copy(
        update={
            "dynamics": {
                **preset.dynamics,
                "a_max": Param(value=0.5, unit="index", ledger_id="R-DYN-ACTIVITY"),
            }
        }
    )
    problems = check_preset_against_ledger(drifted, ledger)
    assert any("dynamics.a_max" in p and "!=" in p for p in problems)


def test_unknown_ledger_id_is_detected() -> None:
    ledger = load_ledger(ROOT / "ledger" / "ledger.yaml")
    preset = load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml")
    bad = preset.model_copy(update={"views": {**preset.views, "x": Param(value=1.0, unit="u", ledger_id="R-NOPE")}})
    assert any("R-NOPE" in p for p in check_preset_against_ledger(bad, ledger))


def test_sourced_rule_needs_source_and_real_verification() -> None:
    with pytest.raises(ValidationError):  # no source
        LedgerEntry.model_validate(_entry(tag="SOURCED_RULE", assumptions=[]))
    with pytest.raises(ValidationError):  # source but unverified: AI memory is an assumption
        LedgerEntry.model_validate(_entry(tag="SOURCED_RULE", assumptions=[], source=SOURCE))
    with pytest.raises(ValidationError):  # verified but no date/method
        LedgerEntry.model_validate(
            _entry(tag="SOURCED_RULE", assumptions=[], source=SOURCE,
                   verification={"status": "verified_secondary"})
        )  # fmt: skip
    ok = LedgerEntry.model_validate(
        _entry(tag="SOURCED_RULE", assumptions=[], source=SOURCE,
               verification={"status": "verified_secondary", "verified_on": "2026-11-21",
                             "method": "read table"})
    )  # fmt: skip
    assert ok.tag is Tag.SOURCED_RULE


def test_assumption_requires_stated_assumptions_and_parameters_need_rationale() -> None:
    with pytest.raises(ValidationError):
        LedgerEntry.model_validate(_entry(assumptions=[]))
    with pytest.raises(ValidationError):
        LedgerEntry.model_validate(_entry(parameters=[{"name": "p", "value": 1}]))


def test_duplicate_rule_ids_are_rejected() -> None:
    entry = LedgerEntry.model_validate(_entry())
    with pytest.raises(ValidationError):
        Ledger(entries=(entry, entry))


def test_test_references(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "t.py").write_text("def test_real():\n    pass\n")
    ledger = Ledger(
        entries=(
            LedgerEntry.model_validate(
                _entry(tests=["tests/t.py::test_real", "planned:later", "tests/t.py::test_gone",
                              "tests/none.py::test_x"])
            ),
        )
    )  # fmt: skip
    problems = missing_test_references(ledger, tmp_path)
    assert len(problems) == 2 and all("not found" in p for p in problems)
