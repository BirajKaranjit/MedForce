"""The observed-directory guard: layout allow-list, forbidden tokens, PNG metadata, canaries."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from m3v.observed.guard import (
    LeakageError,
    assert_clean_observed_dir,
    name_tokens,
    scan_json_keys,
    scan_observed_dir,
)
from m3v.observed.io import load_observed_dir
from m3v.observed.schema import ObservedBundle

WriteRun = Callable[[ObservedBundle, Path, str], Path]


def _kinds(root: Path, canaries: tuple[str, ...] = ()) -> set[str]:
    return {v.kind for v in scan_observed_dir(root, canaries)}


def test_clean_directory_passes(tmp_path: Path, sample_bundle: ObservedBundle, write_run: WriteRun) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    assert scan_observed_dir(observed) == []
    assert load_observed_dir(observed).patient_pseudo_id == "P0001"


@pytest.mark.parametrize(
    "key",
    ["fault_type", "injectedFault", "hidden_state", "latent", "ground_truth", "GroundTruth",
     "seed", "severity", "fault-id", "oracleLabel"],
)  # fmt: skip
def test_forbidden_keys_are_flagged_in_any_casing_and_nesting(key: str) -> None:
    assert scan_json_keys({"a": [{"b": {key: 1}}]})


@pytest.mark.parametrize("key", ["default_value", "faulty_name_not_a_token_x", "seeded", "visit_id"])
def test_ordinary_keys_are_not_false_positives(key: str) -> None:
    # "default" must not match "fault"; whole-token matching is intended.
    assert scan_json_keys({key: 1}) == []


def test_name_tokens() -> None:
    assert {"injected", "fault", "injectedfault"} <= name_tokens("injectedFault")
    assert "groundtruth" in name_tokens("ground_truth")


def test_extra_files_and_directories_are_flagged(tmp_path: Path, sample_bundle: ObservedBundle, write_run: WriteRun) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    (observed / "notes.txt").write_text("x")
    (observed / "truth").mkdir()
    (observed / "truth" / "latent.json").write_text("{}")
    kinds = _kinds(observed)
    assert {"unexpected_file", "unexpected_dir", "forbidden_name"} <= kinds


def test_png_metadata_chunks_are_flagged(
    tmp_path: Path,
    sample_bundle: ObservedBundle,
    write_run: WriteRun,
    make_png: Callable[..., bytes],
) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    (observed / "images" / "P0001-V01-img.png").write_bytes(make_png([(b"tEXt", b"Comment\x00seed=42")]))
    assert "png_metadata" in _kinds(observed)


def test_forbidden_key_inside_bundle_json_is_flagged(tmp_path: Path, sample_bundle: ObservedBundle, write_run: WriteRun) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    data = json.loads((observed / "bundle.json").read_text())
    data["visits"][0]["fault_type"] = "lab_shift"
    (observed / "bundle.json").write_text(json.dumps(data))
    assert "forbidden_key" in _kinds(observed)


def test_canary_planted_in_hidden_data_is_found_if_it_leaks(
    tmp_path: Path, sample_bundle: ObservedBundle, write_run: WriteRun
) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    assert _kinds(observed, ("CANARY-A",)) == set()
    leaky = sample_bundle.letters[0].model_copy(update={"text": "CANARY-A leaked"})
    bundle = sample_bundle.model_copy(update={"letters": (leaky, *sample_bundle.letters[1:])})
    leaked_dir = write_run(bundle, tmp_path / "run2", "A")
    assert "canary" in _kinds(leaked_dir, ("CANARY-A",))


def test_load_refuses_and_names_every_violation(tmp_path: Path, sample_bundle: ObservedBundle, write_run: WriteRun) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    (observed / "faults.json").write_text("{}")
    with pytest.raises(LeakageError) as err:
        load_observed_dir(observed)
    assert "faults.json" in str(err.value)
    with pytest.raises(LeakageError):
        assert_clean_observed_dir(tmp_path / "does-not-exist")
