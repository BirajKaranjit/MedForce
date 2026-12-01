"""Metamorphic and counterfactual leakage tests: hidden data may change; output may not."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from m3v.observed.io import write_observed_dir
from m3v.observed.schema import ObservedBundle

WriteRun = Callable[[ObservedBundle, Path, str], Path]


def _run_cli(observed: Path, out: Path, hash_seed: str) -> bytes:
    """Run the checker as a separate process from an unrelated working directory."""
    cwd = out.parent / f"cwd-{hash_seed}"
    cwd.mkdir(exist_ok=True)
    env = {**os.environ, "PYTHONHASHSEED": hash_seed}
    subprocess.run(
        [sys.executable, "-m", "m3v.cli.main", "check", "--observed-dir", str(observed),
         "--out", str(out)],
        cwd=cwd, env=env, check=True, capture_output=True,
    )  # fmt: skip
    return out.read_bytes()


def test_output_is_byte_identical_when_only_hidden_data_changes(
    tmp_path: Path, sample_bundle: ObservedBundle, write_run: WriteRun
) -> None:
    obs_a = write_run(sample_bundle, tmp_path / "run_a", "A")  # different latent, faults, seed
    obs_b = write_run(sample_bundle, tmp_path / "run_b", "B")
    only_observed = tmp_path / "isolated" / "observed"  # truth/faults absent altogether
    shutil.copytree(obs_a, only_observed)
    out_a = _run_cli(obs_a, tmp_path / "a.json", "0")
    out_b = _run_cli(obs_b, tmp_path / "b.json", "12345")
    out_c = _run_cli(only_observed, tmp_path / "c.json", "777")
    assert out_a == out_b == out_c


def test_hidden_canaries_never_reach_the_output(tmp_path: Path, sample_bundle: ObservedBundle, write_run: WriteRun) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    out = _run_cli(observed, tmp_path / "o.json", "1")
    assert b"CANARY" not in out and b"lab_shift" not in out


def test_output_does_change_when_observations_change(
    tmp_path: Path,
    sample_bundle: ObservedBundle,
    write_run: WriteRun,
    make_png: Callable[..., bytes],
) -> None:
    """Non-vacuity: invariance above is meaningful only if the output reacts to observations."""
    base = _run_cli(write_run(sample_bundle, tmp_path / "r1", "A"), tmp_path / "1.json", "0")
    labs = (sample_bundle.labs[0].model_copy(update={"value": 2.4}), *sample_bundle.labs[1:])
    changed = sample_bundle.model_copy(update={"labs": labs})
    other = _run_cli(write_run(changed, tmp_path / "r2", "A"), tmp_path / "2.json", "0")
    assert base != other
    assert write_observed_dir  # imported for symmetry with other tests


def _leaky_check(observed_dir: Path) -> str:
    """A deliberately leaky 'checker' that peeks at the sibling truth directory."""
    truth = json.loads((observed_dir.parent / "truth" / "latent.json").read_text())
    return json.dumps({"peeked": truth["activity_a"]})


def test_the_harness_detects_a_leaky_checker(tmp_path: Path, sample_bundle: ObservedBundle, write_run: WriteRun) -> None:
    """The invariance test can fail: a checker that reads hidden data is caught."""
    obs_a = write_run(sample_bundle, tmp_path / "run_a", "A")
    obs_b = write_run(sample_bundle, tmp_path / "run_b", "B")
    assert _leaky_check(obs_a) != _leaky_check(obs_b)
