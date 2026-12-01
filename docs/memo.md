# Decision memo: three views of one patient

## 1. How I approached the problem

I used Claude as a coding and drafting collaborator, not as an authority. I chose the requirements, disease, design boundaries, evidence rules and acceptance criteria. For every factual claim, I required a source or labelled it as an assumption; for every implementation change, I ran tests and reviewed the diff. The clearest limits in the project came from my own decisions: the world is a synthetic mechanistic model, and the evidence is not a clinical validation.

Where Claude proposed an initial implementation, I checked it against the assignment and the project invariants. It was especially useful for generating scaffolding and test ideas, while I directed the architecture and caught arithmetic, clean-room, leakage and test weaknesses. The resulting process and specific corrections are documented in `docs/ai_log.md`.

All headline Part 3 numbers below come from `results/held_out/` after the checker was frozen on dev data. They can be regenerated with `make reproduce`. Anything not run or verified is stated explicitly rather than presented as evidence.

## 2. Disease and evidence

I chose **Crohn's disease of the terminal ileum** for an adult anti-TNF-centred treatment course. I scored it against rheumatoid arthritis of the hand and primary sclerosing cholangitis against six criteria: time course, blood markers, drawable imaging findings, legitimate view disagreement, assay evidence and tractability. The choices scored 17 / 14 / 13 of 18 in my judgement (`docs/decisions.md`, ADR-001). I made this choice because terminal ileal Crohn's disease naturally supports a two-part hidden state:

- **A:** fast, reversible inflammatory activity.
- **F:** slower, largely persistent fibrostenotic burden.

This gives legitimate disagreement. Inflammation can improve in weeks while an image and persistent stricture can lag or remain abnormal.

My evidence ledger is deliberately strict. Three facts are verified: the response-time ordering in anti-TNF treatment (CRP at about 9 weeks and endoscopic healing at about 17 weeks), STRIDE-II biomarker targets, and the approximate bromocresol-green versus bromocresol-purple albumin bias. However, the detailed dynamics, most coefficients, flare rates and view noise are engineering assumptions. I used only the verified response-time ordering to calibrate the generic dynamics. I therefore treat this as a mechanistic synthetic simulator, not a validated clinical model.

## 3. How I built the world and three views

I built one hidden state `(A, F, drug exposure E)`, with explicit first-order dynamics and irreversible fibrosis. Visits are irregular, drug response is partial, and loss of response can trigger a second-line switch. I kept the state transition, fault manifest and views separate so faults are truth-side observations, not an input to the checker.

- **Blood:** I generated CRP, albumin, haemoglobin and platelets with marker-specific lags, noise, censoring, missing values, laboratories and unit formats. A laboratory transition can produce a persistent method shift.
- **Image:** I created a procedural MRE-style schematic. Wall thickness depends on A and F, lumen narrowing and dilatation depend on F, while oedema and ulcers respond to A.
- **Letters:** I built a public render context containing only observations available to the letter renderer. It carries earlier findings, opinions, plans and uncertainty. Template and optional model renderers turn that context into letters. Letter faults are planted in the public facts, while opinions and counselling remain non-claims.

Claude helped draft the initial parameter structures and generator code, but I directed the separation of hidden truth, public observations and evaluator truth. I also required a rule/source ledger and a test that config values match ledger values.

## 4. Checker design and rejected approaches

The checker receives only labs, images and letters. It:

1. measures the image by classical image features rather than reading generator internals;
2. estimates A and F on a coarser grid with an explicit observation-delay model;
3. computes leave-one-view-out predictions;
4. adjudicates findings and may abstain;
5. audits every clinic-letter sentence into exactly one status, including supported, contradicted, stale, partially supported or unverifiable/non-claim.

I rejected a fault-label classifier because it would learn the generator's fault implementation rather than explain observations. I rejected static latent multimodal models because they do not model temporal disease state and fault-versus-lag. I rejected an LLM judge because it would be non-deterministic and difficult to calibrate. I kept a Bayesian grid estimator and ruled-based adjudication because uncertainty and abstention are inspectable.

My distinction rules are explicit:

- a genuinely lagging image is compared with delay-aware predictions;
- a lab fault is a persistent residual step at a laboratory change;
- an image fault is an artefact or wrong-region result not explained by the state or delay;
- fibrosis invisible to blood is a different dimension, not disagreement caused by fault.

## 5. Held-out results

The frozen held-out result was 143/180 faults caught (79%, Wilson 95% 73–85%). Detection by category:

| Fault | Caught |
|---|---|
| Wrong letter number | 60/64 |
| Lab shift | 30/60 |
| Image artefact | 39/42 |
| Wrong anatomical region | 14/14 |

There were 7 false alarms in 1,949 clean cells. All occurred during one patient event: a benign laboratory change followed by a CRP residual step close to the reporting limit. Genuine-change cells had 1 false alarm in 244. The strong-lag result was 6/9 labelled lagging, 3/9 okay and 0/9 faulty; 349 cells without real lag produced no lag verdict.

State estimation gave A RMSE 0.069 and wide but conservative uncertainty. F was barely identifiable. The template-letter audit accounted for every sentence and detected 90% of stale copy-forwards; opinions, plans and counselling were kept unverifiable rather than falsely contradicted.

I reported failures instead of hiding them:

- haemoglobin shifts of 4–10 g/L were not detectable by the marker's own noise;
- CRP unit slips below the reporting threshold were effectively invisible;
- subtle image dropouts and small letter-number errors were sometimes missed;
- small strata made some estimates uncertain;
- the template-letter result is not a substitute for model-generated or independent letters.

## 6. Worked example

Patient `P24f75c82`, visit V08. CRP rose from 1.1 mg/L to 22 mg/L and albumin fell 45 to 39 g/L, while MRE still showed the previous quiet state. My checker estimated activity 0.45 [0.20–0.65] and returned `lagging_change (image)`, with no fault. The evaluator knew that a flare occurred ten days before the scan: true A was 0.66, but the wall reflected lagged activity about 0.23. The conclusion was correct. This visit demonstrates that I modelled disagreement rather than treating it as a fault by default.

For contrast, at `P0e76d1a3` V07, albumin fell 4.2 g/L (z = -4.1) after a laboratory change while CRP and image stayed stable. The checker labelled the lab view faulty. The truth was an albumin method switch, so that result was correct.

## 7. Part 4 and next work

I built the clean-room Part 4 tooling, but I did not claim independent evidence. The bundle contains only public visit-context and output contracts. The stand-in renderer is for testing the handover and ingestion harness, not an independent second author. A genuine independent run requires a separate author/model, provenance and a one-time evaluation of the frozen checker.

Claude and I also built an optional local-Hugging-Face letter path and replay cache, but I have not claimed model-written-letter evidence until real hardware outputs and cached evidence are committed. The current submission therefore makes no clinical or Part 4 claim beyond what is saved in `results/held_out/`.

My next steps would be to read the blocked primary sources, improve the haemoglobin and remission-CRP priors, reduce the benign-change false alarm, and evaluate at least 100 events per fault stratum. Before submission I would also run the genuine independent author and model-letter stages if hardware and an isolated author are available.
