# Decision memo: three views of one patient (Crohn's disease, terminal ileum)

All numbers below come from `results/held_out/` (100 patients, 10 seeds, checker frozen on dev data first) and can be regenerated with `make reproduce`. Where something is not done or not verified, this memo says so.

## 1. Disease choice and evidence

I chose **Crohn's disease of the terminal ileum** (adult, anti-TNF-centred treatment). Scored against rheumatoid arthritis of the hand and primary sclerosing cholangitis on six questions (course and response, markers, drawable image, legitimate view disagreement, assay-variability evidence, tractability) it came out 17 / 14 / 13 of 18 (my judgement, `docs/decisions.md` ADR-001). The deciding feature is a **two-part hidden state**: fast, reversible inflammation A and slow, near-irreversible fibrostenotic burden F. Blood markers and the image then disagree for legitimate reasons by construction: inflammation resolves in weeks, the wall lags for months, a stricture stays.

Evidence, honestly graded (`ledger/LEDGER.md`): three statements are **verified**: under anti-TNF, CRP normalises at ~9 weeks and endoscopic healing at ~17 (Srinivasan 2024, Table 1, secondary); the STRIDE-II biomarker targets (same review, Table 2, secondary); and that bromocresol-green albumin reads ~3.5 g/L above bromocresol-purple, more at low albumin and with CRP (Garcia Moreira 2018, primary, abstract only). Publisher pages for CRP kinetics, MRE features and ECCO were blocked to automated access, so those facts stay **labelled assumptions**. All dynamics parameters are assumptions; only the response-time ordering was used to calibrate them. This is a mechanistic simulator, not a validated clinical model.

## 2. The world: one hidden state, three views through explicit rules

State (A, F, drug exposure E) on [0, 1]: `dA = [γ(Amax−A) − κηE·A − κs·S·A]dt + σdW + flare jumps`, `dF = φA(1−F)dt` (F never decreases), with partial response, loss of response and a switch to second-line therapy. Visits are irregular (about 10 per patient over 3 years, extra visits after flares). Each view sees A through its own first-order lag (CRP days, albumin weeks, haemoglobin and the image months).

- **Blood** (CRP, albumin, haemoglobin, platelets): noise, censoring, reporting delay, missing values, laboratory ID, unit formats, a CRP-silent subgroup, and an **assay transition**: a method switch changes albumin by a bias that depends on level and CRP.
- **Image**: a deterministic procedural schematic of the ileal segment: wall thickness from A and F, lumen narrowing and pre-stenotic dilatation from F, oedema brightness and ulcers from A.
- **Letters**: a clinician-knowledge model builds a *public render context* (observed results as of the letter date, copied-forward findings, hedged or asserted opinions, plans) and a renderer writes the letter. Faults propagate as in practice: a lab shift also appears in the letters, so letter-versus-lab agreement alone cannot find it.

Every rule has a ledger entry (source or SOURCED / ASSUMPTION / CHOICE tag, parameters, tests); the ledger refuses a SOURCED tag without a verified source, and a test checks config values against ledger values.

## 3. The checker and what I rejected

It receives only labs, images and letters. Stages: measure each image with classical CV written against the sequence convention, not the generator; a **2-D grid Bayes smoother over (A, F)** with an explicit observation-delay model; **leave-one-view-out predictives**; a rule adjudicator that can abstain; and a deterministic sentence audit (every sentence kept, exactly one of five statuses; opinions, plans and counselling are non-claims). The checker's priors are deliberately coarser than and different from the generator's, so it cannot just learn the generator's equations.

Rejected: a classifier trained on fault labels (learns generator habits, the failure the brief names); S2MLVM- or IDMVAE-style latent models (representation learning on static samples; I borrowed three ideas only: shared / view-specific / nuisance decomposition, modality dominance, and identifiability, but neither paper addresses temporal state estimation or fault-versus-lag); an LLM judge (non-deterministic, no calibrated uncertainty); a particle filter (not needed).

**Fault versus change.** A lagging image is judged by whether the observation is better explained once its delay is modelled; a lab fault is a step in one marker's residual at a change of laboratory (patient offsets cancel); an image fault is an artefact or wrong-region score, or a disagreement not explained by delay or fibrosis; fibrosis the blood cannot see gives *different dimension*, not a fault.

## 4. Results (held-out, frozen checker, Wilson 95% intervals)

| Fault | Caught | |
|---|---|---|
| Wrong number in a letter | 60/64 = 0.94 (0.85–0.98) | by size: <30% 8/9, 30–100% 33/36, ≥100% 19/19 |
| Lab measures differently | 30/60 = 0.50 (0.38–0.62) | albumin method switch 25/31; CRP unit slip 5/13; **haemoglobin offset 0/16** |
| Image artefact | 39/42 = 0.93 (0.81–0.98) | all 3 misses are subtle dropouts (severity 0.05–0.07) |
| Wrong anatomical region | 14/14 = 1.00 (0.78–1.00) | |
| **All faults** | **143/180 = 0.79 (0.73–0.85)** | mean over seeds 0.79 ± 0.10 |

**False alarms** (the central metric): 7 of 1,949 cells with no fault (0.4%), and 1 of 244 cells inside genuine-change windows (flare, response, persistent stricture); cell precision 274/281. **All seven are one event**: a single patient whose benign laboratory change (same method, new laboratory) produced a CRP residual step (z = −3.4) near the reporting limit, so that patient's labs stayed flagged for seven visits. Across the 28 held-out patients with a benign laboratory change, that is 1 false alarm event. Genuine lag: of 9 image cells that truly lagged, 6 were labelled *lagging*, 3 *ok*, none *fault*; on 349 cells with no real lag, none was called lagging. State estimation: A RMSE 0.069 with 99% interval coverage (mean width 0.36); F is barely identifiable (intervals wide, 100% coverage). Letters: 14,664 sentences, all accounted for; 99.9% agree with what the template meant; 90% of stale copy-forwards recognised; 100% of non-claims kept unverifiable; abstention 1.5%.

**Failures, classified automatically** (`results/held_out/failures_T.jsonl`): 30 lab shifts below detectability, 4 small proportional letter errors, 3 subtle artefacts, and the 7 cells of the one false-alarm event above (6 tagged benign quirk, 1 also inside a flare window). Detection of a haemoglobin shift of 4–10 g/L is impossible by design: the marker's own noise is larger. A CRP unit slip is invisible while CRP is below ~3 mg/L; counting only identifiable shifts, lab detection is 30/53. **Sample sizes are inadequate for some strata** (wrong region n=14, artefacts 42, lab shifts 60, letter errors 64, against the ≥100 I aimed for); intervals are reported and claims softened accordingly. The dev split (tuning data) looks better and should not be quoted.

## 5. Worked example: a disagreement that is not a fault

Patient `P24f75c82`, visit V08 (12 Dec 2024). CRP rose from 1.1 mg/L (Oct) to 22 mg/L and albumin fell 45 → 39 g/L, but the MRE at V08 still showed the earlier quiet state. Checker: estimated activity 0.45 [0.20–0.65], verdict **lagging_change (image)**, no fault, "image reflects an earlier disease state; consistent once observation delay is modelled", suggested a repeat scan in about three months. Truth (evaluator only): a flare of size 0.63 occurred 10 days before the scan (true A 0.66), while the wall reflects lagged activity 0.23. **Correct.** By V09 CRP was 3.2 mg/L and by V10 <1 mg/L, as a genuine flare would. A caught shift for contrast: `P0e76d1a3`, V07, albumin fell 4.2 g/L (z = −4.1) at the change of laboratory while CRP and image did not move; flagged labs from the change onward; truth was an albumin method switch (`results/held_out/examples.md`, first match in sorted order, not hand-picked).

## 6. Part 4 (independent second view): built, not yet run

I built the tooling but **cannot be the independent author**: I wrote the generator and checker, so an independent view must come from an isolated author. `m3v handover` writes an allow-listed bundle (clinical spec, schemas, two hand-written toy contexts; no code, prompts, seeds, parameters, example letters or checker design); the checker is frozen and hashed first and evaluated once on the returned renderer's letters; provenance is recorded and the report labels the result "NOT PART 4 EVIDENCE" until it exists (`docs/part4_protocol.md`). A stand-in renderer exists only to test the harness. **So this memo makes no Part 4 claim.** When run it can show robustness to one alternative wording and structure; it cannot show clinical validity, nor independence of the facts a letter may contain (both views share the context contract).

## 7. Limits and next steps

Synthetic data, one author for generator and checker (shared structural assumptions such as first-order lags), a schematic image (artefact detection is easier than on real MRI) and template-written letters make every letter-extraction number optimistic. The assignment asks for LLM-written letters: the local-model renderer, record/replay cache and validator are built and tested with a fake model, but the model run needs hardware I did not have; those letters (stratum H) and the independent letters (stratum I) are the next two runs. Next: read the blocked primary sources and replace assumptions; a Hb-specific plausibility prior; a CRP-in-remission treatment of lab-change steps (the benign-change false alarm); a larger evaluation to reach ≥100 events per fault type.
