from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from m3v import orchestrate
from m3v.evaluator.stats import mean_sd, wilson
from m3v.orchestrate import (
    FrozenError,
    check_run,
    evaluate_run,
    freeze,
    generate_split,
    patient_dirs,
    verify_frozen,
)
from m3v.reporting.report import render_report


def test_wilson_and_mean_sd() -> None:
    lo, hi = wilson(50, 100)
    assert lo == pytest.approx(0.404, abs=0.01) and hi == pytest.approx(0.596, abs=0.01)
    assert all(math.isnan(x) for x in wilson(0, 0))
    assert wilson(0, 10)[0] == 0.0 and wilson(10, 10)[1] == 1.0
    m, sd, n = mean_sd([1.0, 2.0, 3.0, math.nan])
    assert (m, sd, n) == (2.0, 1.0, 3)


@pytest.fixture(scope="module")
def smoke_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    run = tmp_path_factory.mktemp("smoke")
    generate_split(run, "smoke", profile_name="default")
    check_run(run, "T", workers=1)
    return run


def test_end_to_end_smoke_run(smoke_run: Path) -> None:
    res = evaluate_run(smoke_run, "T")
    p = res["pooled"]
    assert p["n_patients"] == 3 and p["sentence_coverage"] == 1.0
    assert p["false_alarms"]["n"] > 20 and "detection_by_type" in p and "state" in p
    assert (smoke_run / "results" / "summary_T.json").is_file()
    assert set(res["seed_spread"]) >= {"detection_all", "false_alarm_rate_clean_cells"}
    md = render_report(res, "t")
    assert "False alarms" in md and "Failure taxonomy" in md


def test_checker_outputs_never_contain_hidden_fields(smoke_run: Path) -> None:
    for pdir in patient_dirs(smoke_run):
        text = (pdir / "checker" / "T.json").read_text(encoding="utf-8")
        assert "latent" not in text and "fault_type" not in text and "seed" not in text


def test_hidden_data_lives_outside_observed_dirs(smoke_run: Path) -> None:
    for pdir in patient_dirs(smoke_run):
        assert not list((pdir / "observed_T").rglob("*truth*")) and not (pdir / "observed_T" / "faults").exists()
        assert json.loads((pdir / "faults" / "manifest.json").read_text())["patient_id"] == pdir.name


def test_held_out_evaluation_requires_frozen_thresholds_and_code(
    smoke_run: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(orchestrate, "FROZEN", tmp_path / "frozen.json")
    with pytest.raises(FrozenError):
        evaluate_run(smoke_run, "T", require_frozen=True)
    freeze(smoke_run)
    verify_frozen()
    assert evaluate_run(smoke_run, "T", write=False, require_frozen=True)["pooled"]["n_patients"] == 3
    rec = json.loads((tmp_path / "frozen.json").read_text())
    rec["thresholds_sha256"] = "0" * 64
    (tmp_path / "frozen.json").write_text(json.dumps(rec))
    with pytest.raises(FrozenError):
        verify_frozen()
    rec["thresholds_sha256"] = json.loads(json.dumps(rec))["thresholds_sha256"]
    rec["checker_code_sha256"] = "1" * 64
    (tmp_path / "frozen.json").write_text(json.dumps(rec))
    with pytest.raises(FrozenError):
        verify_frozen()


def test_unknown_override_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(KeyError):
        generate_split(tmp_path / "r", "smoke", limit=1, overrides={"views.nope": 1.0})


def test_live_change_override_and_forced_fault_are_applied(tmp_path: Path) -> None:
    generate_split(tmp_path / "a", "smoke", profile_name="clean", limit=1)
    generate_split(
        tmp_path / "b",
        "smoke",
        profile_name="clean",
        limit=1,
        overrides={"views.tau_img_days": 150.0},
        forced=[{"type": "letter_number_error", "visit_index": 3}],
    )
    pa, pb = patient_dirs(tmp_path / "a")[0], patient_dirs(tmp_path / "b")[0]
    assert (
        json.loads((pa / "truth" / "latent.json").read_text())["a"] == json.loads((pb / "truth" / "latent.json").read_text())["a"]
    )  # same patient
    assert not json.loads((pa / "faults" / "manifest.json").read_text())["faults"]
    assert any(
        f["fault_type"] == "letter_number_error" for f in json.loads((pb / "faults" / "manifest.json").read_text())["faults"]
    )
