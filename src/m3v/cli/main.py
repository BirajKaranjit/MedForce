"""``m3v`` command-line interface (live-readout surface).

Typical session::

    m3v demo --scenario all                       # four scripted scenarios, offline, seconds
    m3v simulate --split dev --out runs/dev       # generate hidden patients + observed views
    m3v check-run --run-dir runs/dev              # run the checker on every observed directory
    m3v evaluate --run-dir runs/dev               # metrics against hidden truth
    m3v tune --run-dir runs/dev && m3v freeze --run-dir runs/dev
    m3v simulate --split held_out --out runs/held && m3v check-run --run-dir runs/held
    m3v evaluate --run-dir runs/held --held-out   # refuses unless thresholds/code are frozen
    m3v report --run-dir runs/held

Live changes are flags: ``--fault-profile``, ``--set views.tau_img_days=90`` (any preset
parameter), ``--force lab_change:4:albumin_assay`` / ``letter_number_error:3`` /
``image_artefact:2``.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from m3v import __version__
from m3v.checker.pipeline import check_directory
from m3v.config.params import check_preset_against_ledger, load_preset
from m3v.ledger.models import load_ledger, missing_test_references
from m3v.observed.guard import LeakageError

TRACE_COLUMNS = ["id", "requirement", "decision", "module", "test", "status"]


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _cmd_check(args: argparse.Namespace) -> int:
    try:
        output = check_directory(Path(args.observed_dir))
    except LeakageError as exc:
        print(f"LEAKAGE GUARD FAILED: {exc}", file=sys.stderr)
        return 3
    except (ValidationError, FileNotFoundError) as exc:
        print(f"invalid observed data: {exc}", file=sys.stderr)
        return 4
    text = output.model_dump_json(indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Checker JSON saved to {args.out}")
    else:
        sys.stdout.write(text)
    print("\nFINAL VISIT VERDICTS")
    if not output.adjudications:
        print("No visit-level decisions were produced.")
    for adjudication in output.adjudications:
        suspected = adjudication.suspected_view.value if adjudication.suspected_view else "none"
        print(
            f"{adjudication.visit_id}: {adjudication.verdict.value} "
            f"(suspected view: {suspected})"
        )
        if adjudication.verdict.value != "agree":
            print(f"  Why: {adjudication.rationale}")
            if adjudication.next_observation:
                print(f"  Suggested next step: {adjudication.next_observation}")
    return 0


def _cmd_ledger_check(args: argparse.Namespace) -> int:
    root = _repo_root()
    problems: list[str] = []
    try:
        ledger = load_ledger(root / "ledger" / "ledger.yaml")
    except (ValidationError, OSError) as exc:
        print(f"ledger invalid: {exc}", file=sys.stderr)
        return 1
    problems += missing_test_references(ledger, root)
    for preset_path in [
        *sorted((root / "configs" / "patients").glob("*.yaml")),
        root / "configs" / "checker_model.yaml",
    ]:
        try:
            problems += check_preset_against_ledger(load_preset(preset_path), ledger)
        except ValidationError as exc:
            problems.append(f"{preset_path.name}: {exc}")
    for problem in problems:
        print(f"ledger-check: {problem}", file=sys.stderr)
    print(f"ledger-check: {len(ledger.entries)} entries, {len(problems)} problems")
    return 1 if problems else 0


def trace_problems(root: Path) -> list[str]:
    """Problems in docs/traceability.csv: empty cells, bad status, or missing files when the
    row is marked ``implemented``."""
    path = root / "docs" / "traceability.csv"
    problems: list[str] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != TRACE_COLUMNS:
            return [f"traceability.csv columns must be {TRACE_COLUMNS}"]
        for row in reader:
            rid = row["id"]
            if any(not (row[c] or "").strip() for c in TRACE_COLUMNS):
                problems.append(f"{rid}: empty cell")
                continue
            if row["status"] not in {"planned", "partial", "implemented"}:
                problems.append(f"{rid}: status must be planned|partial|implemented")
            if row["status"] == "implemented":
                for col in ("module", "test"):
                    for item in row[col].split(";"):
                        target = item.strip().split("::")[0]
                        if not (root / target).exists():
                            problems.append(f"{rid}: {col} path not found: {target}")
    return problems


def _cmd_trace_check(args: argparse.Namespace) -> int:
    problems = trace_problems(_repo_root())
    for problem in problems:
        print(f"trace-check: {problem}", file=sys.stderr)
    print(f"trace-check: {len(problems)} problems")
    return 1 if problems else 0


def _parse_set(items: list[str] | None) -> dict[str, float]:
    out: dict[str, float] = {}
    for it in items or []:
        key, _, val = it.partition("=")
        out[key.strip()] = float(val)
    return out


def _parse_force(items: list[str] | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for it in items or []:
        parts = it.split(":")
        entry: dict[str, Any] = {"type": parts[0], "visit_index": int(parts[1])}
        if len(parts) > 2:
            entry["variant"] = parts[2]
        out.append(entry)
    return out


def _cmd_simulate(args: argparse.Namespace) -> int:
    from m3v.orchestrate import generate_split

    slots = generate_split(
        Path(args.out),
        args.split,
        args.fault_profile,
        args.limit,
        args.preset,
        _parse_set(args.set),
        _parse_force(args.force),
    )
    print(f"simulate: {len(slots)} patients written to {args.out} (split {args.split}, profile {args.fault_profile})")
    return 0


def _cmd_check_run(args: argparse.Namespace) -> int:
    from m3v.orchestrate import check_run, patient_dirs

    run_dir = Path(args.run_dir)
    if not (run_dir / "patients").is_dir():
        if run_dir.name.startswith("observed_") and run_dir.parent.parent.name == "patients":
            run_dir = run_dir.parents[2]
        elif run_dir.parent.name == "patients":
            run_dir = run_dir.parents[1]

    patients_dir = run_dir / "patients"
    if not patients_dir.is_dir():
        print(
            f"check-run: {args.run_dir!r} is not a run folder or a patient/observed folder "
            "inside one; expected a folder containing patients/.",
            file=sys.stderr,
        )
        return 2
    if not patient_dirs(run_dir, args.rendering):
        print(
            f"check-run: no patients with observed_{args.rendering}/ found under {patients_dir}.",
            file=sys.stderr,
        )
        return 2

    count = check_run(run_dir, args.rendering)
    print(f"check-run: {count} patients checked ({args.rendering})")
    return 0


def _cmd_evaluate(args: argparse.Namespace) -> int:
    from m3v.orchestrate import FrozenError, evaluate_run

    try:
        res = evaluate_run(Path(args.run_dir), args.rendering, require_frozen=args.held_out)
    except FrozenError as exc:
        print(f"evaluate: REFUSED: {exc}", file=sys.stderr)
        return 5
    p = res["pooled"]
    print(
        f"evaluate: {p['n_patients']} patients; fault detection {p['detection_all']['k']}/{p['detection_all']['n']}; "
        f"false alarms {p['false_alarms']['k']}/{p['false_alarms']['n']} clean cells; summary in {args.run_dir}/results/"
    )
    return 0


def _cmd_tune(args: argparse.Namespace) -> int:
    from m3v.orchestrate import tune

    out = tune(Path(args.run_dir), params=args.params, rounds=args.rounds)
    print(f"tune: dev cost {out['final_cost']}; thresholds written to configs/checker_thresholds.yaml")
    return 0


def _cmd_freeze(args: argparse.Namespace) -> int:
    from m3v.orchestrate import freeze

    rec = freeze(Path(args.run_dir))
    print(
        "freeze:",
        json.dumps({k: (v[:12] if isinstance(v, str) and len(v) > 24 else v) for k, v in rec.items()}),
    )
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    from m3v.reporting.report import render_report

    run = Path(args.run_dir)
    res = json.loads((run / "results" / f"summary_{args.rendering}.json").read_text(encoding="utf-8"))
    fail = run / "results" / f"failures_{args.rendering}.jsonl"
    res["failures"] = [json.loads(line) for line in fail.read_text(encoding="utf-8").splitlines()] if fail.is_file() else []
    notes = []
    frozen = _repo_root() / "configs" / "frozen.json"
    if frozen.is_file():
        notes.append(
            "Thresholds, checker model and checker code were frozen on dev data before this evaluation (configs/frozen.json)."
        )
    if args.rendering == "I":
        from m3v.independent import provenance_valid

        ok, why = provenance_valid(_repo_root() / "independent_view" / "provenance.json", _repo_root() / "handover")
        notes.append(("PART 4 EVIDENCE: " if ok else "NOT PART 4 EVIDENCE: ") + why)
    out = run / "results" / f"report_{args.rendering}.md"
    out.write_text(render_report(res, args.title or f"Evaluation report ({run.name})", notes), encoding="utf-8")
    print(f"report: {out}")
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    import tempfile

    from m3v.demo import format_story, load_scenarios, run_scenario

    names = list(load_scenarios()) if args.scenario == "all" else [args.scenario]
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for n in names:
            res = run_scenario(n, Path(tmp) / n, seed=args.seed, overrides=_parse_set(args.set))
            print(format_story(res), "\n")
            bad += 0 if res["ok"] else 1
    return 1 if bad else 0


def _cmd_handover(args: argparse.Namespace) -> int:
    from m3v.independent import build_handover, verify_bundle_dir

    build_handover(Path(args.out))
    problems = verify_bundle_dir(Path(args.out))
    print(f"handover: bundle written to {args.out}; {len(problems)} problems")
    return 1 if problems else 0


def _cmd_export_contexts(args: argparse.Namespace) -> int:
    from m3v.independent import export_contexts

    run = Path(args.run_dir)
    if run.name == "patients":
        run = run.parent
    if not (run / "patients").is_dir():
        print(
            f"export-contexts: {args.run_dir!r} is not a generated run folder "
            "or its patients/ folder; expected a folder containing patients/.",
            file=sys.stderr,
        )
        return 2
    count = export_contexts(run, Path(args.out))
    print(f"export-contexts: {count} public contexts written to {args.out}")
    return 0


def _cmd_generate_views(args: argparse.Namespace) -> int:
    from m3v.independent import ingest_external
    from m3v.orchestrate import hf_letters

    run = Path(args.run_dir)
    if run.name == "patients":
        run = run.parent
    if not (run / "patients").is_dir():
        print(
            f"generate-views: {args.run_dir!r} is not a generated run folder "
            "or its patients/ folder; expected a folder containing patients/.",
            file=sys.stderr,
        )
        return 2
    if args.renderer == "external_file":
        if not args.letters:
            print(
                "generate-views: --letters is required with --renderer external_file; "
                "provide the JSONL file produced by running the external renderer.",
                file=sys.stderr,
            )
            return 2
        letters = Path(args.letters)
        if not letters.is_file():
            print(f"generate-views: letters JSONL file not found: {letters}", file=sys.stderr)
            return 2
        if letters.suffix.lower() != ".jsonl":
            print(
                f"generate-views: expected a .jsonl output file, not {letters.name!r}; "
                "run the renderer.py script first to create the letters file.",
                file=sys.stderr,
            )
            return 2
        rep = ingest_external(run, letters, args.name)
        print(
            f"generate-views: ingested {rep['letters']} letters as observed_{args.name}; {len(rep['altered_numbers'])} letters with altered numbers"
        )
    else:
        rep = hf_letters(run, args.patients, Path(args.cache), args.mode, args.name)
        print(
            f"generate-views: {rep['letters']} letters for {rep['patients']} patients as observed_{args.name}; {len(rep['rejected'])} rejected"
        )
    return 0


def _cmd_ledger_export(args: argparse.Namespace) -> int:
    from m3v.ledger.export import render_ledger_markdown

    out = _repo_root() / "ledger" / "LEDGER.md"
    out.write_text(render_ledger_markdown(load_ledger(_repo_root() / "ledger" / "ledger.yaml")), encoding="utf-8")
    print(f"ledger-export: {out}")
    return 0


def _cmd_provenance(args: argparse.Namespace) -> int:
    from m3v.independent import record_provenance, transcript_contamination

    bad = transcript_contamination(Path(args.transcript))
    if bad:
        print(f"provenance: REFUSED, the author transcript mentions generator/checker identifiers: {bad}", file=sys.stderr)
        return 6
    rec = record_provenance(
        Path(args.out), Path(args.bundle_dir), args.author, args.model, Path(args.transcript), Path(args.renderer)
    )
    print(f"provenance: recorded for bundle {rec['bundle_sha256'][:12]}")
    return 0


def _cmd_digests(args: argparse.Namespace) -> int:
    from m3v.orchestrate import run_digests

    got = run_digests(Path(args.run_dir))
    if args.compare:
        want = json.loads(Path(args.compare).read_text(encoding="utf-8"))
        same = got == want
        print(f"digests: {'IDENTICAL' if same else 'DIFFERENT'} ({len(got)} patients)")
        return 0 if same else 1
    print(json.dumps(got, indent=1))
    return 0


def _planned(name: str) -> int:
    print(f"'{name}' is not implemented", file=sys.stderr)
    return 2


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    ap = argparse.ArgumentParser(prog="m3v", description="Three views of one patient (Crohn's disease, terminal ileum)")
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="run the checker on one observed directory")
    c.add_argument("--observed-dir", required=True)
    c.add_argument("--out")
    c.set_defaults(func=_cmd_check)
    s = sub.add_parser("simulate", help="generate hidden patients and their observed views")
    s.add_argument("--split", choices=["smoke", "dev", "held_out"], required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--fault-profile", default="default")
    s.add_argument("--preset", default="crohn_ileal_default")
    s.add_argument("--limit", type=int)
    s.add_argument("--set", action="append", help="override a preset parameter, e.g. views.tau_img_days=90")
    s.add_argument(
        "--force",
        action="append",
        help="force a fault, e.g. lab_change:4:albumin_assay, letter_number_error:3, image_artefact:2",
    )
    s.set_defaults(func=_cmd_simulate)
    g = sub.add_parser(
        "generate-views",
        help="add letters from the optional local model (hf_local) or an external renderer file",
    )
    g.add_argument("--run-dir", required=True)
    g.add_argument("--renderer", choices=["hf_local", "external_file"], required=True)
    g.add_argument("--name", default="H")
    g.add_argument("--letters")
    g.add_argument("--patients", type=int, default=30)
    g.add_argument("--cache", default="artifacts/llm_cache")
    g.add_argument("--mode", choices=["live", "record", "replay"], default="replay")
    g.set_defaults(func=_cmd_generate_views)
    rp = sub.add_parser("replay", help="rebuild model-written letters from recorded outputs (no model, no key)")
    rp.add_argument("--run-dir", required=True)
    rp.add_argument("--patients", type=int, default=30)
    rp.add_argument("--cache", default="artifacts/llm_cache")
    rp.set_defaults(
        func=lambda a: _cmd_generate_views(
            argparse.Namespace(
                run_dir=a.run_dir,
                renderer="hf_local",
                name="H",
                letters=None,
                patients=a.patients,
                cache=a.cache,
                mode="replay",
            )
        )
    )
    cr = sub.add_parser("check-run", help="run the checker on every patient of a run")
    cr.add_argument("--run-dir", required=True)
    cr.add_argument("--rendering", default="T")
    cr.set_defaults(func=_cmd_check_run)
    ev = sub.add_parser("evaluate", help="evaluate checker outputs against hidden truth")
    ev.add_argument("--run-dir", required=True)
    ev.add_argument("--rendering", default="T")
    ev.add_argument("--held-out", action="store_true", help="require frozen thresholds and code")
    ev.set_defaults(func=_cmd_evaluate)
    tu = sub.add_parser("tune", help="tune thresholds on the DEV split only")
    tu.add_argument("--run-dir", required=True)
    tu.add_argument("--params", nargs="*")
    tu.add_argument("--rounds", type=int, default=1)
    tu.set_defaults(func=_cmd_tune)
    fr = sub.add_parser("freeze", help="record hashes of thresholds, checker model and checker code")
    fr.add_argument("--run-dir", required=True)
    fr.set_defaults(func=_cmd_freeze)
    rpt = sub.add_parser("report", help="write a markdown report from evaluation results")
    rpt.add_argument("--run-dir", required=True)
    rpt.add_argument("--rendering", default="T")
    rpt.add_argument("--title")
    rpt.set_defaults(func=_cmd_report)
    d = sub.add_parser("demo", help="scripted live-readout scenarios (offline, seconds)")
    d.add_argument(
        "--scenario",
        default="all",
        choices=["all", "clean", "wrong-letter", "lab-shift", "flare-lag"],
    )
    d.add_argument("--set", action="append")
    d.add_argument("--seed", type=int, help="use another patient seed to see behaviour beyond the scripted one")
    d.set_defaults(func=_cmd_demo)
    h = sub.add_parser("handover", help="build the clean-room bundle for the independent Part 4 author")
    h.add_argument("--out", required=True)
    h.set_defaults(func=_cmd_handover)
    ec = sub.add_parser("export-contexts", help="export PUBLIC render contexts for an external renderer")
    ec.add_argument("--run-dir", required=True)
    ec.add_argument("--out", required=True)
    ec.set_defaults(func=_cmd_export_contexts)
    sub.add_parser("ledger-export", help="write ledger/LEDGER.md from ledger.yaml").set_defaults(func=_cmd_ledger_export)
    pv = sub.add_parser("provenance", help="record who/what wrote the independent renderer (refuses a contaminated transcript)")
    pv.add_argument("--bundle-dir", required=True)
    pv.add_argument("--author", required=True)
    pv.add_argument("--model", required=True)
    pv.add_argument("--transcript", required=True)
    pv.add_argument("--renderer", required=True)
    pv.add_argument("--out", default="independent_view/provenance.json")
    pv.set_defaults(func=_cmd_provenance)
    dg = sub.add_parser("digests", help="print/compare SHA-256 digests of a run's observed bundles (reproducibility check)")
    dg.add_argument("--run-dir", required=True)
    dg.add_argument("--compare", help="JSON file of expected digests")
    dg.set_defaults(func=_cmd_digests)
    sub.add_parser("ledger-check", help="validate ledger and configs").set_defaults(func=_cmd_ledger_check)
    sub.add_parser("trace-check", help="validate docs/traceability.csv").set_defaults(func=_cmd_trace_check)
    sub.add_parser("version").set_defaults(func=lambda _a: print(__version__) or 0)
    sub.add_parser("inject", help="alias: use `simulate --fault-profile/--force`").set_defaults(
        func=lambda _a: _planned("inject (use simulate --force ...)")
    )
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns a process exit code."""
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
