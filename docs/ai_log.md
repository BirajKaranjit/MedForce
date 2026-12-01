# AI log (append as errors happen; never reconstruct afterwards)

AI tools used: Claude (design, code and test drafting in chat). Web search for source discovery.
Rule: any fact an AI supplied from memory is an assumption until a source has been read (ledger tag ENGINEERING_ASSUMPTION).

## Where the AI was wrong

1. **2026-11-19/21, dataset sizing (Claude, design phase).** The design proposal said held-out evaluation would be 10 seeds x about 12 patients, about 1,000 letters, while also specifying visit gaps of about 3 months over 3-4 years (about 14 visits per patient, so about 1,700 letters). Caught when asked to lay out how the letters are distributed: re-deriving the counts exposed the inconsistency. Changed: gaps 120 days, 10 patients per seed, about 1,050 held-out letters (ADR-006).
2. **2026-11-21, Part 4 handover (Claude, design phase).** The protocol listed latent trajectories in the bundle for the independent letters author, contradicting the rule that letter generators must not see hidden truth. Caught while writing the clean-room protocol against the brief's letter requirements. Changed: the letters author gets only the visit-context contract; trajectories go only to an optional independent image or lab generator (ADR-007).
3. **2026-11-21, shell scaffolding (Claude, Day 1).** A directory-creation command used brace expansion, which the tool's /bin/sh does not support, creating literal directories named with braces; file writes then failed with "Directory nonexistent". Caught from the error output. Changed: explicit loop.
4. **2026-11-21, ledger typo (Claude, Day 1).** A ledger parameter name contained a Cyrillic letter in place of Latin "e" ("cze"). Caught on review with grep. Changed: ASCII name.
5. **2026-11-21, test expectation (Claude, Day 1).** A test asserted 6 sentences for the sample letters; hand-tracing the splitter rules gave 8. Caught before running the suite. Changed: expectation 8.

6. **Lab-shift test hid the shifts it was meant to find (Claude, checker).** The first step test used the full predictive SD, so albumin shifts of 4 g/L were never significant: 2 of 41 dev lab shifts detected. Caught from the dev evaluation, diagnosed by printing residuals for individual patients. Changed: empirical within-patient SD with a floor (ADR-012); 17/41 on dev, 30/60 held-out.
7. **I first read the low unit-slip detection as a bug (Claude).** Debugging showed it was real: a x0.1 slip on a remission CRP (about 1.5 mg/L) still reads "<1". Changed: an `identifiable` annotation from hidden truth so the report shows both numbers instead of hiding the limit or "fixing" it.
8. **Template letters quoted earlier-visit results without a date (Claude, generator).** 105 sentences were expected "supported" but the checker said "temporally_stale", and the checker was right to. Caught by comparing expected and predicted statuses per sentence kind. Changed: the generator dates results from earlier visits.
9. **Letters were flagged for clinician judgement (Claude, checker).** Contradicted qualitative status claims inflated letter false alarms. Changed: only contradicted lab or imaging claims make a letter faulty (ADR-011).
10. **The lag verdict never fired (Claude, checker).** A 2.5 SD gap rule gave 0 of 16 on dev. Changed to an effect-size rule (ADR-013) and measured the false-lag rate on cells with no lag.
11. **Handover denylist blocked the word "seed" in an instruction (Claude, tooling).** Caught by `test_handover_bundle_is_allow_listed_and_clean`. Changed: denylist keeps identifiers only.
12. **Ran dev tuning as a background job that was killed when the tool call ended (Claude, process).** Caught because the log stayed empty. Changed: tuning is resumable per parameter and runs inside the time limit.

## Other corrections (author of the error not established)

- The brief gave the IDMVAE paper a title that does not match the paper found by search (actual title: Disentanglement of Variations with Multimodal Generative Modeling, ICLR 2026). Not known whether an AI wrote that line. Changed: ledger and research note use the retrieved title.

## Checks that could have shown the AI wrong

- Mutation checks (2026-11-21): (a) adding an import of the faults package to the checker made two import-boundary tests fail; (b) making the checker read a sibling truth file made the byte-identity test fail. Both mutants reverted; suite green.
