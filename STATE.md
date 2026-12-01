# STATE (overwrite each session)

**Updated:** 2026-12-01. **Status:** implementation complete and core submission artifacts tested; two external author/model runs remain, plus primary-source verification. **Last check:** ruff clean, mypy --strict clean (58 files), 156 tests passing, ledger-check and trace-check 0 problems.

## Done
Simulator (calibrated to the sourced 9 vs 17 week response times), lab/image/letter views, fault injection with profiles and forced faults, the checker (image CV, delay-aware grid smoother, leave-one-view-out adjudication, deterministic sentence audit with five statuses), evaluator (matching rules, Wilson intervals, per-seed spread, automatic failure taxonomy), dev-only tuning and freeze (thresholds, model and checker code hashed), held-out evaluation done once, Part 4 tooling, LLM record/replay and local-model renderer (tested with a fake model), CLI, scripted demos, memo, ledger, AI log, readout guide, Dockerfile.

Held-out headline (`results/held_out/report_T.md`): 143/180 faults caught; 7 false alarms in 1,949 clean cells (all one event); lab shifts 30/60; Hb shifts 0/16 (undetectable by design).

## Needs the author
1. **Part 4 independent renderer**: follow `docs/part4_protocol.md` (another AI session writes it from `handover/` only). Until then reports say "NOT PART 4 EVIDENCE".
2. **Model-written letters (stratum H)** on a machine with a local Hugging Face model: commands at end of `docs/part4_protocol.md`; commit `artifacts/llm_cache/`.
3. Optional: read blocked primary sources and promote assumptions to SOURCED_RULE in the ledger (the ledger refuses the tag without verification).
4. Create and tag the submission commit if the repository changes after this baseline.

## Rules to keep
Do not change `src/m3v/checker`, `src/m3v/observed`, `configs/checker_*.yaml` after freezing without re-tuning on dev and re-freezing; held-out evaluation refuses otherwise.
