"""Evaluator-side loading of hidden truth and construction of cell tags."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from m3v.evaluator.matching import Cell
from m3v.faults.manifest import FaultManifest
from m3v.observed.vocab import ViewName


@dataclass
class PatientTruth:
    """Everything hidden about one patient (never given to the checker)."""

    patient_id: str
    split: str
    seed: int
    index_date: date
    a: list[float]
    f: list[float]
    visit_days: dict[str, int]
    mre_days: dict[str, int]
    flares: list[tuple[int, float]]
    start_delay: int
    manifest: FaultManifest
    contexts: list[dict[str, Any]]
    context_truth: list[dict[str, Any]]
    sentence_truth_t: dict[str, list[dict[str, Any]]]
    lab_truth: dict[str, dict[str, Any]]


def load_truth(pdir: Path) -> PatientTruth:
    lat = json.loads((pdir / "truth" / "latent.json").read_text(encoding="utf-8"))
    return PatientTruth(
        patient_id=pdir.name,
        split=lat["split"],
        seed=lat["seed"],
        index_date=date.fromisoformat(lat["index_date"]),
        a=lat["a"],
        f=lat["f"],
        visit_days=lat["visit_days"],
        mre_days=lat["mre_days"],
        flares=[(int(d), float(s)) for d, s in lat["flares"]],
        start_delay=lat["start_delay"],
        manifest=FaultManifest.model_validate_json(
            (pdir / "faults" / "manifest.json").read_text(encoding="utf-8")
        ),
        contexts=json.loads((pdir / "context" / "contexts.json").read_text(encoding="utf-8")),
        context_truth=json.loads((pdir / "context" / "context_truth.json").read_text(encoding="utf-8")),
        sentence_truth_t=json.loads((pdir / "context" / "sentence_truth_T.json").read_text(encoding="utf-8")),
        lab_truth=json.loads((pdir / "truth" / "lab_truth.json").read_text(encoding="utf-8")),
    )


def cell_tags(t: PatientTruth) -> dict[Cell, frozenset[str]]:
    """Genuine-change and benign-quirk tags per (visit, view) cell, derived from truth."""
    tags: dict[Cell, set[str]] = {}

    def add(vid: str, views: tuple[ViewName, ...], tag: str) -> None:
        for v in views:
            tags.setdefault(Cell(vid, v), set()).add(tag)

    for vid, day in t.visit_days.items():
        a, f = t.a[min(day, len(t.a) - 1)], t.f[min(day, len(t.f) - 1)]
        if any(0 <= day - fd <= 60 and size >= 0.15 for fd, size in t.flares):
            add(vid, (ViewName.IMAGE, ViewName.LABS), "G1_flare_lagged_image")
        if t.start_delay <= day <= t.start_delay + 150:
            add(vid, (ViewName.IMAGE, ViewName.LABS), "G2_response_lagged_image")
        if a < 0.2 and f > 0.25:
            add(vid, (ViewName.IMAGE,), "G3_remission_persistent_stricture")
    for q in t.manifest.quirks:
        views = {
            "delayed_result": (ViewName.LABS, ViewName.LETTER),
            "missing_result": (ViewName.LABS,),
            "noncanonical_unit": (ViewName.LABS,),
            "benign_lab_change": (ViewName.LABS,),
            "crp_silent_patient": (ViewName.LABS,),
            "copied_forward_dated": (ViewName.LETTER,),
            "copied_forward_undated": (ViewName.LETTER,),
        }.get(q.kind, ())
        for vid in q.visit_ids:
            add(vid, views, "B_" + q.kind)
    return {c: frozenset(v) for c, v in tags.items()}
