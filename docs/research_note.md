# Research note (Day-1 version; completed on Day 7)

Date: 2026-11-21. Evidence statuses: verified_primary (primary text or abstract read), verified_secondary (cited table or passage read in a review), unverified (search snippet or memory only).

## 1. Clinical sources for Crohn's disease of the terminal ileum

| Statement used in the model | Source | Status | Ledger rule |
|---|---|---|---|
| Under anti-TNF therapy CRP normalises at about 9 weeks and endoscopic healing at about 17 weeks (means; footnote says use as a guide only) | Srinivasan, World J Gastroenterol 2024;30(1):50-69, Table 1 (cites its reference 4) | verified_secondary | R-SRC-ANTI-TNF-TIMING |
| Biomarker target: CRP below the upper limit of normal and faecal calprotectin below 250 ug/g; transmural healing adjunctive, no consensus definition | STRIDE-II as tabulated in Srinivasan 2024, Table 2 | verified_secondary | R-SRC-STRIDE2-TARGETS |
| BCG albumin reads about 3.5 g/L above electrophoresis, BCP within 1 g/L; bias larger at low albumin and tracks CRP | Garcia Moreira et al., Lab Med 2018 (PMID 29790973), abstract | verified_primary (abstract only) | R-LAB-ALB-ASSAY-SRC |
| CRP half-life about 19 h; about 15% of patients do not mount a CRP response | Cappello and Morreale 2016 (PMC4991576) | unverified: publisher page blocked automated access | R-LAB-CRP-KINETICS |
| Inflammation and fibrosis coexist in most surgical strictures; wall thickness and oedema also associate with fibrosis; pre-stenotic dilatation tracks fibrosis | Foti 2021 (Medicina); PMC10476777; Sakai 2024 review | unverified: search snippets only | R-DYN-FIBROSIS |
| A real BCG-to-BCP laboratory change of about -6 g/L | Ann Clin Biochem 2015 (doi 10.1177/0004563215599560) | unverified: snippet only | R-LAB-ALB-ASSAY-FORM (candidate) |
| Faecal calprotectin is less sensitive in isolated ileal disease | ECCO e-guide | unverified: terms-of-use page blocked | ADR-005 context only |

Not yet sourced at all: haemoglobin and platelet dynamics under anti-TNF; albumin and haemoglobin lags; flare and secondary-loss-of-response rates; reference ranges by sex; MRE reader variability; real follow-up intervals. These parameters are ENGINEERING_ASSUMPTION placeholders.

Blocked items need either PDFs supplied by the author or open-access mirrors; automated access to those publisher pages is blocked and should not be circumvented.

## 2. The two multimodal papers (conceptual references only)

- IDMVAE: "Disentanglement of Variations with Multimodal Generative Modeling", Yijie Zhang, Yiyang Shen, Weiran Wang (University of Iowa), ICLR 2026, arXiv 2509.23548. Retrieved by search; not read in full. Separates shared and modality-private latent variables with mutual-information regularisation on top of MMVAE+; evaluated on image, text and multi-omics data.
- S2MLVM: "Structured Latent Modeling for Supervised Multimodal Information Decomposition", arXiv 2609.35502. Retrieved by search; author list and date not confirmed from the retrieved text.

Borrowed ideas: shared versus view-specific versus nuisance decomposition (our faults are view-specific nuisance); modality dominance (per-view reliability weights, leave-one-view-out checks); identifiability (three views are the minimum for adjudication, otherwise abstain).

Not established by either paper: clinical record reconciliation, temporal state estimation, treatment effects, fault-versus-lag discrimination, letter verification. Neither is implemented.

## 3. Checker modelling choices and their sources

The checker uses a delay-aware grid Bayes smoother over (A, F). No external paper is claimed to validate it. Concepts from the two multimodal papers are used only conceptually: (1) shared, view-specific and nuisance structure (faults are view-specific nuisance), (2) modality dominance (leave-one-view-out predictives rather than one fused estimate), (3) identifiability (three views are the minimum for adjudication; otherwise abstain). Its priors are deliberately different from the generator's (ledger R-CHK-*).

## 4. Modelling references still to select and verify

One primary reference on forward-backward smoothing for irregularly sampled state-space models; one on method-comparison statistics (Bland and Altman, Lancet 1986, from memory, unverified).
