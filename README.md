# m3v: one hidden patient, three views

**m3v** is a synthetic medical consistency-checking system for Crohn's disease of the terminal ileum. I used Claude as a coding and drafting collaborator while directing the disease choice, architecture, evidence rules and engineering judgments. It creates one hidden disease state, derives three observable views from it, injects both faults and genuine disease changes, and asks an observed-data-only checker to explain disagreements.

The repository contains a complete demonstration, held-out evaluation, source ledger, fault-injection framework, leakage tests, independent-letter handover tooling and a Docker entry point.

> **Important:** This is a synthetic research exercise, not a clinical diagnostic system. It must not be used for patient care.

## What the project does

The hidden state has:

- **A** — inflammatory activity
- **F** — fibrostenotic burden

That state produces three views:

1. **Blood results** — CRP, albumin, haemoglobin, platelets, units, laboratory IDs and timing quirks.
2. **Schematic MRE** — wall thickness, oedema, ulcers, stricture and pre-stenotic dilatation.
3. **Clinic letters** — observations, copied-forward findings, opinions and plans.

Truth-side fault injection can alter one view. The checker receives only the closed observed data and must distinguish:

- genuine disease change with delayed observation,
- benign data or reporting quirks,
- a fault confined to one view,
- insufficient evidence.

Every rule is documented in `ledger/LEDGER.md` and `ledger/ledger.yaml`.

## Repository guide

| Path | Purpose |
|---|---|
| `docs/memo.md` | Decision memo: disease choice, architecture, results, failures and next steps |
| `ledger/LEDGER.md` | Human-readable rule and source ledger |
| `ledger/ledger.yaml` | Machine-readable ledger, parameters and verification tags |
| `docs/ai_log.md` | AI usage and places where AI output was wrong and caught |
| `docs/readout_guide.md` | Live-readout walkthrough |
| `configs/` | Patient presets, fault profiles, split seeds, checker model and thresholds |
| `src/m3v/sim/` | Hidden-state dynamics and visit scheduling |
| `src/m3v/views/` | Blood, schematic image and letter generators |
| `src/m3v/faults/` | Fault manifest and truth-side injection |
| `src/m3v/checker/` | Measurement, estimation, adjudication and sentence auditing |
| `src/m3v/evaluator/` | Matching, metrics, Wilson intervals and failure classification |
| `src/m3v/observed/` | Closed observed-data schema and leakage guard |
| `src/m3v/independent.py` | Clean-room Part 4 handover, ingestion and provenance |
| `results/held_out/` | Frozen held-out report, metrics, examples and failures |
| `tests/unit/` | Unit and end-to-end tests |
| `tests/leakage/` | Closed-observation and leakage/mutation tests |
| `artifacts/llm_cache/` | Saved model request/response records for replay |

## Requirements

- Python 3.10 or newer
- Windows, Linux or macOS
- Docker, only for the container workflow
- Optional: enough RAM/VRAM for a local Hugging Face model

The normal setup is fully offline: it does not require API keys, model downloads or network access after dependencies are installed.

## Setup

### Windows PowerShell

```powershell
cd C:\path\to\MedForce-Main
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.lock
python -m pip install -e .
```

### Linux or macOS

```bash
cd /path/to/MedForce-Main
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.lock
python -m pip install -e .
```

`requirements.lock` contains dependencies needed for the normal project, tests and offline replay. Local-model packages are separate in `requirements-hf.lock`, because they are large and are not needed for the default demo.

Optional local Hugging Face setup:

```powershell
python -m pip install -r requirements-hf.lock
```

Or:

```powershell
python -m pip install -e ".[hf]"
```

## Working configuration

A `.env` file is supported for optional machine-specific settings:

```dotenv
M3V_RENDERER=template
M3V_EXTRACTOR=rules
M3V_LLM_MODE=replay
M3V_HF_DEVICE=cpu
M3V_HF_MAX_NEW_TOKENS=120
M3V_HF_MAX_TIME_S=12
```

The project loads `.env` automatically. Real process environment variables override `.env` values. `.env` is ignored by Git and should not contain credentials.

For offline replay, leave model fields unset. Do not put `FULL-COMMIT-HASH` or `YOUR-MODEL-ID` in a real configuration.

## Run the demo

```powershell
m3v demo --scenario all
```

Equivalent Python invocation:

```powershell
python -m m3v.cli.main demo --scenario all
```

The demo runs:

- `clean` — benign quirks; no view should be marked faulty
- `wrong-letter` — a clinic letter contradicts a lab result
- `lab-shift` — a laboratory assay change persists in the labs
- `flare-lag` — genuine disease change while the MRE is still catching up

Example output meanings:

- `verdict=agree` — observed views are consistent under the checker model
- `lagging_change` — one view is lagging because disease changed
- `view_fault` — a finding is better explained by a fault in that view
- `insufficient_evidence` — the checker lacks enough evidence to decide
- `A_est` — estimated inflammatory activity from 0 to 1, with a 95% interval
- `suspect=labs|image|letter` — the view the checker considers faulty

A final line such as `flagged views: none (expected none)` means the scenario behaved as designed.

## Run tests and checks

```powershell
python -m pytest -q
python -m ruff check src tests
python -m mypy
python -m m3v.cli.main ledger-check
python -m m3v.cli.main trace-check
```

Run the common checks together:

```powershell
make check
```

## Generate and evaluate a cohort

```powershell
m3v simulate --split dev --out runs/dev
m3v check-run --run-dir runs/dev
m3v evaluate --run-dir runs/dev
m3v report --run-dir runs/dev --rendering T
```

To regenerate and compare the saved held-out result:

```powershell
make reproduce
```

Docker runs the offline demo by default:

```powershell
docker build -t m3v .
docker run --rm -it --mount "type=bind,source=$($PWD.Path),target=/app" m3v
```

The container opens `main.py`'s numbered interactive menu. Choose the offline demo,
the letter-rewrite sandbox, or browse project commands and answer their prompts; you
do not need to type the `m3v` command syntax yourself. `-it` keeps the menu interactive,
and the bind mount makes generated files and reports persist in the project folder.

## Interpreting evaluation output

The held-out report is `results/held_out/report_T.md`; the saved summary is `results/held_out/summary_T.json`.

Important metrics:

- **Detection** — percentage of planted faults identified
- **False alarms** — clean observed cells incorrectly marked faulty
- **False alarms on genuine-change cells** — flags while disease is genuinely changing
- **Cell precision** — real faults divided by raised fault flags
- **A RMSE** — error of estimated inflammatory activity
- **95% coverage** — whether hidden activity/fibrosis values fall inside reported intervals
- **F estimates** — fibrosis is weakly identifiable and may have wide intervals
- **Sentence status accuracy** — whether letter claims are copied, contradicted, stale or unverifiable correctly
- **Failure taxonomy** — why missed faults or false alarms occurred

Held-out validation is protected: changing frozen thresholds, the checker model or checker code makes `--held-out` evaluation refuse to run. This prevents tuning against held-out data.

## Existing held-out headline

From `results/held_out/report_T.md`:

- 143 of 180 planted faults were caught.
- 7 false alarms occurred in 1,949 clean cells.
- All 7 false alarms belonged to one benign laboratory-change event.
- 30 of 60 laboratory shifts, 39 of 42 image artefacts and 60 of 64 letter-number faults were caught.
- 1 of 244 cells inside genuine-change windows had a false alarm.
- Haemoglobin shifts and some remission CRP unit slips are below the system's designed detectability.
- Fibrosis is weakly identifiable and requires wide-interval interpretation.

These are synthetic-data results, not clinical performance estimates.

## Independent Part 4 letters

Clean-room handover tooling is included, but a genuine independent run requires real provenance.

```powershell
m3v handover --out handover
m3v simulate --split held_out --out runs/held_part4
m3v export-contexts --run-dir runs/held_part4 --out contexts.jsonl
```

Send `handover/` and `contexts.jsonl` to the independent author. Send no hidden truth, source code, seeds or checker design.

Simulation already creates the built-in template letters (`observed_T`). `generate-views`
is an optional later step that adds a second set of letters from another renderer. For an
external renderer, run its Python script first to turn exported contexts into a letters
JSON Lines file; pass that JSONL output to `--letters`, not the renderer script itself:

```powershell
m3v generate-views --run-dir runs/held_part4 --renderer external_file --letters independent_letters.jsonl --name I
m3v check-run --run-dir runs/held_part4 --rendering I
m3v evaluate --run-dir runs/held_part4 --rendering I --held-out
m3v report --run-dir runs/held_part4 --rendering I
```

Record provenance:

```powershell
m3v provenance --bundle-dir handover --author "Independent author" --model "Model or person name" --transcript independent_view/external/transcript.txt --renderer independent_view/external/renderer.py --out independent_view/provenance.json
```

A stand-in or placeholder run is reported as **NOT PART 4 EVIDENCE**.

## Optional local Hugging Face model letters

This is not required for the offline demo or replay.

Requirements:

- `requirements-hf.lock` dependencies
- Enough RAM or VRAM for the chosen model
- A Hugging Face model ID
- A full pinned model revision commit SHA
- Optional authentication only if the selected model requires it

Example configuration:

```dotenv
M3V_RENDERER=hf_local
M3V_EXTRACTOR=rules
M3V_LLM_MODE=live
M3V_HF_MODEL=microsoft/Phi-3-mini-4k-instruct
M3V_HF_REVISION=FULL-COMMIT-HASH
M3V_HF_DEVICE=cpu
```

`FULL-COMMIT-HASH` must be a complete commit hash for the model. It is not `main`, a tag or a short hash.

Generate and cache model-written letters:

```powershell
m3v generate-views --run-dir runs/held --renderer hf_local --name H --patients 30 --cache artifacts/llm_cache --mode record
m3v check-run --run-dir runs/held --rendering H
m3v evaluate --run-dir runs/held --rendering H --held-out
m3v report --run-dir runs/held --rendering H
```

Replay without the model or key:

```powershell
m3v replay --run-dir runs/held --patients 30 --cache artifacts/llm_cache
```

## Submission status

The core implementation, held-out template-letter evidence, tests, ledger, Docker container and offline replay are complete.

The genuine independent-author Part 4 run and genuine model-written letter run are not yet clinical evidence until their contexts, provenance, caches and evaluation reports exist. Existing stand-in or placeholder provenance must not be described as an independent result.

Start with:

- `docs/memo.md`
- `ledger/LEDGER.md`
- `docs/ai_log.md`
- `docs/readout_guide.md`
- `STATE.md`
