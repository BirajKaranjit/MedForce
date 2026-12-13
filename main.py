"""Friendly, interactive launcher for the MedForce project.

Run this file with the Python interpreter from the project's virtual environment.
It replaces the need to remember CLI syntax: choose a task from a numbered menu,
then answer the prompts for that task's options.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

# The repository uses a ``src`` layout. Adding this directory makes this launcher
# work when run directly as ``python main.py`` from an IDE as well as when the
# package has been installed into the selected virtual environment.
PROJECT_ROOT = Path(__file__).resolve().parent
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))
# Resolve relative paths and repository configuration consistently, even when
# PyCharm or PowerShell starts this file with a different working directory.
os.chdir(PROJECT_ROOT)


# The menu shows these descriptions before asking for command arguments. This is
# the quick reference for what each project command does.
COMMAND_GUIDES: dict[str, dict[str, Any]] = {
    "check": {
        "summary": "Check one patient's observed data directory and print the checker result.",
        "arguments": {
            "--observed-dir": "Folder containing one observed bundle.json and its images/ folder.",
            "--out": "Optional file to save the JSON result; leave blank to print it in the terminal.",
        },
    },
    "simulate": {
        "summary": "Generate synthetic patients, observed views, and hidden evaluation truth.",
        "arguments": {
            "--split": "Dataset group: smoke (small), dev (for tuning), or held_out (final evaluation).",
            "--out": "Folder where generated patient data and run metadata will be written.",
            "--fault-profile": "Named fault recipe from configs/faults; default is 'default'.",
            "--preset": "Patient simulator settings from configs/patients; default is crohn_ileal_default.",
            "--limit": "Optional maximum number of patients to generate; blank means the whole split.",
            "--set": "Optional preset override(s), such as views.tau_img_days=90. Separate multiple values with commas.",
            "--force": "Optional injected fault(s), such as letter_number_error:3. Separate multiple values with commas.",
        },
    },
    "generate-views": {
        "summary": "Add letters written by an external file or optional local language model to a generated run.",
        "arguments": {
            "--run-dir": "Existing generated run folder containing patients/.",
            "--renderer": "Use external_file to ingest supplied letters, or hf_local for the optional local model.",
            "--name": "Short rendering label used for output folders; default is H.",
            "--letters": "JSONL file from an external renderer (required for external_file).",
            "--patients": "Number of patients for the local renderer; default is 30.",
            "--cache": "Local model response cache folder; default is artifacts/llm_cache.",
            "--mode": "Local model mode: replay cached output, record output, or live generation.",
        },
    },
    "replay": {
        "summary": "Rebuild saved local-model letters from cache without loading a model or needing an API key.",
        "arguments": {
            "--run-dir": "Existing generated run folder containing patients/.",
            "--patients": "Number of patients to replay; default is 30.",
            "--cache": "Folder holding recorded model responses; default is artifacts/llm_cache.",
        },
    },
    "check-run": {
        "summary": "Run the consistency checker on every patient in a run.",
        "arguments": {
            "--run-dir": "Run folder containing patients/. You may also enter a patient folder or its observed_T folder.",
            "--rendering": "Which observed view set to check, e.g. T or I; default is T.",
        },
    },
    "evaluate": {
        "summary": "Compare checker outputs with hidden synthetic truth and calculate metrics.",
        "arguments": {
            "--run-dir": "Run folder that has already been checked.",
            "--rendering": "Rendering to evaluate, e.g. T or I; default is T.",
            "--held-out": "Require frozen checker thresholds/code before evaluating held-out data.",
        },
    },
    "tune": {
        "summary": "Tune checker thresholds using development data only; this writes checker configuration.",
        "arguments": {
            "--run-dir": "Checked development run folder used for tuning.",
            "--params": "Optional threshold names to tune; blank means the default set.",
            "--rounds": "Number of tuning rounds; default is 1.",
        },
    },
    "freeze": {
        "summary": "Record hashes of the tuned thresholds, checker model, and checker code.",
        "arguments": {"--run-dir": "Development run folder used to record the freeze."},
    },
    "report": {
        "summary": "Write a Markdown report from evaluation results already saved in a run.",
        "arguments": {
            "--run-dir": "Run folder containing results/summary_<rendering>.json.",
            "--rendering": "Which checked rendering to report, e.g. T or I; default is T.",
            "--title": "Optional report heading; leave blank for a title based on the run folder.",
        },
    },
    "demo": {
        "summary": "Run one or all scripted offline scenarios and print the visit-by-visit story.",
        "arguments": {
            "--scenario": "Choose all, clean, wrong-letter, lab-shift, or flare-lag; default is all.",
            "--set": "Optional simulator parameter override(s), e.g. views.tau_img_days=90.",
            "--seed": "Optional alternate patient seed; blank uses the scenario's documented seed.",
        },
    },
    "handover": {
        "summary": "Create and verify the clean-room information bundle for an external letter author.",
        "arguments": {
            "--out": "Folder where the author instructions, schemas, and toy examples will be written.",
        },
    },
    "export-contexts": {
        "summary": "Export public visit contexts as JSONL for an independent letter renderer.",
        "arguments": {
            "--run-dir": "Generated run whose public visit contexts should be exported.",
            "--out": "Destination JSONL file for the exported contexts.",
        },
    },
    "ledger-export": {
        "summary": "Regenerate ledger/LEDGER.md from the structured ledger YAML.",
        "arguments": {},
    },
    "provenance": {
        "summary": "Record the independent author's identity and hashes after checking the author transcript.",
        "arguments": {
            "--bundle-dir": "Clean-room handover bundle that the author received.",
            "--author": "Name or identifier of the independent author.",
            "--model": "Model name or 'human' to identify who/what wrote the renderer.",
            "--transcript": "Transcript file used to verify the independent author was not shown project internals.",
            "--renderer": "Python renderer file written by the independent author.",
            "--out": "Optional provenance JSON output; default is independent_view/provenance.json.",
        },
    },
    "digests": {
        "summary": "Print SHA-256 digests of observed patient bundles, optionally comparing a saved digest file.",
        "arguments": {
            "--run-dir": "Generated run whose observed bundles should be fingerprinted.",
            "--compare": "Optional expected digest JSON file; a difference returns a non-zero result.",
        },
    },
    "ledger-check": {
        "summary": "Validate ledger entries, referenced tests, and configured parameter coverage.",
        "arguments": {},
    },
    "trace-check": {
        "summary": "Check docs/traceability.csv for malformed entries and missing referenced files.",
        "arguments": {},
    },
    "version": {
        "summary": "Print the installed MedForce package version.",
        "arguments": {},
    },
    "inject": {
        "summary": "This old alias is not implemented; use simulate and its --force option instead.",
        "arguments": {},
    },
}


def _read_integer(prompt: str, minimum: int, maximum: int) -> int:
    """Keep asking until the user enters an integer within the displayed bounds."""
    while True:
        raw = input(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a whole number.")
            continue
        if minimum <= value <= maximum:
            return value
        print(f"Enter a number from {minimum} to {maximum}.")


def _multiline_letter(prompt: str) -> str:
    """Collect a pasted letter; a line containing only a dot ends the entry."""
    print(prompt)
    print("Paste or type the rewritten letter. Enter a single period (.) on its own line when finished.")
    lines: list[str] = []
    while True:
        line = input()
        if line == ".":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def _interactive_letter_rewrite() -> None:
    """Edit a paraphrased letter with a deliberate lab discrepancy and compare checks."""
    from m3v.checker.pipeline import check_directory
    from m3v.independent import ingest_external
    from m3v.orchestrate import generate_split, patient_dirs

    print("\nINDEPENDENT-LETTER REWRITE SANDBOX")
    print("You will see an independently worded sample letter that contains one deliberate lab-value error.")
    print("The checker runs once before you edit it, then again on your edited version.")
    print("The blood-test data and scan files stay fixed; only letter text changes.")
    print("This demonstrates numeric claim checking. It is not a blinded, formally independent Part 4 study.")

    # Use the clean profile so the demonstration's only intended discrepancy is
    # the explicit incorrect laboratory value added to the independent-style draft.
    with tempfile.TemporaryDirectory(prefix="medforce-letter-demo-") as temp_name:
        temp_root = Path(temp_name)
        run_dir = temp_root / "run"
        slots = generate_split(run_dir, "smoke", profile_name="clean", limit=1)
        if len(slots) != 1:
            raise RuntimeError(f"Expected one synthetic patient, generated {len(slots)}.")
        print(f"\nGenerated exactly one synthetic smoke-test patient: {slots[0].patient_id}.")

        # A context and letter correspond to one visit. Only visits with observed
        # lab results can support a reliable numeric-contradiction demonstration.
        patient_dir = patient_dirs(run_dir)[0]
        contexts = json.loads(
            (patient_dir / "context" / "contexts.json").read_text(encoding="utf-8")
        )
        bundle = json.loads(
            (patient_dir / "observed_T" / "bundle.json").read_text(encoding="utf-8")
        )
        if len(contexts) != len(bundle["letters"]):
            raise ValueError(f"Context/letter count mismatch for {patient_dir.name}.")

        labs_by_visit: dict[str, list[dict[str, Any]]] = {}
        for lab in bundle["labs"]:
            labs_by_visit.setdefault(lab["visit_id"], []).append(lab)

        analyte_names = {
            "crp": "C-reactive protein",
            "albumin": "albumin",
            "hemoglobin": "haemoglobin",
            "platelets": "platelet count",
        }
        samples: list[dict[str, Any]] = []
        for context, letter in zip(contexts, bundle["letters"], strict=True):
            available_labs = labs_by_visit.get(letter["visit_id"], [])
            if not available_labs:
                continue
            # CRP gives the most familiar example. Fall back to another measured
            # analyte if the visit has no CRP result.
            lab = next(
                (result for result in available_labs if result["analyte"] == "crp"),
                available_labs[0],
            )
            true_value = float(lab["value"])
            # Make the false value far enough from the observed result to be outside
            # normal rounding tolerance, while remaining simple to read in the letter.
            false_value = true_value + max(abs(true_value) * 3, 20)
            sample = {
                "context": context,
                "letter": letter,
                "lab": lab,
                "true_value": true_value,
                "false_value": false_value,
                "context_id": context["context_id"],
                "text": "",
            }
            visit_date = date.fromisoformat(context["visit_date"]).strftime("%d %B %Y")
            lab_date = date.fromisoformat(lab["collected_on"]).strftime("%d %B %Y")
            analyte = analyte_names.get(lab["analyte"], lab["analyte"])
            sample["draft"] = (
                "Dear Colleague,\n"
                f"I reviewed {context['title']} {context['surname']} on {visit_date}.\n"
                f"The laboratory report dated {lab_date} records {analyte} "
                f"{false_value:g} {lab['unit']}.\n"
                "Yours sincerely,\n"
                "Independent clinician"
            )
            sample["text"] = sample["draft"]
            samples.append(sample)

        if not samples:
            raise RuntimeError("The generated patient has no visit with laboratory results to demonstrate.")
        requested = _read_integer(
            f"Patient {patient_dir.name} has {len(samples)} letters with lab results. "
            f"How many would you like to rewrite? (1-{len(samples)}): ",
            1,
            len(samples),
        )
        print(f"\nOne patient selected; {requested} of their letters will be used.")
        edited_samples = samples[:requested]

        letters_path = temp_root / "rewritten_letters.jsonl"

        def write_letter_view() -> dict[str, Any]:
            """Load the selected alternative letters, run the checker, and return its trace."""
            lines = [
                json.dumps(
                    {"context_id": sample["context_id"], "text": sample["text"]},
                    ensure_ascii=False,
                )
                for sample in samples
            ]
            letters_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            ingest_external(run_dir, letters_path, name="I")
            output = check_directory(patient_dir / "observed_I")
            checker_dir = patient_dir / "checker"
            checker_dir.mkdir(exist_ok=True)
            trace_path = checker_dir / "I.json"
            trace_path.write_text(output.model_dump_json(indent=2) + "\n", encoding="utf-8")
            return json.loads(trace_path.read_text(encoding="utf-8"))

        def show_result(sample: dict[str, Any], trace: dict[str, Any], phase: str) -> None:
            """Print the relevant lab-sentence audit and visit-level decision."""
            audit = next(
                (
                    item
                    for item in trace["sentence_audits"]
                    if item["letter_id"] == sample["context_id"]
                    and any(claim["kind"] == "lab_value" for claim in item["claims"])
                ),
                None,
            )
            visit_id = sample["letter"]["visit_id"]
            decision = next(
                item for item in trace["adjudications"] if item["visit_id"] == visit_id
            )
            print(f"\n{phase} — visit {visit_id}:")
            if audit is None:
                print("  No testable lab-value claim was extracted from this letter.")
            else:
                print(f"  Sentence: {audit['text']}")
                print(f"  Sentence status: {audit['status']}")
                print(f"  Why: {audit['rationale']}")
                for evidence in audit["evidence"]:
                    print(
                        f"  Compared with {evidence['view']} result "
                        f"{evidence['source_id']} from {evidence['observed_on']}."
                    )
            print(
                f"  Visit decision: {decision['verdict']}; suspected view: "
                f"{decision['suspected_view'] or 'none'}."
            )
            print(f"  Visit explanation: {decision['rationale']}")

        # First run the paraphrased drafts untouched. This proves that the deliberate
        # lab-value conflict is detectable before the user edits the text.
        original_bundle = json.loads(
            (patient_dir / "observed_T" / "bundle.json").read_text(encoding="utf-8")
        )
        baseline_trace = write_letter_view()
        print("\nINDEPENDENT-STYLE DRAFTS")
        print("These paraphrased letters each contain one deliberately incorrect lab value.")
        print("They are teaching examples written by this demo, not authored by a separate reviewer.")
        for index, sample in enumerate(edited_samples, start=1):
            lab = sample["lab"]
            lab_date = date.fromisoformat(lab["collected_on"]).strftime("%d %B %Y")
            print(f"\n{'=' * 20} DRAFT {index} OF {requested} {'=' * 20}")
            print(f"Visit: {sample['letter']['visit_id']}")
            print(
                f"Observed record: {lab['analyte']} {lab['qualifier']} "
                f"{sample['true_value']:g} {lab['unit']} on {lab_date}."
            )
            print(
                f"Deliberate draft discrepancy: it says {sample['false_value']:g} {lab['unit']} "
                "for that same dated result."
            )
            safe_draft = sample["draft"].encode(
                sys.stdout.encoding or "utf-8", errors="backslashreplace"
            ).decode(sys.stdout.encoding or "utf-8")
            print(f"\n{safe_draft}")
            show_result(sample, baseline_trace, "Checker before your edit")

        # Now ask the user to edit the specific alternate version just shown.
        for index, sample in enumerate(edited_samples, start=1):
            print(f"\n{'=' * 20} EDIT DRAFT {index} OF {requested} {'=' * 20}")
            replacement = _multiline_letter(
                "Edit the independent-style letter above. Enter a single period (.) on its own line when finished:"
            )
            if replacement:
                sample["text"] = replacement
            else:
                print("No changes entered; checking the independent-style draft as shown.")

        final_trace = write_letter_view()

        # Verify that ingesting and checking the alternate letter view never modified
        # the parallel laboratory observations or either the image metadata/PNG files.
        rewritten_bundle = json.loads(
            (patient_dir / "observed_I" / "bundle.json").read_text(encoding="utf-8")
        )
        if original_bundle["labs"] != rewritten_bundle["labs"]:
            raise RuntimeError(f"Blood-test data changed unexpectedly for {patient_dir.name}.")
        if original_bundle["images"] != rewritten_bundle["images"]:
            raise RuntimeError(f"Scan metadata changed unexpectedly for {patient_dir.name}.")
        before_images = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((patient_dir / "observed_T" / "images").glob("*.png"))
        }
        after_images = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((patient_dir / "observed_I" / "images").glob("*.png"))
        }
        if before_images != after_images:
            raise RuntimeError(f"Scan image files changed unexpectedly for {patient_dir.name}.")

        print("\nRESULT AFTER YOUR EDIT")
        for sample in edited_samples:
            show_result(sample, final_trace, "Checker after your edit")
        print(
            "\nInterpretation: contradicted means the checker extracted a clinical lab claim "
            "and found it inconsistent with the dated result. Supported means the edited claim "
            "matches the observed result. If no claim was extracted, the checker cannot compare it."
        )
        print(
            "This demonstrates a capability the checker actually has: checking extracted, "
            "dated numerical lab claims in differently worded letters. It does not show general "
            "understanding of arbitrary paraphrases or treatment decisions."
        )
        print("Verified: labs, scan metadata, and scan image bytes were unchanged.")
        print("No population-level evaluation is reported: this is a one-patient teaching example.")


def _command_parsers() -> dict[str, argparse.ArgumentParser]:
    """Get the existing CLI's command parsers so the wizard stays in sync with its options."""
    from m3v.cli.main import build_parser

    parser = build_parser()
    subcommands = next(
        action
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    )
    return subcommands.choices


def _prompt_for_arguments(
    command: str, parser: argparse.ArgumentParser
) -> list[str]:
    """Ask for every CLI argument in plain language and return the CLI-style argument list."""
    guide = COMMAND_GUIDES[command]
    print(f"\n{command}: {guide['summary']}")
    cli_args: list[str] = []

    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        flag = action.option_strings[0] if action.option_strings else action.dest
        explanation = guide["arguments"].get(flag, action.help or "Value for this option.")

        # Boolean switches have no value after the flag; ask yes/no rather than
        # making the user remember whether a flag is present by default.
        if isinstance(action, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
            default_on = bool(action.default)
            answer = input(
                f"{flag}: {explanation} [{('Y/n' if default_on else 'y/N')}]: "
            ).strip().lower()
            enabled = default_on if not answer else answer in {"y", "yes"}
            if enabled:
                cli_args.append(flag)
            continue

        choices = f" Choices: {', '.join(map(str, action.choices))}." if action.choices else ""
        default = action.default
        if default is argparse.SUPPRESS:
            default = None
        required = bool(getattr(action, "required", False))
        default_hint = f" [default: {default}]" if default is not None else ""
        optional_hint = "" if required else " (press Enter to skip)"

        while True:
            raw = input(
                f"{flag}: {explanation}{choices}{default_hint}{optional_hint}: "
            ).strip()
            if not raw:
                if default is not None:
                    raw = str(default)
                elif required:
                    print("This value is required.")
                    continue
                else:
                    break
            if action.choices and raw not in {str(value) for value in action.choices}:
                print(f"Choose one of: {', '.join(map(str, action.choices))}.")
                continue
            break

        if not raw:
            continue

        # Repeatable flags such as --set and --force accept comma-separated entries.
        # Options taking multiple values (such as --params) accept space-separated text.
        if action.nargs == 0:
            cli_args.append(flag)
        elif isinstance(action, argparse._AppendAction):
            values = shlex.split(raw.replace(",", " "))
            for value in values:
                cli_args.extend((flag, value))
        elif action.nargs in ("*", "+") or isinstance(action.nargs, int):
            cli_args.append(flag)
            cli_args.extend(shlex.split(raw.replace(",", " ")))
        else:
            cli_args.extend((flag, raw))

    return cli_args


def _run_project_command() -> None:
    """Show every registered CLI command and run the selected one using prompted values."""
    from m3v.cli.main import main as cli_main

    parsers = _command_parsers()
    names = list(parsers)
    print("\nPROJECT COMMANDS")
    for index, name in enumerate(names, start=1):
        summary = COMMAND_GUIDES.get(name, {}).get("summary", "Project command.")
        print(f"{index}. {name} - {summary}")
    choice = _read_integer(f"Choose a command (1-{len(names)}): ", 1, len(names))
    command = names[choice - 1]

    if command == "inject":
        print(COMMAND_GUIDES[command]["summary"])
        return

    cli_args = _prompt_for_arguments(command, parsers[command])
    print(f"\nRunning {command}...\n")
    exit_code = cli_main([command, *cli_args])
    print(f"\nCommand finished with exit code {exit_code}.")


def main() -> None:
    """Main numbered menu; no command-line arguments are needed to use this launcher."""
    while True:
        print("\n" + "=" * 68)
        print("MEDFORCE PROJECT LAUNCHER")
        print("=" * 68)
        print("1. Run the scripted offline demo")
        print("2. Try the interactive independent-letter rewrite sandbox")
        print("3. Browse all project commands")
        print("4. Exit")
        choice = _read_integer("Choose an option (1-4): ", 1, 4)

        try:
            if choice == 1:
                from m3v.cli.main import main as cli_main

                cli_main(["demo", "--scenario", "all"])
            elif choice == 2:
                _interactive_letter_rewrite()
            elif choice == 3:
                _run_project_command()
            else:
                print("Goodbye.")
                return
        except KeyboardInterrupt:
            print("\nOperation cancelled by user.")

        input("\nPress Enter to return to the main menu...")


if __name__ == "__main__":
    main()
