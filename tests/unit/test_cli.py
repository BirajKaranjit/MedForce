from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from m3v.cli.main import main
from m3v.observed.schema import ObservedBundle


def test_check_writes_valid_output(
    tmp_path: Path,
    sample_bundle: ObservedBundle,
    write_run: Callable[[ObservedBundle, Path, str], Path],
) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    out = tmp_path / "out.json"
    assert main(["check", "--observed-dir", str(observed), "--out", str(out)]) == 0
    assert '"checker_output.v1"' in out.read_text()


def test_check_prints_final_visit_verdicts(
    tmp_path: Path,
    sample_bundle: ObservedBundle,
    write_run: Callable[[ObservedBundle, Path, str], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    assert main(["check", "--observed-dir", str(observed)]) == 0
    output = capsys.readouterr().out
    assert '"checker_output.v1"' in output
    assert "FINAL VISIT VERDICTS" in output
    assert "P0001-V01:" in output


def test_check_refuses_a_directory_with_hidden_data(
    tmp_path: Path,
    sample_bundle: ObservedBundle,
    write_run: Callable[[ObservedBundle, Path, str], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    observed = write_run(sample_bundle, tmp_path / "run", "A")
    (observed / "truth.json").write_text("{}")
    assert main(["check", "--observed-dir", str(observed)]) == 3
    assert "LEAKAGE GUARD FAILED" in capsys.readouterr().err


def test_check_reports_invalid_data(tmp_path: Path) -> None:
    (tmp_path / "bundle.json").write_text('{"schema_version": "observed.v1"}')
    assert main(["check", "--observed-dir", str(tmp_path)]) == 4


def test_inject_alias_points_to_simulate(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["inject"]) == 2
    assert "simulate" in capsys.readouterr().err


def test_simulate_check_run_evaluate_report(tmp_path: Path) -> None:
    run = str(tmp_path / "run")
    assert (
        main(
            [
                "simulate",
                "--split",
                "smoke",
                "--out",
                run,
                "--limit",
                "2",
                "--fault-profile",
                "default",
                "--set",
                "views.tau_img_days=60",
            ]
        )
        == 0
    )
    assert main(["check-run", "--run-dir", run]) == 0
    assert main(["evaluate", "--run-dir", run]) == 0
    assert main(["report", "--run-dir", run, "--title", "t"]) == 0
    assert (tmp_path / "run" / "results" / "report_T.md").is_file()


def test_generate_views_accepts_patients_folder_and_letters_jsonl(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = tmp_path / "run"
    assert main(["simulate", "--split", "smoke", "--out", str(run), "--limit", "1"]) == 0
    contexts_path = run / "contexts.jsonl"
    assert main(
        [
            "export-contexts",
            "--run-dir",
            str(run / "patients"),
            "--out",
            str(contexts_path),
        ]
    ) == 0
    assert contexts_path.is_file()
    patient_dir = next((run / "patients").iterdir())
    contexts = json.loads((patient_dir / "context" / "contexts.json").read_text(encoding="utf-8"))
    letters_path = tmp_path / "letters.jsonl"
    letters_path.write_text(
        "".join(
            json.dumps({"context_id": context["context_id"], "text": "Independent test letter."}) + "\n"
            for context in contexts
        ),
        encoding="utf-8",
    )

    assert main(
        [
            "generate-views",
            "--run-dir",
            str(run / "patients"),
            "--renderer",
            "external_file",
            "--letters",
            str(letters_path),
        ]
    ) == 0
    assert (patient_dir / "observed_H" / "bundle.json").is_file()
    assert "ingested" in capsys.readouterr().out


def test_generate_views_requires_letters_jsonl_for_external_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "patients").mkdir()
    assert main(
        [
            "generate-views",
            "--run-dir",
            str(tmp_path),
            "--renderer",
            "external_file",
        ]
    ) == 2
    assert "--letters is required" in capsys.readouterr().err


def test_generate_views_wizard_explains_external_file_inputs(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import main as launcher

    values = iter(["", "runs/demo", "runs/demo/letters_I.jsonl", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(values))
    args = launcher._prompt_for_arguments(
        "generate-views", launcher._command_parsers()["generate-views"]
    )
    prompts = capsys.readouterr().out
    assert args == [
        "--run-dir",
        "runs/demo",
        "--renderer",
        "external_file",
        "--name",
        "I",
        "--letters",
        "runs/demo/letters_I.jsonl",
    ]
    assert "Simulation already created the built-in letters" in prompts
    assert "run export-contexts" in prompts
    assert "do not enter renderer.py as a choice" in prompts
    assert "Press Enter to use the default." in prompts


def test_argument_wizard_shows_numbered_choices_and_default(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import main as launcher

    values = iter(["", "runs/demo", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(values))
    args = launcher._prompt_for_arguments(
        "simulate", launcher._command_parsers()["simulate"]
    )
    prompts = capsys.readouterr().out
    assert args[:4] == ["--split", "smoke", "--out", "runs/demo"]
    assert "1. smoke (default)" in prompts
    assert "Press Enter to use the default." in prompts
    assert "Folder where generated patient data and run metadata will be written." in prompts


def test_check_run_accepts_patient_or_observed_directory(
    tmp_path: Path,
    sample_bundle: ObservedBundle,
    write_run: Callable[[ObservedBundle, Path, str], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    observed = write_run(sample_bundle, tmp_path / "source", "A")
    patient_dir = tmp_path / "run" / "patients" / "P0001"
    patient_dir.mkdir(parents=True)
    observed = patient_dir / "observed_T"
    shutil.copytree(tmp_path / "source" / "observed", observed)

    assert main(["check-run", "--run-dir", str(patient_dir)]) == 0
    assert "1 patients checked (T)" in capsys.readouterr().out

    assert main(["check-run", "--run-dir", str(observed)]) == 0
    assert "1 patients checked (T)" in capsys.readouterr().out


def test_check_run_reports_invalid_run_path(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check-run", "--run-dir", str(tmp_path / "not-a-run")]) == 2
    assert "expected a folder containing patients/" in capsys.readouterr().err


def test_held_out_flag_refuses_without_a_matching_freeze(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from m3v import orchestrate

    monkeypatch.setattr(orchestrate, "FROZEN", tmp_path / "none.json")
    run = str(tmp_path / "run")
    main(["simulate", "--split", "smoke", "--out", run, "--limit", "1"])
    main(["check-run", "--run-dir", run])
    assert main(["evaluate", "--run-dir", run, "--held-out"]) == 5
    assert "REFUSED" in capsys.readouterr().err


def test_demo_scenarios_behave_as_scripted(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["demo", "--scenario", "all"]) == 0
    out = capsys.readouterr().out
    assert out.count("as expected") == 4 and "lagging_change" in out and "contradicted sentence" in out


def test_handover_command(tmp_path: Path) -> None:
    assert main(["handover", "--out", str(tmp_path / "b")]) == 0


def test_repo_gates_pass() -> None:
    assert main(["ledger-check"]) == 0
    assert main(["trace-check"]) == 0
    assert main(["version"]) == 0


def test_ledger_export_digests_and_provenance(tmp_path: Path) -> None:
    assert main(["ledger-export"]) == 0
    assert "SOURCED_RULE" in (Path(__file__).resolve().parents[2] / "ledger" / "LEDGER.md").read_text()
    run = str(tmp_path / "r")
    main(["simulate", "--split", "smoke", "--out", run, "--limit", "1"])
    from m3v.orchestrate import run_digests

    expected = tmp_path / "d.json"
    expected.write_text(json.dumps(run_digests(Path(run))))
    assert main(["digests", "--run-dir", run, "--compare", str(expected)]) == 0
    expected.write_text(json.dumps({"x": "0"}))
    assert main(["digests", "--run-dir", run, "--compare", str(expected)]) == 1
    bundle = tmp_path / "b"
    main(["handover", "--out", str(bundle)])
    renderer = tmp_path / "r.py"
    renderer.write_text("print(1)")
    dirty, clean = tmp_path / "dirty.txt", tmp_path / "clean.txt"
    dirty.write_text("I imported m3v.checker and read template.py")
    clean.write_text("A plain conversation about letters.")
    args = ["provenance", "--bundle-dir", str(bundle), "--author", "isolated", "--model", "other AI", "--renderer", str(renderer)]
    assert main([*args, "--transcript", str(dirty), "--out", str(tmp_path / "p.json")]) == 6
    assert main([*args, "--transcript", str(clean), "--out", str(tmp_path / "p.json")]) == 0


def test_demo_seed_flag_runs_other_patients(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["demo", "--scenario", "clean", "--seed", "7003"]) in (0, 1)
    assert "== clean" in capsys.readouterr().out
