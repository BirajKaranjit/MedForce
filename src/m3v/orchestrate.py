"""Run-level orchestration: generate a split, run the checker on it, evaluate against truth.

This module touches both truth and the checker, so it lives outside the checker package; the
checker itself only ever receives an observed directory (ADR-009).

Discipline (ADR-010): thresholds are tuned on the dev split only (``tune``), then ``freeze``
records their hash together with the checker model. Held-out evaluation refuses to run unless
the frozen hashes still match.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import yaml

from m3v.checker.config import Thresholds, load_thresholds
from m3v.checker.pipeline import check_directory
from m3v.config.params import load_preset, preset_values
from m3v.evaluator.evaluate import (
    PatientEval,
    aggregate,
    evaluate_patient,
    failure_records,
    per_seed,
    seed_spread,
)
from m3v.generate.cohort import Slot, load_splits, slots
from m3v.generate.export import write_patient
from m3v.generate.fault_profile import load_profile
from m3v.generate.patient import generate_patient

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "configs"
FROZEN = CONFIGS / "frozen.json"


class FrozenError(RuntimeError):
    """Held-out evaluation was requested but thresholds/model differ from the frozen record."""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code_sha() -> str:
    """Hash of the checker and observed-schema source: held-out results are only valid for frozen code."""
    h = hashlib.sha256()
    for pkg in ("checker", "observed"):
        for f in sorted((ROOT / "src" / "m3v" / pkg).rglob("*.py")):
            h.update(f.relative_to(ROOT).as_posix().encode())
            h.update(f.read_bytes())
    return h.hexdigest()


def generate_split(
    run_dir: Path,
    split: str,
    profile_name: str = "default",
    limit: int | None = None,
    preset: str = "crohn_ileal_default",
    overrides: dict[str, float] | None = None,
    forced: list[dict[str, Any]] | None = None,
) -> list[Slot]:
    """Generate all patients of ``split`` (observed template view + hidden truth) under ``run_dir``.

    ``overrides`` replaces preset parameters (live change of a view rule or lag); ``forced`` adds
    forced faults to the profile. Unknown parameter names are rejected.
    """
    v = preset_values(load_preset(CONFIGS / "patients" / f"{preset}.yaml"))
    for key, val in (overrides or {}).items():
        if key not in v:
            raise KeyError(f"unknown preset parameter {key!r}; known: {sorted(v)[:5]}...")
        v[key] = val
    profile = load_profile(CONFIGS / "faults" / f"{profile_name}.yaml")
    if forced:
        from m3v.generate.fault_profile import ForcedFault

        profile = profile.model_copy(update={"forced": tuple(ForcedFault.model_validate(f) for f in forced)})
    cfg = load_splits(CONFIGS / "splits.yaml")[split]
    out = slots(split, cfg, limit)
    for s in out:
        write_patient(
            generate_patient(v, profile, s.seed, s.index, s.patient_id),
            run_dir,
            split,
            s.seed,
            s.index,
        )
    (run_dir / "run.json").write_text(
        json.dumps(
            {
                "split": split,
                "profile": profile_name,
                "preset": preset,
                "patients": [s.patient_id for s in out],
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    return out


def patient_dirs(run_dir: Path, rendering: str | None = None) -> list[Path]:
    """Patient directories of a run (optionally only those that have ``observed_<rendering>``)."""
    dirs = sorted(p for p in (run_dir / "patients").iterdir() if p.is_dir())
    return dirs if rendering is None else [p for p in dirs if (p / f"observed_{rendering}").is_dir()]


def _check_one(args: tuple[str, str, str, dict[str, Any] | None]) -> str:
    pdir_s, rendering, out_name, th = args
    pdir = Path(pdir_s)
    thresholds = Thresholds.model_validate(th) if th is not None else None
    out = check_directory(pdir / f"observed_{rendering}", thresholds)
    (pdir / "checker").mkdir(exist_ok=True)
    (pdir / "checker" / f"{out_name}.json").write_text(
        out.model_dump_json(indent=1) + "\n",
        encoding="utf-8",
    )
    return pdir.name


def check_run(
    run_dir: Path,
    rendering: str = "T",
    out_name: str | None = None,
    thresholds: Thresholds | None = None,
    workers: int | None = None,
) -> int:
    """Run the checker on every patient's ``observed_<rendering>`` directory (in parallel)."""
    th = None if thresholds is None else thresholds.model_dump()
    jobs = [(str(p), rendering, out_name or rendering, th) for p in patient_dirs(run_dir, rendering)]
    n = workers if workers is not None else min(os.cpu_count() or 1, 8)
    if n <= 1:
        return len([_check_one(j) for j in jobs])
    with ProcessPoolExecutor(max_workers=n) as ex:
        return len(list(ex.map(_check_one, jobs, chunksize=4)))


def evaluate_run(
    run_dir: Path,
    rendering: str = "T",
    write: bool = True,
    checker_name: str | None = None,
    require_frozen: bool = False,
) -> dict[str, Any]:
    """Evaluate a checked run; returns (and optionally writes) the full results structure."""
    if require_frozen:
        verify_frozen()
    evs: list[PatientEval] = [evaluate_patient(p, rendering, checker_name) for p in patient_dirs(run_dir, rendering)]
    by_seed = per_seed(evs)
    result: dict[str, Any] = {
        "rendering": rendering,
        "pooled": aggregate(evs),
        "per_seed": {str(k): v for k, v in by_seed.items()},
        "seed_spread": seed_spread(by_seed),
    }
    failures = failure_records(evs)
    if write:
        rdir = run_dir / "results"
        rdir.mkdir(exist_ok=True)
        (rdir / f"summary_{rendering}.json").write_text(
            json.dumps(result, indent=1, default=float) + "\n",
            encoding="utf-8",
        )
        (rdir / f"failures_{rendering}.jsonl").write_text(
            "".join(json.dumps(f, default=float) + "\n" for f in failures),
            encoding="utf-8",
        )
    result["failures"] = failures
    return result


def cost(result: dict[str, Any]) -> float:
    """Tuning objective on dev: missed faults plus three times the false alarms."""
    p = result["pooled"]
    missed = p["detection_all"]["n"] - p["detection_all"]["k"]
    return float(missed + 3 * p["false_alarms"]["k"])


GRID: dict[str, list[float]] = {
    "z_step_lab": [2.0, 2.5, 3.0, 3.5],
    "step_sd_floor": [0.4, 0.5, 0.7],
    "z_image": [2.8, 3.2, 3.8],
    "z_outlier_lab": [4.0, 4.5, 6.0],
    "letter_min_conf": [0.6, 0.7, 0.8],
    "tol_rel_lab": [0.04, 0.06, 0.09],
}


def tune(run_dir: Path, rounds: int = 2, params: list[str] | None = None) -> dict[str, Any]:
    """Coordinate descent on dev thresholds; the file is rewritten after every parameter so a
    long run can be resumed. Writes ``configs/checker_thresholds.yaml`` and ``tuning.json``."""
    path = CONFIGS / "checker_thresholds.yaml"
    cur = load_thresholds(path).model_dump()
    names = params or list(GRID)
    log: list[dict[str, Any]] = []
    best = cost(_eval_with(run_dir, Thresholds.model_validate(cur)))
    header = "# Checker decision thresholds (checker_thresholds.v1). Tuned on DEV seeds only (`m3v tune`),\n# then frozen: `m3v freeze` records the file hash and held-out evaluation refuses to run if it changes.\n"
    for r in range(rounds):
        changed = False
        for name in names:
            scores = {val: cost(_eval_with(run_dir, Thresholds.model_validate({**cur, name: val}))) for val in GRID[name]}
            val_best = min(scores, key=lambda v: (scores[v], abs(v - cur[name])))
            log.append(
                {
                    "round": r,
                    "param": name,
                    "scores": {str(k): v for k, v in scores.items()},
                    "chosen": val_best,
                    "previous": cur[name],
                }
            )
            if val_best != cur[name] and scores[val_best] < best:
                changed = True
                cur[name], best = val_best, scores[val_best]
                path.write_text(header + yaml.safe_dump(cur, sort_keys=False), encoding="utf-8")
        if not changed:
            break
    path.write_text(header + yaml.safe_dump(cur, sort_keys=False), encoding="utf-8")
    prior = json.loads((run_dir / "tuning.json").read_text(encoding="utf-8"))["log"] if (run_dir / "tuning.json").is_file() else []
    out = {"final_cost": best, "thresholds": cur, "log": prior + log}
    (run_dir / "tuning.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def _eval_with(run_dir: Path, th: Thresholds) -> dict[str, Any]:
    check_run(run_dir, "T", out_name="tune", thresholds=th)
    return evaluate_run(run_dir, "T", write=False, checker_name="tune")


def freeze(dev_run: Path) -> dict[str, Any]:
    """Record hashes of thresholds and checker model; held-out runs verify them."""
    rec = {
        "thresholds_sha256": _sha(CONFIGS / "checker_thresholds.yaml"),
        "checker_model_sha256": _sha(CONFIGS / "checker_model.yaml"),
        "checker_code_sha256": code_sha(),
        "tuned_on": "dev",
        "dev_run": str(dev_run),
        "frozen_at_epoch": int(time.time()),
    }
    FROZEN.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    return rec


def verify_frozen() -> None:
    """Raise :class:`FrozenError` unless thresholds and checker model match the frozen record."""
    if not FROZEN.is_file():
        raise FrozenError("no configs/frozen.json: run `m3v tune` and `m3v freeze` on the dev split first")
    rec = json.loads(FROZEN.read_text(encoding="utf-8"))
    if rec.get("checker_code_sha256") != code_sha():
        raise FrozenError(
            "checker or observed-schema source changed after freezing; re-tune on dev and re-freeze (held-out results would be post hoc)"
        )
    for key, path in (
        ("thresholds_sha256", CONFIGS / "checker_thresholds.yaml"),
        ("checker_model_sha256", CONFIGS / "checker_model.yaml"),
    ):
        if rec[key] != _sha(path):
            raise FrozenError(
                f"{path.name} changed after freezing; re-tune on dev and re-freeze (held-out results would be invalid)"
            )


def hf_letters(run_dir: Path, n_patients: int, cache_dir: Path, mode: str = "replay", name: str = "H") -> dict[str, Any]:
    """Render letters with a local Hugging Face model for the first ``n_patients`` (record/replay aware).

    Settings come from ``M3V_*`` environment variables. In ``replay`` mode no model or key is
    needed, but ``M3V_HF_MODEL`` and ``M3V_HF_REVISION`` must match the recorded requests.
    """
    from m3v.config.settings import Settings
    from m3v.independent import write_bundle_with_letters
    from m3v.llm.client import HFLocalGenerator, LLMClient
    from m3v.observed.schema import LetterDoc
    from m3v.views.letters.context import RenderContext
    from m3v.views.letters.hf_renderer import RenderValidationError, render_hf

    st = Settings.from_env()
    if not st.hf_model or not st.hf_revision:
        raise ValueError("set M3V_HF_MODEL and M3V_HF_REVISION (the pinned revision is part of every recorded request)")
    gen = (
        None
        if mode == "replay"
        else HFLocalGenerator(
            st.hf_model,
            st.hf_revision,
            st.hf_device,
            max_new_tokens=st.hf_max_new_tokens,
            max_time_s=st.hf_max_time_s,
        )
    )
    client = LLMClient(cache_dir, mode, gen)  # type: ignore[arg-type]
    report: dict[str, Any] = {"patients": 0, "letters": 0, "rejected": []}
    for pdir in patient_dirs(run_dir)[:n_patients]:
        ctxs = [RenderContext.model_validate(c) for c in json.loads((pdir / "context" / "contexts.json").read_text(encoding="utf-8"))]
        base = json.loads((pdir / "observed_T" / "bundle.json").read_text(encoding="utf-8"))
        letters = []
        for c, old in zip(ctxs, base["letters"], strict=True):
            try:
                text = render_hf(c, client, st.hf_model, st.hf_revision)
            except RenderValidationError as exc:
                report["rejected"].append(str(exc))
                text = old["text"]  # keep the template letter so the patient stays complete; counted as rejected
            letters.append(
                LetterDoc(
                    letter_id=old["letter_id"],
                    visit_id=old["visit_id"],
                    written_on=old["written_on"],
                    text=text,
                )
            )
            report["letters"] += 1
        write_bundle_with_letters(pdir, name, letters)
        report["patients"] += 1
    (run_dir / f"ingest_{name}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def run_digests(run_dir: Path, rendering: str = "T") -> dict[str, str]:
    """SHA-256 of every patient's observed bundle: proves a regenerated run is identical."""
    return {p.name: _sha(p / f"observed_{rendering}" / "bundle.json") for p in patient_dirs(run_dir, rendering)}
