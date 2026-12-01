# Decision log (append-only)

Format: ID, date, decision, alternatives, evidence tag. Evidence: [V] verified, [M] memory, [A] assumption.

These decisions are mine and document my engineering judgment. Claude was used to draft alternatives and implementations, but I chose the disease, boundaries, evidence status, rejected approaches, thresholds and freeze discipline. AI errors and their corrections are logged separately in `docs/ai_log.md`.

**ADR-001 (2026-11-20) Disease.** Crohn's disease of the terminal ileum (Montreal L1), adult, anti-TNF-centred treatment. Alternatives scored: rheumatoid arthritis of the hand, primary sclerosing cholangitis (design doc section 5). Status: confirmed by the author, subject to primary-source verification (partial, see docs/research_note.md). Fallback trigger: if four blood markers cannot be sourced, switch to rheumatoid arthritis.

**ADR-002 (2026-11-20) Hidden state.** Inflammatory activity A, fibrostenotic burden F, drug exposure E, all on [0, 1]. F never decreases. Views see A through per-view first-order lags; image features load on both A and F. [A]

**ADR-003 (2026-11-20) Checker.** Per-view parsers, 2-D grid forward-backward smoother over (A, F), leave-one-view-out predictive checks, rule adjudicator with abstention. The checker's dynamics prior is coarser than the generator's. Rejected: end-to-end classifier on fault labels, S2MLVM/IDMVAE-style latent models, LLM-as-judge, particle filter (revisit only on a measured failure).

**ADR-004 (2026-11-21) Unit of analysis.** Cell = (visit, view). A fault is detected if its view is flagged at its onset visit or up to one visit after. Clarification of the approved wording "within plus or minus 1 visit": a flag before onset is a false alarm because the fault did not yet exist. Flags on active cells beyond the window are repeat flags. All other flags are false alarms, broken down by cell tag (genuine-change types). Implemented in src/m3v/evaluator/matching.py.

**ADR-005 (2026-11-20) No paid APIs, provider-agnostic.** Core runs with no keys, network or model downloads. Letters: deterministic templates by default; optional local Hugging Face model for realistic letters and claim extraction, with every call recorded for replay. Settings come from M3V_* environment variables. A committed local-model letter subset is part of the submission because the assignment asks for LLM-written letters.

**ADR-006 (2026-11-21) Dataset layout.** Letters equal visits; mean gap 120 days over about 3 years gives roughly 10-11 per patient. Dev: seeds 0-9 x 6 patients (about 630 letters). Held-out: seeds 100-109 x 10 patients (about 1,050 letters), reporting only. Smoke: 3 patients. Local-model letters for about 30 patients; independent renderer on all 100 held-out patients. Corrects the v0.1 arithmetic (see ai_log.md).

**ADR-007 (2026-11-21) Part 4 clean-room protocol.** Independent letters renderer authored in an isolated session from an allow-list bundle (clinical spec, sources, visit-context schema, output schema). No code, prompts, seeds, parameters, example letters, checker design, or latent state. Checker frozen by git tag before the independent letters are run; evaluated once; later changes labelled post hoc.

**ADR-008 (2026-11-21) Ledger enforcement.** SOURCED_RULE requires a source and a verified status; recalled or snippet-only facts are ENGINEERING_ASSUMPTION with candidate sources. Config parameters must name a ledger rule and match its recorded value (drift check).

**ADR-009 (2026-11-21) Leakage architecture.** Four stages (sim, views and faults, checker, evaluator). Checker may import only m3v.observed, m3v.checker, m3v.config, m3v.llm, directly or transitively, and may not import dynamically. Observed directories are allow-listed (bundle.json and images/*.png), scanned for forbidden tokens, PNG metadata and planted canaries. Output must be byte-identical when hidden data changes.

**ADR-010 (2026-11-21) Seeds.** Tune on dev seeds, freeze thresholds with a git tag, report only on held-out seeds, run Part 4 once.

**ADR-011 (2026-11-21) Sentence status precedence.** For a sentence with several claims: contradicted > temporally_stale > all supported = supported > some supported = partially_supported > unverifiable. Qualitative status claims and symptoms never make a letter "faulty": only contradicted lab or imaging claims do, because a clinician's judgement may legitimately differ from the estimate. Undated claims that match an older observation but not the current one are temporally_stale; correctly dated copies are supported.

**ADR-012 (2026-11-21) Lab shift detection.** A shift is tested only at a change of laboratory: difference of leave-one-view-out residual means after versus before, with an empirical within-patient SD floored at half the predictive SD, so patient offsets cancel. Unit slips of CRP are only identifiable while CRP is clearly above the reporting limit; the evaluator reports detection with and without that restriction.

**ADR-013 (2026-11-21) Lag adjudication.** Lagging is declared by effect size (the lagged and unlagged predictions differ by at least `lag_sep` SD and the observation sits nearer the lagged one by at least `lag_gain` SD), because requiring a 2.5 SD gap never fired. Chosen on dev (0.25/0.25: 6/16 strong-lag cells labelled lagging, 1/203 false lag labels).

**ADR-014 (2026-11-21) Freeze scope.** `m3v freeze` hashes the thresholds, the checker model and the checker and observed-schema source. Held-out evaluation refuses to run on mismatch. A cosmetic or typing change to checker code requires re-freezing with the dev results shown identical before and after (done once, after a robustness fix for tiny images and a typing clean-up); the held-out data had not been evaluated at that point.

**ADR-015 (2026-11-21) What was not done.** The genuine independent Part 4 renderer run needs an isolated author; model-written letters need suitable local hardware and a pinned model; blocked primary sources still need full verification. Docker build and run were subsequently validated on 2026-12-01. Stand-in renderer output is harness evidence, not independent evidence.
