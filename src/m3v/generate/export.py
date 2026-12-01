"""On-disk layout for generated patients.

``<run>/patients/<pid>/``
    observed_T/        bundle.json + images/   (checker input, template letters)
    observed_<R>/      same labs/images with letters from another renderer
    truth/latent.json  hidden state and visit mapping (evaluator only)
    faults/manifest.json  injected faults and benign quirks (evaluator only)
    context/           public render contexts, hidden context truth, template sentence truth
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from m3v.generate.patient import GeneratedPatient
from m3v.observed.io import write_observed_dir
from m3v.observed.schema import LetterDoc


def _dump(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def write_patient(gp: GeneratedPatient, root: Path, split: str, seed: int, index: int) -> Path:
    """Write one generated patient; returns its directory."""
    pdir = root / "patients" / gp.patient_id
    write_observed_dir(gp.bundle(), pdir / "observed_T", gp.png)
    t = gp.traj
    _dump(
        pdir / "truth" / "latent.json",
        {
            "split": split,
            "seed": seed,
            "index": index,
            "index_date": t.index_date.isoformat(),
            "a": [round(float(x), 4) for x in t.a],
            "f": [round(float(x), 4) for x in t.f],
            "e": [round(float(x), 4) for x in t.e],
            "visit_days": {vid: p.day for vid, p in zip(gp.visit_ids, gp.visits, strict=True)},
            "mre_days": {gp.visit_ids[p.index]: p.mre_day for p in gp.visits if p.mre_day is not None},
            "flares": [[d, round(s, 3)] for d, s in t.flares],
            "changes": [[c.day, c.kind.value] for c in t.changes],
            "start_delay": t.traits.start_delay,
            "crp_silent": t.traits.crp_silent,
            "sex": t.traits.sex,
        },
    )
    _dump(
        pdir / "truth" / "lab_truth.json",
        {
            k: {
                "analyte": v.analyte.value,
                "true_value": round(v.true_value, 3),
                "lab_id": v.lab_id,
            }
            for k, v in gp.lab.truth.items()
        },
    )
    _dump(pdir / "faults" / "manifest.json", json.loads(gp.manifest.model_dump_json()))
    _dump(pdir / "context" / "contexts.json", [json.loads(c.model_dump_json()) for c in gp.contexts])
    _dump(
        pdir / "context" / "context_truth.json",
        [json.loads(c.model_dump_json()) for c in gp.context_truth],
    )
    _dump(
        pdir / "context" / "sentence_truth_T.json",
        {
            lid: [{**asdict(s), "expected": s.expected.value if s.expected else None} for s in truth]
            for lid, truth in gp.sentence_truth_t.items()
        },
    )
    return pdir


def write_rendering(gp: GeneratedPatient, pdir: Path, name: str, letters: tuple[LetterDoc, ...]) -> Path:
    """Write ``observed_<name>`` with the patient's labs/images and alternative letters."""
    out = pdir / f"observed_{name}"
    write_observed_dir(gp.bundle(letters), out, gp.png)
    return out
