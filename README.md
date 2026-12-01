# m3v: three views of one patient

Synthetic Crohn's disease (terminal ileum) patients with a hidden disease state and three views (a schematic MRE-style image, four blood markers, clinic letters), a consistency checker that never sees the hidden state, fault injection mixed with genuine disease change, multi-seed evaluation with honest failure reporting, and tooling for an independent second view. MedForce AI Engineer take-home.

**Start with `docs/memo.md`** (decision memo), then `ledger/LEDGER.md` (rule and source ledger), `docs/ai_log.md`, and `docs/readout_guide.md`.

```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock && pip install -e .
make check        # ruff, mypy --strict, ~160 tests, ledger-check, trace-check
make demo         # four scripted scenarios, offline, seconds
make reproduce    # regenerate dev + held-out from seeds and compare with results/held_out
docker build -t m3v . && docker run --rm m3v     # validated: Docker Desktop build and run pass
```

No API key, network access or model download is needed for simulation, checking, evaluation, offline replay or the demos. Optional switches for a local model are in `.env.example`.

## What is where
| Path | Contents |
|---|---|
| `src/m3v/sim`, `views`, `faults`, `generate` | hidden-state simulator, the three views, fault injection (truth side) |
| `src/m3v/observed` | closed observed-data schema and leakage guard (the only data the checker sees) |
| `src/m3v/checker` | image measurement, grid smoother, adjudicator, letter audit |
| `src/m3v/evaluator`, `orchestrate.py` | matching rules, metrics, dev-only tuning, freeze, held-out evaluation |
| `src/m3v/llm`, `views/letters/hf_renderer.py`, `independent.py` | model access with record/replay; Part 4 handover and ingestion |
| `configs/` | patient preset, fault profiles, checker model and thresholds, splits, demos |
| `ledger/` | `ledger.yaml` (machine-readable) and `LEDGER.md` (human-readable) |
| `results/` | dev and held-out reports, per-seed JSON, failures, examples, frozen record |
| `tests/unit`, `tests/leakage` | unit, property, end-to-end and leakage tests (including mutation checks) |

## Honest status
Done and tested: everything above. **Not done:** independent Part 4 author run and model-written letter run on hardware; blocked primary sources remain documented. `STATE.md` lists exactly what remains.
