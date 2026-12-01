"""Part 4 tooling: clean-room handover bundle, context export, ingestion and provenance.

The independent letters renderer is written by a SEPARATE author (another AI session or a
person) who receives only :func:`build_handover`'s output: a clinical specification, the
render-context and output schemas, two hand-written toy contexts and the rules of the contract.
Never code, prompts, seeds, parameter values, example letters, checker design or hidden state.
This module cannot make the independent view itself; it prepares, ingests and verifies it.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from m3v.observed.schema import LetterDoc
from m3v.views.letters.context import RenderContext

DENYLIST = [
    r"m3v\.",
    r"\bsrc/",
    r"template\.py",
    r"paraphrase",
    r"SentenceTruth",
    r"RenderedLetter",
    r"ContextTruth",
    r"FactTruth",
    r"checker",
    r"temporally_stale",
    r"contradicted",
    r"ledger",
    r"latent",
    r"tau_",
    r"kappa",
    r"gamma_per",
    r"ADR-",
    r"fault_profile",
]
CONTRACT_FILES = [
    "README_FOR_AUTHOR.md",
    "render_context.schema.json",
    "letters_out.schema.json",
    "toy_context_1.json",
    "toy_context_2.json",
    "PROMPT.md",
]


class LetterOut(BaseModel):
    """One line of the independent renderer's output file."""

    model_config = ConfigDict(extra="forbid")
    context_id: str
    text: str


SPEC = """# Clinic letters from structured visit contexts: author brief

You are asked to write a small, self-contained Python program (standard library only) that turns
structured clinic-visit contexts into realistic clinic letters for patients with ileal Crohn's disease.

## Clinical background (plain statements)
- Crohn's disease is a chronic inflammatory bowel disease; here it affects the terminal ileum.
- Typical letter content: reason for visit, symptoms, current treatment, blood results (CRP in mg/L,
  albumin in g/L, haemoglobin in g/L, platelets in 10^9/L; some laboratories use mg/dL or g/dL),
  an MRE (MR enterography) summary (terminal ileal wall thickness in mm, active inflammation or not,
  oedema, stricture, pre-stenotic dilatation), the clinician's opinion, plans and counselling.
- Real letters copy earlier findings forward, round numbers, vary date formats and abbreviations,
  express opinions with hedging, and sometimes mention that results are awaited.

## Contract
- Input: a JSON Lines file; each line is one object matching `render_context.schema.json`.
- Output: a JSON Lines file; each line `{"context_id": ..., "text": ...}` matching `letters_out.schema.json`,
  one line per input line, in the same order.
- Command line: `python renderer.py --contexts contexts.jsonl --out letters.jsonl`
- Every number in `labs[*].value` and `imaging.wall_mm` and `carried[*]` MUST appear in the letter exactly
  as given (you choose wording, order, abbreviations, date style and units wording; you must keep the number,
  its unit, and its date correct). Never invent results that are not in the context.
- `carried` items are earlier findings. If `present_as` is `dated`, mention the finding with its original date;
  if `undated`, mention it without its date, as a clinician copying forward might.
- Express `opinion` as a hedged opinion if `opinion_hedged` is true, otherwise as a plain statement.
- Mention `plans` and `counselling` items in your own words. Mention pending/missing results if flagged.
- Be deterministic: the same input must give the same output (use no global random state; seed any
  randomness from `context_id`).
- Write several different clinician styles (use `style` as a hint only), vary sentence structure, and make
  the letters read like real clinic letters, not like forms.
"""

PROMPT = """You are the independent author of a letters renderer. Read README_FOR_AUTHOR.md and the two JSON schemas and
toy contexts in this bundle. Then write ONE Python file `renderer.py` (standard library only) that follows
the contract exactly. Write it from your own knowledge of real clinic letters. Do not ask for, and do not use,
any other files or examples. Reply with the complete file and a short README of the design choices.
"""

TOY_1 = {
    "schema_version": "render_context.v1",
    "context_id": "L-TOY-1",
    "patient_ref": "PTOY0001",
    "title": "Ms",
    "surname": "Example",
    "age": 34,
    "visit_date": "2024-02-14",
    "letter_date": "2024-02-14",
    "treatment": "adalimumab",
    "treatment_event": "none",
    "steroid_taper": False,
    "symptoms": "mild",
    "labs": [
        {
            "fact_id": "toy-crp",
            "analyte": "crp",
            "value": 6.5,
            "qualifier": "=",
            "unit": "mg/L",
            "collected_on": "2024-02-12",
            "decimals": 1,
        },
        {
            "fact_id": "toy-alb",
            "analyte": "albumin",
            "value": 37.0,
            "qualifier": "=",
            "unit": "g/L",
            "collected_on": "2024-02-12",
            "decimals": 0,
        },
    ],
    "labs_pending": False,
    "missing_analytes": [],
    "imaging": None,
    "imaging_pending": True,
    "carried": [],
    "opinion": "stable",
    "opinion_hedged": True,
    "plans": ["continue_therapy", "repeat_bloods"],
    "counselling": ["adherence"],
    "style": {
        "clinician_id": "Example",
        "date_format": "dmy_text",
        "abbreviate": True,
        "unit_style": "slash",
    },
}
TOY_2 = {
    "schema_version": "render_context.v1",
    "context_id": "L-TOY-2",
    "patient_ref": "PTOY0002",
    "title": "Mr",
    "surname": "Sample",
    "age": 51,
    "visit_date": "2024-09-03",
    "letter_date": "2024-09-03",
    "treatment": "ustekinumab",
    "treatment_event": "switched_today",
    "steroid_taper": False,
    "symptoms": "active",
    "labs": [
        {
            "fact_id": "toy-hb",
            "analyte": "hemoglobin",
            "value": 11.8,
            "qualifier": "=",
            "unit": "g/dL",
            "collected_on": "2024-09-01",
            "decimals": 1,
        }
    ],
    "labs_pending": True,
    "missing_analytes": ["platelets"],
    "imaging": {
        "fact_id": "toy-mre",
        "acquired_on": "2024-08-20",
        "wall_mm": 8.0,
        "active": True,
        "oedema": "marked",
        "ulcers": True,
        "stricture": True,
        "dilatation": False,
    },
    "imaging_pending": False,
    "carried": [
        {
            "fact_id": "toy-cf",
            "kind": "lab",
            "lab": {
                "fact_id": "toy-cf-lab",
                "analyte": "crp",
                "value": 3.1,
                "qualifier": "=",
                "unit": "mg/L",
                "collected_on": "2024-05-10",
                "decimals": 1,
            },
            "original_date": "2024-05-10",
            "present_as": "dated",
        }
    ],
    "opinion": "flare_suspected",
    "opinion_hedged": False,
    "plans": ["repeat_bloods", "switch_therapy"],
    "counselling": ["smoking", "vaccination"],
    "style": {
        "clinician_id": "Sample",
        "date_format": "iso",
        "abbreviate": False,
        "unit_style": "words",
    },
}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def build_handover(out_dir: Path) -> dict[str, str]:
    """Write the allow-listed author bundle and its SHA-256 manifest; verify the denylist."""
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "README_FOR_AUTHOR.md": SPEC,
        "PROMPT.md": PROMPT,
        "render_context.schema.json": json.dumps(RenderContext.model_json_schema(), indent=1),
        "letters_out.schema.json": json.dumps(LetterOut.model_json_schema(), indent=1),
        "toy_context_1.json": json.dumps(TOY_1, indent=1),
        "toy_context_2.json": json.dumps(TOY_2, indent=1),
    }
    for name, text in files.items():
        hits = [p for p in DENYLIST if re.search(p, text, re.I) and name not in ("render_context.schema.json",)]
        if hits:
            raise ValueError(f"handover file {name} contains generator/checker identifiers: {hits}")
        (out_dir / name).write_text(text + "\n", encoding="utf-8")
    for toy in (TOY_1, TOY_2):
        RenderContext.model_validate(toy)  # the hand-written examples must satisfy the contract
    manifest = {name: _sha((out_dir / name).read_bytes()) for name in sorted(files)}
    (out_dir / "MANIFEST.json").write_text(
        json.dumps(
            {
                "files": manifest,
                "bundle_sha256": _sha(json.dumps(manifest, sort_keys=True).encode()),
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    return manifest


def verify_bundle_dir(bundle_dir: Path) -> list[str]:
    """Problems in a handover directory: files outside the allow-list or hash mismatches."""
    problems: list[str] = []
    allowed = set(CONTRACT_FILES) | {"MANIFEST.json"}
    for f in bundle_dir.iterdir():
        if f.name not in allowed:
            problems.append(f"unexpected file in handover bundle: {f.name}")
    man = json.loads((bundle_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    for name, digest in man["files"].items():
        if _sha((bundle_dir / name).read_bytes()) != digest:
            problems.append(f"{name} changed after the manifest was written")
    return problems


def export_contexts(run_dir: Path, out_jsonl: Path) -> int:
    """Write every patient's PUBLIC render contexts (never truth) for the independent renderer."""
    n = 0
    lines: list[str] = []
    for pdir in sorted((run_dir / "patients").iterdir()):
        for ctx in json.loads((pdir / "context" / "contexts.json").read_text(encoding="utf-8")):
            lines.append(json.dumps(RenderContext.model_validate(ctx).model_dump(mode="json"), sort_keys=True))
            n += 1
    out_jsonl.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return n


def check_numbers(ctx: RenderContext, text: str) -> list[str]:
    """Numbers the contract requires that are missing from ``text`` (the author altered or dropped them)."""
    tokens = set(re.findall(r"\d+(?:\.\d+)?", text))
    need = [f"{lab.value:.{lab.decimals}f}" for lab in ctx.labs]
    if ctx.imaging is not None:
        need.append(f"{ctx.imaging.wall_mm:.0f}")
    need += [f"{c.lab.value:.{c.lab.decimals}f}" for c in ctx.carried if c.lab is not None]
    return [n for n in need if n not in tokens]


def ingest_external(run_dir: Path, letters_jsonl: Path, name: str = "I") -> dict[str, Any]:
    """Create ``observed_<name>`` for every patient from the external renderer's letters.

    Letters whose required numbers were altered or dropped by the author are kept (so the
    checker still sees them) but reported, so the evaluation can exclude and count them.
    """
    outs: dict[str, str] = {}
    for line in letters_jsonl.read_text(encoding="utf-8").splitlines():
        if line.strip():
            lo = LetterOut.model_validate_json(line)
            outs[lo.context_id] = lo.text
    report: dict[str, Any] = {"letters": 0, "missing": [], "altered_numbers": []}
    from m3v.generate.patient import GeneratedPatient  # noqa: F401  (type context only)

    for pdir in sorted((run_dir / "patients").iterdir()):
        ctxs = [RenderContext.model_validate(c) for c in json.loads((pdir / "context" / "contexts.json").read_text(encoding="utf-8"))]
        base = json.loads((pdir / "observed_T" / "bundle.json").read_text(encoding="utf-8"))
        letters = []
        for c, old in zip(ctxs, base["letters"], strict=True):
            text = outs.get(c.context_id)
            if text is None:
                report["missing"].append(c.context_id)
                text = old["text"]
            else:
                miss = check_numbers(c, text)
                if miss:
                    report["altered_numbers"].append({"context_id": c.context_id, "missing": miss})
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
    (run_dir / f"ingest_{name}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def write_bundle_with_letters(pdir: Path, name: str, letters: list[LetterDoc]) -> None:
    """Write ``observed_<name>``: the patient's labs and images with the given letters."""
    import shutil

    from m3v.observed.schema import ObservedBundle

    base = ObservedBundle.model_validate_json(
        (pdir / "observed_T" / "bundle.json").read_text(encoding="utf-8")
    )
    bundle = base.model_copy(update={"letters": tuple(letters)})
    out = pdir / f"observed_{name}"
    if out.exists():
        shutil.rmtree(out)
    (out / "images").mkdir(parents=True)
    (out / "bundle.json").write_text(
        json.dumps(json.loads(bundle.canonical_json()), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for f in (pdir / "observed_T" / "images").glob("*.png"):
        shutil.copy(f, out / "images" / f.name)


def record_provenance(
    path: Path, bundle_dir: Path, author: str, model: str, transcript: Path, renderer_file: Path
) -> dict[str, Any]:
    """Record who/what wrote the independent renderer and which bundle they received."""
    man = json.loads((bundle_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    rec = {
        "bundle_sha256": man["bundle_sha256"],
        "author": author,
        "model_or_person": model,
        "transcript": str(transcript),
        "transcript_sha256": _sha(transcript.read_bytes()),
        "renderer_sha256": _sha(renderer_file.read_bytes()),
        "recorded_at": datetime.now(UTC).isoformat(),
        "independent": True,
    }
    path.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    return rec


def transcript_contamination(transcript: Path) -> list[str]:
    """Generator/checker identifiers found in the author's transcript (should be empty)."""
    text = transcript.read_text(encoding="utf-8", errors="ignore")
    return [p for p in DENYLIST if re.search(p, text, re.I)]


def provenance_valid(path: Path, bundle_dir: Path) -> tuple[bool, str]:
    """Is there a provenance record for exactly this bundle? Used by the report to label Part 4."""
    if not path.is_file():
        return False, "no provenance record: independent view is PENDING an external author"
    rec = json.loads(path.read_text(encoding="utf-8"))
    man = json.loads((bundle_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    if rec.get("bundle_sha256") != man["bundle_sha256"]:
        return False, "provenance bundle hash does not match the handover bundle"
    return True, "provenance matches the handover bundle"
