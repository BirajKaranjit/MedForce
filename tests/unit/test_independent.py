from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from m3v.independent import (
    TOY_1,
    TOY_2,
    build_handover,
    check_numbers,
    export_contexts,
    ingest_external,
    provenance_valid,
    record_provenance,
    transcript_contamination,
    verify_bundle_dir,
)
from m3v.observed.guard import FORBIDDEN_TOKENS, name_tokens
from m3v.orchestrate import check_run, evaluate_run, generate_split
from m3v.views.letters.context import RenderContext

ROOT = Path(__file__).resolve().parents[2]


def test_handover_bundle_is_allow_listed_and_clean(tmp_path: Path) -> None:
    man = build_handover(tmp_path / "b")
    assert verify_bundle_dir(tmp_path / "b") == [] and set(man) >= {
        "README_FOR_AUTHOR.md",
        "PROMPT.md",
    }
    text = "".join(p.read_text() for p in (tmp_path / "b").iterdir() if p.name != "MANIFEST.json")
    for bad in ("m3v.", "temporally_stale", "checker", "kappa", "template.py", "ledger"):
        assert bad not in text
    assert RenderContext.model_validate(TOY_1) and RenderContext.model_validate(TOY_2)


def test_tampering_and_extra_files_are_detected(tmp_path: Path) -> None:
    build_handover(tmp_path / "b")
    (tmp_path / "b" / "extra_generator_code.py").write_text("x")
    (tmp_path / "b" / "PROMPT.md").write_text("changed")
    problems = verify_bundle_dir(tmp_path / "b")
    assert any("unexpected file" in p for p in problems) and any("changed after" in p for p in problems)


def test_exported_contexts_carry_no_hidden_fields(tmp_path: Path) -> None:
    run = tmp_path / "r"
    generate_split(run, "smoke", profile_name="default", limit=2)
    export_contexts(run, run / "contexts.jsonl")
    keys: set[str] = set()
    for line in (run / "contexts.jsonl").read_text().splitlines():
        obj = json.loads(line)
        keys |= set(obj)
        RenderContext.model_validate(obj)
    assert not any(name_tokens(k) & FORBIDDEN_TOKENS for k in keys)


def test_number_check_and_stand_in_ingestion_harness(tmp_path: Path) -> None:
    run = tmp_path / "r"
    generate_split(run, "smoke", profile_name="default", limit=3)
    export_contexts(run, run / "contexts.jsonl")
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "independent_view" / "stand_in_renderer.py"),
            "--contexts",
            str(run / "contexts.jsonl"),
            "--out",
            str(run / "l.jsonl"),
        ],
        check=True,
    )
    rep = ingest_external(run, run / "l.jsonl", "I")
    assert rep["letters"] > 20 and not rep["missing"] and not rep["altered_numbers"]
    check_run(run, "I", workers=1)
    assert evaluate_run(run, "I", write=False)["pooled"]["sentence_coverage"] == 1.0
    ctx = RenderContext.model_validate(TOY_1)
    assert check_numbers(ctx, "CRP 6.5 and albumin 37") == [] and check_numbers(ctx, "CRP 6.9 and albumin 37") == ["6.5"]


def test_part4_is_pending_until_provenance_exists(tmp_path: Path) -> None:
    build_handover(tmp_path / "b")
    ok, why = provenance_valid(tmp_path / "prov.json", tmp_path / "b")
    assert not ok and "PENDING" in why
    tr, rf = tmp_path / "t.txt", tmp_path / "r.py"
    tr.write_text("An ordinary transcript about clinic letters.")
    rf.write_text("print('x')")
    record_provenance(tmp_path / "prov.json", tmp_path / "b", "isolated session", "some other AI", tr, rf)
    assert provenance_valid(tmp_path / "prov.json", tmp_path / "b")[0]
    (tmp_path / "b" / "PROMPT.md").write_text("changed")
    build = json.loads((tmp_path / "b" / "MANIFEST.json").read_text())
    build["bundle_sha256"] = "0" * 64
    (tmp_path / "b" / "MANIFEST.json").write_text(json.dumps(build))
    assert not provenance_valid(tmp_path / "prov.json", tmp_path / "b")[0]
    tr.write_text("I read m3v.checker and the template.py file")
    assert transcript_contamination(tr)
