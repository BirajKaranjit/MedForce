# Part 4: independent second view: protocol and exact commands

**Status: built, not run.** The independent letters renderer must be written by an isolated author. This repository cannot do that itself: its generator and checker were written by the same author. Until the steps below are done, reports label the result "NOT PART 4 EVIDENCE".

## What is independent, what is shared
Independent: wording, structure, rounding and abbreviation conventions, how copy-forward and opinions are phrased. Shared: the visit-context contract, so the clinical content of each letter is the same by design. Limits: it shows robustness to one alternative writing process; it does not show clinical validity or independence of which facts a letter may contain.

## Steps
1. `m3v handover --out handover` builds the allow-listed bundle (`README_FOR_AUTHOR.md`, `PROMPT.md`, two JSON schemas, two hand-written toy contexts, `MANIFEST.json` with SHA-256s). It contains no code, prompts, seeds, parameter values, example letters, checker design or hidden state; a denylist test enforces this.
2. Open a **fresh session of a different AI** (a free chat assistant is fine; nothing from that provider enters the repository). Give it only the files in `handover/` and `PROMPT.md`. Save its complete reply as `independent_view/external/transcript.txt` and its program as `independent_view/external/renderer.py` (standard library only). If no other AI is available: a fresh isolated session of the same model, or write it yourself from the contract alone, and say that it is weaker.
3. `m3v provenance --bundle-dir handover --author "<who>" --model "<which AI>" --transcript independent_view/external/transcript.txt --renderer independent_view/external/renderer.py` (refuses if the transcript mentions generator or checker identifiers).
4. Do not look at the renderer's letters or tune anything. The checker is already frozen (`configs/frozen.json`).
5. `m3v simulate --split held_out --out runs/held` (same patients as `results/held_out`), then `m3v export-contexts --run-dir runs/held --out runs/held/contexts.jsonl` (public contexts only), then `python independent_view/external/renderer.py --contexts runs/held/contexts.jsonl --out runs/held/letters_I.jsonl`.
6. `m3v generate-views --run-dir runs/held --renderer external_file --letters runs/held/letters_I.jsonl --name I` (letters whose required numbers the author altered or dropped are listed in `runs/held/ingest_I.json`).
7. `m3v check-run --run-dir runs/held --rendering I && m3v evaluate --run-dir runs/held --rendering I --held-out && m3v report --run-dir runs/held --rendering I`.
8. Report the gap against template letters (rendering T) with intervals, the new failure modes, and what this cannot prove. Any later change to the checker is post hoc and must be reported with before and after numbers.

`independent_view/stand_in_renderer.py` exists only to test steps 5–7 and must never be reported as Part 4.

# Optional: model-written letters (stratum H) on your machine
```
pip install torch transformers
export M3V_HF_MODEL=<hugging-face-model-id> M3V_HF_REVISION=<pinned-revision-hash> M3V_HF_DEVICE=cpu
m3v simulate --split held_out --out runs/held
m3v generate-views --run-dir runs/held --renderer hf_local --mode record --patients 25 --cache artifacts/llm_cache --name H
m3v check-run --run-dir runs/held --rendering H && m3v evaluate --run-dir runs/held --rendering H --held-out
```
Every prompt and raw output is stored in `artifacts/llm_cache`; commit that folder, and `m3v replay --run-dir runs/held --patients 25` rebuilds the same letters later with no model and no key. A rough estimate (not measured): about 260 letters × 300 tokens, a few hours on a CPU. Letters that drop or alter a required number are rejected and counted, never silently accepted.
