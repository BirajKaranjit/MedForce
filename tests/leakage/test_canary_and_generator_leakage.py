"""Non-semantic leakage canary (BR-LEAK-CANARY) and generator-level leakage checks.

A classifier that sees only NON-SEMANTIC features of a letter (whitespace, trailing spaces, tabs,
newlines, non-ASCII counts, file/key-order artefacts) must not predict whether the letter carries a
planted error better than the majority baseline. The canary itself is tested: when a deliberate
stylistic leak is added, it is caught.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from m3v.config.params import load_preset, preset_values
from m3v.generate.export import write_patient
from m3v.generate.fault_profile import load_profile
from m3v.generate.patient import generate_patient
from m3v.observed.guard import scan_observed_dir

ROOT = Path(__file__).resolve().parents[2]


def _features(text: str) -> list[float]:
    return [
        text.count("  "),
        len(re.findall(r" +\n", text)) + int(text.endswith(" ")),
        text.count("\t"),
        text.count("\n"),
        sum(ord(c) > 127 for c in text),
        text.count("\r"),
    ]


def _stump_cv_accuracy(x: np.ndarray, y: np.ndarray, folds: int = 5) -> float:
    idx = np.arange(len(y)) % folds
    correct = 0
    for k in range(folds):
        tr, te = idx != k, idx == k
        best = (0.0, 0, 0.0, 0)
        for j in range(x.shape[1]):
            for thr in np.unique(x[tr, j]):
                for sign in (1, -1):
                    pred = (sign * (x[tr, j] - thr) > 0).astype(int)
                    acc = float((pred == y[tr]).mean())
                    if acc > best[0]:
                        best = (acc, j, float(thr), sign)
        _, j, thr, sign = best
        majority = int(round(float(y[tr].mean())))
        pred_te = (
            (sign * (x[te, j] - thr) > 0).astype(int)
            if best[0] > max(y[tr].mean(), 1 - y[tr].mean()) + 1e-9
            else np.full(te.sum(), majority)
        )
        correct += int((pred_te == y[te]).sum())
    return correct / len(y)


def _dataset(leak: bool) -> tuple[np.ndarray, np.ndarray]:
    v = preset_values(load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml"))
    prof = load_profile(ROOT / "configs" / "faults" / "letter_only.yaml")
    rows, labels = [], []
    for i in range(25):
        gp = generate_patient(v, prof, 41, i, f"Pc{i:04d}")
        bad = {f.active_visit_ids[0] for f in gp.manifest.faults}
        for doc, vid in zip(gp.letters_t, gp.visit_ids, strict=True):
            text = doc.text + (" " if (leak and vid in bad) else "")
            rows.append(_features(text))
            labels.append(int(vid in bad))
    return np.array(rows, dtype=float), np.array(labels)


def test_canary_cannot_predict_planted_errors_from_style() -> None:
    x, y = _dataset(leak=False)
    baseline = max(y.mean(), 1 - y.mean())
    assert 0.1 < y.mean() < 0.5, "need both classes for a meaningful canary"
    assert _stump_cv_accuracy(x, y) <= baseline + 0.02


def test_canary_detects_a_deliberate_stylistic_leak() -> None:
    x, y = _dataset(leak=True)
    baseline = max(y.mean(), 1 - y.mean())
    assert _stump_cv_accuracy(x, y) > baseline + 0.05


def test_generated_observed_dirs_pass_the_guard(tmp_path: Path) -> None:
    v = preset_values(load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml"))
    prof = load_profile(ROOT / "configs" / "faults" / "stress.yaml")
    for i in range(4):
        gp = generate_patient(v, prof, 51, i, f"Pg{i:04d}")
        pdir = write_patient(gp, tmp_path, "dev", 51, i)
        assert (
            scan_observed_dir(
                pdir / "observed_T",
                canaries=[str(f.fault_type.value) for f in gp.manifest.faults[:1]] or ["zzz-none"],
            )
            == []
        )
