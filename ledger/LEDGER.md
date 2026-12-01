# Rule and source ledger

I use this ledger to separate verified evidence, engineering assumptions and implementation choices. Claude helped draft entries and parameters, but I required source verification, explicit uncertainty and tests for every rule used by the world or checker. The `SOURCED_RULE` tag is not a claim of clinical authority unless the source was actually read and tagged as verified.

Generated from `ledger/ledger.yaml` by `m3v ledger-export`. Tags: **SOURCED_RULE** (verified source), **ENGINEERING_ASSUMPTION** (ours; any AI-recalled fact is an assumption until read), **IMPLEMENTATION_CHOICE**.

| Rule | View | Tag | Source / verification |
|---|---|---|---|
| R-SRC-ANTI-TNF-TIMING | latent | SOURCED_RULE | Srinivasan AR. Treat to target in Crohn's disease: a practical guide for clinicians. World (Table 1 (anti-TNF row; all five values cite the review's reference 4)); verified_secondary |
| R-SRC-STRIDE2-TARGETS | latent | SOURCED_RULE | STRIDE-II recommendations as tabulated in Srinivasan 2024 (World J Gastroenterol 30(1):50- (Table 2 (STRIDE-II endorsed targets, Crohn's disease)); verified_secondary |
| R-LAB-ALB-ASSAY-SRC | labs | SOURCED_RULE | Garcia Moreira V et al. Overestimation of albumin measured by bromocresol green vs bromocr (Abstract (results and conclusion)); verified_primary |
| R-DYN-ACTIVITY | latent | ENGINEERING_ASSUMPTION | none |
| R-DYN-DRUG | latent | ENGINEERING_ASSUMPTION | none |
| R-DYN-FIBROSIS | latent | ENGINEERING_ASSUMPTION | candidate, NOT verified: Foti PV et al. Medicina 2021 (inflammation and fibrosis coexist in most surgical |
| R-DYN-FLARE | latent | ENGINEERING_ASSUMPTION | none |
| R-DYN-LOSS | latent | ENGINEERING_ASSUMPTION | none |
| R-SCH-VISITS | schedule | ENGINEERING_ASSUMPTION | none |
| R-SCH-IMAGING | schedule | ENGINEERING_ASSUMPTION | none |
| R-LAB-TIMING | labs | ENGINEERING_ASSUMPTION | none |
| R-LAB-CRP-KINETICS | labs | ENGINEERING_ASSUMPTION | candidate, NOT verified: Cappello M, Morreale GC. The role of laboratory tests in Crohn's disease. Clin M |
| R-LAB-ALB-LEVEL | labs | ENGINEERING_ASSUMPTION | none |
| R-LET-SYMPTOMS | letter | ENGINEERING_ASSUMPTION | none |
| R-LET-QUIRKS | letter | ENGINEERING_ASSUMPTION | none |
| R-LAB-HB-LEVEL | labs | ENGINEERING_ASSUMPTION | none |
| R-LAB-PLT-LEVEL | labs | ENGINEERING_ASSUMPTION | none |
| R-LAB-LAGS | labs | ENGINEERING_ASSUMPTION | none |
| R-LAB-ALB-ASSAY-FORM | labs | ENGINEERING_ASSUMPTION | candidate, NOT verified: Ann Clin Biochem 2015, doi:10.1177/0004563215599560 (reported a BCG to BCP labor |
| R-IMG-LAG | image | ENGINEERING_ASSUMPTION | none |
| R-IMG-WALL | image | ENGINEERING_ASSUMPTION | candidate, NOT verified: MRE literature (PMC10476777; Foti 2021; Sakai 2024 review) |
| R-IMG-LUMEN | image | ENGINEERING_ASSUMPTION | none |
| R-IMG-DILAT | image | ENGINEERING_ASSUMPTION | none |
| R-IMG-ULCER | image | ENGINEERING_ASSUMPTION | none |
| R-IMG-RENDER | image | IMPLEMENTATION_CHOICE | none |
| R-CHK-DYNAMICS | checker | ENGINEERING_ASSUMPTION | none |
| R-CHK-LABS | checker | ENGINEERING_ASSUMPTION | none |
| R-CHK-LAGS | checker | ENGINEERING_ASSUMPTION | none |
| R-CHK-IMAGE | checker | ENGINEERING_ASSUMPTION | none |

## R-SRC-ANTI-TNF-TIMING: ordering and rough size of response times under anti-TNF therapy

- view: latent; tag: SOURCED_RULE
- rule: `mean weeks to target: clinical response 2-4, clinical remission 4-6, CRP normalisation 9, calprotectin decrease 11, endoscopic healing 17`
- source: Srinivasan AR. Treat to target in Crohn's disease: a practical guide for clinicians. World J Gastroenterol 2024;30(1):50-69. doi:10.3748/wjg.v30.i1.50
  - location: Table 1 (anti-TNF row; all five values cite the review's reference 4); type: review
  - supports: Under anti-TNF therapy, biochemical normalisation precedes endoscopic healing; CRP about 9 weeks, endoscopic healing about 17 weeks (means, 'a guide' only per the table footnote).
  - verification: verified_secondary on 2026-11-21 (Table 1 read in full from the publisher page; the primary study behind reference 4 has not been read)
- assumption: Means, not distributions; no variance is given, so spread across patients is an assumption.
- uncertainty: Review-level source; adalimumab 12 wk and infliximab 24 wk for endoscopic healing show wide spread.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| anchors.crp_normalisation_weeks | 9 | weeks | Table 1, anti-TNF |
| anchors.calprotectin_decrease_weeks | 11 | weeks | Table 1, anti-TNF |
| anchors.endoscopic_healing_weeks | 17 | weeks | Table 1, anti-TNF |

Tests: `planned:test_simulated_lag_ordering_matches_anchors`

## R-SRC-STRIDE2-TARGETS: definition of biochemical remission and healing targets

- view: latent; tag: SOURCED_RULE
- rule: `biomarker normalisation: CRP below upper limit of normal and faecal calprotectin below 250 ug/g; transmural healing is adjunctive with no consensus definition`
- source: STRIDE-II recommendations as tabulated in Srinivasan 2024 (World J Gastroenterol 30(1):50-69), Table 2
  - location: Table 2 (STRIDE-II endorsed targets, Crohn's disease); type: guideline
  - supports: CRP below the upper limit of normal is the endorsed biomarker target; transmural healing assessed by imaging has no agreed definition yet.
  - verification: verified_secondary on 2026-11-21 (Table 2 read from a review; the STRIDE-II paper itself (Gastroenterology 2021, PubMed 33359090) could not be fetched)
- uncertainty: Consensus targets; upper limit of normal is laboratory-specific.

Tests: `planned:test_letter_remission_anchor`

## R-LAB-ALB-ASSAY-SRC: albumin assay bias between dye-binding methods

- view: labs; tag: SOURCED_RULE
- rule: `BCG is positively biased vs capillary zone electrophoresis; BCP agrees with it; bias grows at low albumin and correlates with CRP and alpha-1-globulin`
- source: Garcia Moreira V et al. Overestimation of albumin measured by bromocresol green vs bromocresol purple method: influence of acute-phase globulins. Lab Med 2018 (PMID 29790973)
  - location: Abstract (results and conclusion); type: method_study
  - supports: In 165 samples BCG read about 3.5 g/L above electrophoresis while BCP was within 1 g/L; bias was larger at lower albumin and tracked CRP (r about 0.73).
  - verification: verified_primary on 2026-11-21 (Abstract of the primary paper read; full text not read)
- assumption: One laboratory, one analyser pair, 165 samples: magnitudes are platform-specific.
- uncertainty: Abstract-level; slopes and intercepts not available.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| study.bcg_minus_cze_mean_g_per_l | 3.54 | g/L | reported mean bias of BCG vs CZE |

Tests: `planned:test_assay_shift_depends_on_albumin_level`

## R-DYN-ACTIVITY: inflammatory activity A

- view: latent; tag: ENGINEERING_ASSUMPTION
- rule: `dA = [gamma*(A_max - A) - kappa*eta(t)*E(t)*A - kappa_s*S(t)*A] dt + sigma*dW + flare jumps, clipped to [0,1]`
- assumption: Untreated disease drifts toward a high-activity set-point; drug removal acts proportionally to current activity.
- assumption: gamma and kappa were calibrated to the sourced mean time to CRP normalisation (about 9 weeks); the functional form and all other values are placeholders.
- uncertainty: High: a transparent mechanistic simulator, not a validated clinical model.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| dynamics.a_max | 0.85 | index | placeholder: high-activity set-point |
| dynamics.a_max_sd | 0.05 | index | placeholder inter-patient spread |
| dynamics.gamma_per_day | 0.002 | 1/day | slow untreated drift; calibrated so median CRP normalisation is about 63 d (9 wk, R-SRC-ANTI-TNF-TIMING) |
| dynamics.kappa_per_day | 0.0125 | 1/day | calibrated so median CRP normalisation is about 63 d (9 wk, R-SRC-ANTI-TNF-TIMING) |
| dynamics.kappa_cv | 0.25 | fraction | placeholder inter-patient response heterogeneity |
| dynamics.eta_efficacy | 0.75 | fraction | placeholder: partial response |
| dynamics.eta_sd | 0.08 | fraction | placeholder |
| dynamics.sigma_a_per_sqrt_day | 0.012 | index/sqrt(day) | placeholder process noise |
| dynamics.a0_mean | 0.72 | index | placeholder: moderate-to-severe at presentation |
| dynamics.a0_sd | 0.08 | index | placeholder |
| dynamics.start_delay_days_max | 10.0 | days | placeholder delay between presentation and drug start |

Tests: `tests/unit/test_sim.py::test_calibration_matches_sourced_anchors`

## R-DYN-DRUG: drug exposure E and steroid bridge

- view: latent; tag: ENGINEERING_ASSUMPTION
- rule: `E(t) = 1 - exp(-(t - t_start)/tau_E) on drug; decays with tau_w after stopping; steroid bridge adds -kappa_s*S*A for a fixed period`
- assumption: First-order build-up and washout; no pharmacokinetic model.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| dynamics.tau_e_days | 14.0 | days | placeholder response delay |
| dynamics.tau_w_days | 28.0 | days | placeholder washout |
| dynamics.kappa_steroid_per_day | 0.006 | 1/day | placeholder steroid bridge effect |
| dynamics.steroid_bridge_days | 56.0 | days | placeholder bridge duration |

Tests: `tests/unit/test_sim.py::test_drug_exposure_rises_and_activity_falls`

## R-DYN-FIBROSIS: fibrostenotic burden F

- view: latent; tag: ENGINEERING_ASSUMPTION
- rule: `dF = phi*A*(1 - F) dt ; F never decreases`
- candidate source (unverified): Foti PV et al. Medicina 2021 (inflammation and fibrosis coexist in most surgical strictures) — not read (search snippet only)
- assumption: Fibrosis accrues in proportion to cumulative inflammation and is irreversible under medical therapy (simplification; not verified).
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| dynamics.phi_fibrosis_per_day | 0.0012 | 1/day | placeholder: F near 0.3 after about 3 years at a typical mean activity of about 0.25 |
| dynamics.f0_max | 0.12 | index | placeholder maximum initial fibrosis |

Tests: `tests/unit/test_sim.py::test_fibrosis_is_monotone_and_bounded`

## R-DYN-FLARE: genuine flares

- view: latent; tag: ENGINEERING_ASSUMPTION
- rule: `flare jumps ~ Bernoulli(lambda0 + lambda1*(1 - E*eta/eta0)) per day; size ~ Beta with the given mean; A += size*(1 - A)`
- assumption: Flare rate rises when protection is low. No relapse-rate source read.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| dynamics.flare_lambda0_per_day | 0.0007 | 1/day | placeholder background rate |
| dynamics.flare_lambda1_per_day | 0.0014 | 1/day | placeholder extra rate when unprotected |
| dynamics.flare_size_mean | 0.35 | index | placeholder |
| dynamics.flare_size_concentration | 6.0 | dimensionless | placeholder Beta concentration |

Tests: `tests/unit/test_sim.py::test_flares_occur_and_raise_activity`

## R-DYN-LOSS: secondary loss of response and drug switch

- view: latent; tag: ENGINEERING_ASSUMPTION
- rule: `after an exponential onset time eta decays toward eta_inf; if A stays above a threshold for a persistence window after a minimum time, switch to second line (new eta, no loss)`
- assumption: Loss of response is modelled so that a switch to second-line therapy is clinically motivated; the switch rule uses true A as a proxy for the clinician's judgement. No source read.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| dynamics.loss_onset_hazard_per_day | 0.0008 | 1/day | placeholder |
| dynamics.eta_inf | 0.3 | fraction | placeholder residual efficacy |
| dynamics.loss_decay_tau_days | 90.0 | days | placeholder |
| dynamics.switch_a_threshold | 0.4 | index | placeholder clinical trigger for switching |
| dynamics.switch_persist_days | 42.0 | days | placeholder |
| dynamics.switch_min_day | 120.0 | days | placeholder minimum time on first drug before switching |

Tests: `tests/unit/test_sim.py::test_some_patients_switch_to_second_line`

## R-SCH-VISITS: visit dates

- view: schedule; tag: ENGINEERING_ASSUMPTION
- rule: `gaps ~ Gamma(shape, mean/shape) days with a minimum gap; extra follow-up visit 10-28 days after flares; fixed follow-up window`
- assumption: Irregular visits roughly every 4 months over about 3 years (ADR-006). No real follow-up data read.
- uncertainty: Medium.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| schedule.mean_gap_days | 120.0 | days | dataset sizing (ADR-006) |
| schedule.gamma_shape | 4.0 | dimensionless | moderate irregularity |
| schedule.follow_up_days | 1100.0 | days | about 3 years |
| schedule.min_gap_days | 21.0 | days | no two scheduled visits closer than 3 weeks |
| schedule.followup_after_flare_prob | 0.7 | probability | denser follow-up after flares |
| schedule.followup_delay_min_days | 10.0 | days | placeholder |
| schedule.followup_delay_max_days | 28.0 | days | placeholder |
| schedule.followup_min_flare_size | 0.12 | index | flares smaller than this do not trigger an extra visit |

Tests: `tests/unit/test_schedule.py::test_visits_are_irregular_and_ordered`

## R-SCH-IMAGING: MRE scheduling and reporting

- view: schedule; tag: ENGINEERING_ASSUMPTION
- rule: `baseline scan; one response-assessment scan about 150 d after drug start; later scans with interval-dependent probability; reports available 1-6 days after acquisition`
- assumption: Scan frequency and reporting delay are placeholders.
- uncertainty: Medium.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| schedule.mre_response_check_days | 90.0 | days | one response-assessment scan about 3 months after drug start (while healing is still catching up) |
| schedule.mre_min_interval_days | 120.0 | days | placeholder |
| schedule.mre_prob_after_min | 0.35 | probability | placeholder: about 4 scans per patient |
| schedule.mre_long_interval_days | 240.0 | days | placeholder |
| schedule.mre_prob_after_long | 0.6 | probability | placeholder |
| schedule.mre_after_flare_prob | 0.6 | probability | clinicians often image after a flare (when the image is most likely to lag) |
| schedule.mre_lead_days_max | 5.0 | days | scan acquired up to 5 days before the visit |
| schedule.mre_report_delay_days_max | 6.0 | days | report available 1-6 days after the scan |

Tests: `tests/unit/test_schedule.py::test_imaging_schedule`

## R-LAB-TIMING: blood draw and reporting timing; missingness; unit format

- view: labs; tag: ENGINEERING_ASSUMPTION
- rule: `collected 0-3 d before the visit; reported 0-3 d later; analyte-level and panel-level missingness; some laboratories report in mg/dL or g/dL`
- assumption: All values are placeholders; delayed results and non-canonical unit labels are deliberate benign quirks.
- uncertainty: Medium.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.lab_collect_lead_days_max | 3.0 | days | bloods drawn up to 3 days before the visit |
| views.lab_report_delay_days_max | 3.0 | days | results reported 0-3 days after collection |
| views.missing_value_prob | 0.03 | probability | single analyte not reported |
| views.panel_missing_prob | 0.02 | probability | whole panel missing |
| views.lab_noncanonical_unit_prob | 0.15 | probability | a laboratory reports CRP, albumin or haemoglobin in mg/dL or g/dL (benign unit-format quirk) |

Tests: `tests/unit/test_labs.py::test_timing_missingness_and_units`

## R-LAB-CRP-KINETICS: CRP response to disease activity

- view: labs; tag: ENGINEERING_ASSUMPTION
- rule: `CRP = crp0*exp(g*m_crp)*lognormal noise with dm/dt = (A - m)/tau_crp ; CRP-silent patients use a much smaller gain; values below the limit are censored`
- candidate source (unverified): Cappello M, Morreale GC. The role of laboratory tests in Crohn's disease. Clin Med Insights Gastroenterol 2016 (PMC4991576) — not read (publisher blocked automated access); half-life about 19 h and about 15% non-responders seen only in a search snippet
- assumption: CRP follows activity with a lag of a few days; 2 days is a placeholder.
- assumption: The 15% CRP-silent share is taken from an unverified snippet.
- uncertainty: Medium; to be replaced by a verified value when the source is read.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.tau_crp_days | 2.0 | days | short lag consistent with a half-life of about a day (unverified) |
| views.crp_silent_fraction | 0.15 | fraction | unverified snippet value |
| views.crp_baseline_mg_per_l | 0.8 | mg/L | placeholder healthy baseline |
| views.crp_gain | 5.4 | 1/index | placeholder: CRP about 60 mg/L at A=0.8 |
| views.crp_silent_gain | 1.0 | 1/index | placeholder: CRP-silent patients barely respond |
| views.crp_noise_logsd | 0.25 | log units | placeholder biological plus analytic variation |
| views.crp_lod_mg_per_l | 1.0 | mg/L | placeholder reporting limit |

Tests: `tests/unit/test_labs.py::test_crp_silent_patients_barely_respond`

## R-LAB-ALB-LEVEL: albumin (negative acute-phase protein)

- view: labs; tag: ENGINEERING_ASSUMPTION
- rule: `alb = alb0 - gain*m_alb + patient offset + noise (BCP-equivalent scale)`
- assumption: Level, gain and noise are placeholders.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.alb_baseline_g_per_l | 42.0 | g/L | placeholder (BCP-equivalent scale) |
| views.alb_gain_g_per_l | 14.0 | g/L | placeholder: albumin about 31 g/L at A=0.8 |
| views.alb_noise_sd | 1.2 | g/L | placeholder |
| views.alb_patient_sd | 2.0 | g/L | placeholder between-patient spread |

Tests: `tests/unit/test_labs.py::test_albumin_falls_with_activity`

## R-LET-SYMPTOMS: symptom statement in letters

- view: letter; tag: ENGINEERING_ASSUMPTION
- rule: `symptom_score = A_true + N(0, sd): well below the mild threshold, active above the active threshold`
- assumption: Clinician-knowledge model (documented): the clinician sees the patient, so symptoms depend on true activity, but only loosely. Placeholders.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.symptom_noise_sd | 0.2 | index | clinician-knowledge model: symptoms follow true activity only loosely |
| views.symptom_mild_threshold | 0.25 | index | placeholder |
| views.symptom_active_threshold | 0.5 | index | placeholder |

Tests: `tests/unit/test_letters.py::test_symptoms_follow_activity_loosely`

## R-LET-QUIRKS: benign letter quirks and opinions

- view: letter; tag: ENGINEERING_ASSUMPTION
- rule: `copy-forward of earlier findings (dated or undated), hedged vs asserted opinions, misreading of artefact-degraded scans`
- assumption: Probabilities are placeholders chosen so quirks occur often enough to be tested.
- uncertainty: Medium.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.carry_forward_prob | 0.4 | probability | a letter copies an earlier finding forward |
| views.carry_undated_prob | 0.5 | probability | a copied-forward finding is presented without its date (temporally stale quirk) |
| views.unhedged_opinion_prob | 0.35 | probability | the clinician states disease status as fact rather than as an opinion |
| views.imaging_misread_severity | 0.5 | severity | dropout artefacts at or above this severity are misread as thin wall |

Tests: `tests/unit/test_letters.py::test_carried_forward_and_pending_results`

## R-LAB-HB-LEVEL: haemoglobin

- view: labs; tag: ENGINEERING_ASSUMPTION
- rule: `Hb = Hb0(sex) - gain*m_hb + patient offset + noise`
- assumption: Placeholders; slowest marker.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.hb_baseline_female | 135.0 | g/L | placeholder |
| views.hb_baseline_male | 150.0 | g/L | placeholder |
| views.hb_gain | 35.0 | g/L | placeholder |
| views.hb_noise_sd | 5.0 | g/L | placeholder |
| views.hb_patient_sd | 6.0 | g/L | placeholder |

Tests: `tests/unit/test_labs.py::test_haemoglobin_is_slow`

## R-LAB-PLT-LEVEL: platelets (reactive)

- view: labs; tag: ENGINEERING_ASSUMPTION
- rule: `plt = plt0 + gain*m_plt + noise`
- assumption: Placeholders.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.plt_baseline | 250.0 | 10^9/L | placeholder |
| views.plt_gain | 260.0 | 10^9/L | placeholder reactive thrombocytosis |
| views.plt_noise_sd | 25.0 | 10^9/L | placeholder |

Tests: `tests/unit/test_labs.py::test_platelets_rise_with_activity`

## R-LAB-LAGS: albumin, haemoglobin and platelet lags behind activity

- view: labs; tag: ENGINEERING_ASSUMPTION
- rule: `dm_v/dt = (A - m_v)/tau_v`
- assumption: No source read for these lags. Ordering (platelets faster than albumin faster than haemoglobin) is a plausibility assumption.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.tau_alb_days | 21.0 | days | placeholder |
| views.tau_hb_days | 60.0 | days | placeholder: slow marker |
| views.tau_plt_days | 10.0 | days | placeholder: reactive marker |

Tests: `tests/unit/test_labs.py::test_lag_ordering`

## R-LAB-ALB-ASSAY-FORM: albumin reported by a BCG laboratory versus a BCP laboratory

- view: labs; tag: ENGINEERING_ASSUMPTION
- rule: `alb_bcg = alb_bcp + b0 + b1*max(0, 40 - alb_bcp) + b2*crp ; a lab change BCG to BCP removes this bias`
- candidate source (unverified): Ann Clin Biochem 2015, doi:10.1177/0004563215599560 (reported a BCG to BCP laboratory change of about -6 g/L) — not read (only seen in a search snippet)
- assumption: Direction and the ~3.5 g/L mean come from R-LAB-ALB-ASSAY-SRC; the linear form and slopes b1, b2 are invented to produce a level- and inflammation-dependent bias.
- assumption: Slopes are not sourced; they must not be reported as clinical facts.
- uncertainty: High: functional form is an assumption; sensitivity analysis planned.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.albumin_bcg_bias_mean_g_per_l | 3.5 | g/L | rounded from the sourced 3.54 g/L mean |
| views.albumin_bcg_bias_low_alb_slope | 0.15 | g/L per g/L below 40 | assumed so bias is larger at low albumin (direction sourced, size not) |
| views.albumin_bcg_bias_per_crp | 0.02 | g/L per mg/L | assumed so bias rises with inflammation (direction sourced, size not) |

Tests: `tests/unit/test_labs.py::test_albumin_assay_bias_depends_on_level_and_crp`

## R-IMG-LAG: lag of image features behind disease activity

- view: image; tag: ENGINEERING_ASSUMPTION
- rule: `dm_img/dt = (A - m_img)/tau_img ; tau_img calibrated so median wall normalisation (wall <= wall_healed) after drug start falls near the sourced endoscopic-healing time`
- assumption: Imaging is assumed to lag like endoscopic healing (about 17 weeks vs 9 for CRP). That equivalence is an assumption: transmural healing has no consensus definition.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.tau_img_days | 46.0 | days | calibrated so median wall normalisation (wall at most 5.5 mm) is about 119 d (17 wk) |

Tests: `tests/unit/test_sim.py::test_calibration_matches_sourced_anchors`

## R-IMG-WALL: ileal wall thickness

- view: image; tag: ENGINEERING_ASSUMPTION
- rule: `wall_mm = w0 + a*m_img + b*F`
- candidate source (unverified): MRE literature (PMC10476777; Foti 2021; Sakai 2024 review) — not read (search snippets only)
- assumption: Wall thickness loads on both inflammation and fibrosis (direction from unverified snippets; coefficients invented).
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.wall_normal_mm | 3.0 | mm | placeholder normal ileal wall |
| views.wall_gain_activity_mm | 6.0 | mm | placeholder |
| views.wall_gain_fibrosis_mm | 4.0 | mm | placeholder |
| views.wall_healed_mm | 5.5 | mm | definition of image normalisation used for calibration (no consensus exists) |

Tests: `tests/unit/test_image.py::test_wall_follows_mapping`

## R-IMG-LUMEN: minimum lumen diameter at the stricture

- view: image; tag: ENGINEERING_ASSUMPTION
- rule: `lumen_min_mm = L0 - c*F - d*m_img`
- assumption: Narrowing driven mainly by F (assumption).
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.lumen_normal_mm | 12.0 | mm | placeholder |
| views.lumen_gain_fibrosis_mm | 8.0 | mm | placeholder narrowing at F=1 |
| views.lumen_gain_activity_mm | 2.0 | mm | placeholder narrowing from oedema |

Tests: `tests/unit/test_image.py::test_lumen_narrows_with_fibrosis`

## R-IMG-DILAT: pre-stenotic dilatation

- view: image; tag: ENGINEERING_ASSUMPTION
- rule: `upstream_lumen_mm = L0 + D*sigmoid(k*(F - F0))`
- assumption: Dilatation tracks F (direction from an unverified snippet).
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.dilatation_max_mm | 8.0 | mm | placeholder |
| views.dilatation_f0 | 0.35 | index | placeholder |
| views.dilatation_k | 12.0 | 1/index | placeholder |

Tests: `tests/unit/test_image.py::test_dilatation_needs_fibrosis`

## R-IMG-ULCER: mucosal ulcers (dark notches)

- view: image; tag: ENGINEERING_ASSUMPTION
- rule: `n_ulcers = round(max_count*(m_img - thr)/(1 - thr)) for m_img above the threshold`
- assumption: Placeholder.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.ulcer_activity_threshold | 0.4 | index | placeholder |
| views.ulcer_max_count | 6.0 | count | placeholder |

Tests: `tests/unit/test_image.py::test_ulcers_need_activity`

## R-IMG-RENDER: rendering conventions

- view: image; tag: IMPLEMENTATION_CHOICE
- rule: `schematic T2-like coronal image, 192x96 px, fluid bright, wall intermediate (brighter with oedema), background dark; deterministic numpy drawing plus Gaussian noise`
- uncertainty: Not clinical: a schematic, not an MRI simulator.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.pixel_spacing_mm | 0.8 | mm | rendering choice |
| views.image_noise_sd | 0.025 | intensity | rendering choice |
| views.wall_intensity_base | 0.45 | intensity | rendering choice (schematic T2: wall intermediate) |
| views.wall_intensity_oedema_gain | 0.25 | intensity | rendering choice (oedema brightens wall) |
| views.lumen_intensity | 0.9 | intensity | rendering choice (fluid bright) |
| views.background_intensity | 0.12 | intensity | rendering choice (dark) |

Tests: `tests/unit/test_image.py::test_render_is_deterministic`

## R-CHK-DYNAMICS: checker dynamics prior over A and F

- view: checker; tag: ENGINEERING_ASSUMPTION
- rule: `A_now ~ mixture of Gaussian reversion toward a long-run mean (sd grows with the gap) and a uniform jump; F non-decreasing exponential increments`
- assumption: Checker-side prior; values are coarse engineering assumptions, intentionally not copied from the generator, with inflated uncertainty.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| dynamics.trans_mu | 0.35 | index | checker prior, coarser than and different from the generator's value (ADR-003) |
| dynamics.trans_tau | 90.0 | days | checker prior, coarser than and different from the generator's value (ADR-003) |
| dynamics.trans_sd_base | 0.03 | index | checker prior, coarser than and different from the generator's value (ADR-003) |
| dynamics.trans_sd_rate | 0.1 | index | checker prior, coarser than and different from the generator's value (ADR-003) |
| dynamics.trans_sd_max | 0.3 | index | checker prior, coarser than and different from the generator's value (ADR-003) |
| dynamics.trans_jump_w | 0.1 | probability | checker prior, coarser than and different from the generator's value (ADR-003) |
| dynamics.f_inc_per_120d | 0.04 | index | checker prior, coarser than and different from the generator's value (ADR-003) |
| dynamics.f_prior_mean | 0.12 | index | checker prior, coarser than and different from the generator's value (ADR-003) |

Tests: `tests/unit/test_checker.py::test_state_estimate_tracks_truth_on_clean_data`

## R-CHK-LABS: checker observation model for blood markers

- view: checker; tag: ENGINEERING_ASSUMPTION
- rule: `ln CRP ~ N(c0 + g*m, sd) with a CRP-silent mixture; other markers linear in m; heavy-tailed outlier component`
- assumption: Checker-side prior; values are coarse engineering assumptions, intentionally not copied from the generator, with inflated uncertainty.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.crp_baseline | 0.9 | mg/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.crp_gain | 4.8 | 1/index | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.crp_silent_gain | 1.2 | 1/index | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.crp_silent_w | 0.15 | probability | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.crp_sd | 0.55 | log units | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.alb_base | 41.5 | g/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.alb_gain | 12.0 | g/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.alb_sd | 3.0 | g/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.hb_base | 142.0 | g/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.hb_gain | 30.0 | g/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.hb_sd | 12.0 | g/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.plt_base | 255.0 | 10^9/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.plt_gain | 230.0 | 10^9/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.plt_sd | 60.0 | 10^9/L | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.outlier_eps | 0.08 | probability | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.outlier_scale | 3.0 | sd multiple | checker prior, coarser than and different from the generator's value (ADR-003) |

Tests: `tests/unit/test_checker.py::test_state_estimate_tracks_truth_on_clean_data`

## R-CHK-LAGS: checker observation-delay time constants

- view: checker; tag: ENGINEERING_ASSUMPTION
- rule: `m_v = w_v*A_now + (1 - w_v)*A_prev with w_v = 1 - exp(-gap/tau_v)`
- assumption: Checker-side prior; values are coarse engineering assumptions, intentionally not copied from the generator, with inflated uncertainty.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.tau_crp | 3.0 | days | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.tau_alb | 25.0 | days | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.tau_hb | 50.0 | days | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.tau_plt | 12.0 | days | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.tau_img | 50.0 | days | checker prior, coarser than and different from the generator's value (ADR-003) |

Tests: `tests/unit/test_checker.py::test_state_estimate_tracks_truth_on_clean_data`

## R-CHK-IMAGE: checker observation model for image measurements

- view: checker; tag: ENGINEERING_ASSUMPTION
- rule: `wall ~ N(w0 + a*m + b*F_hat, sd); oedema ~ N(m, sd); lumen_min and upstream lumen inform F`
- assumption: Checker-side prior; values are coarse engineering assumptions, intentionally not copied from the generator, with inflated uncertainty.
- uncertainty: High.

| Parameter | Value | Unit | Rationale |
|---|---|---|---|
| views.wall_base | 3.0 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.wall_gain_a | 5.5 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.wall_gain_f | 3.5 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.wall_sd | 1.8 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.oed_sd | 0.22 | index | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.lumen_base | 12.5 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.lumen_gain_f | 9.0 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.lumen_gain_a | 1.5 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.lumen_sd | 2.0 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.up_base | 12.5 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.up_gain | 6.0 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.up_k | 10.0 | 1/index | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.up_f0 | 0.35 | index | checker prior, coarser than and different from the generator's value (ADR-003) |
| views.up_sd | 2.2 | mm | checker prior, coarser than and different from the generator's value (ADR-003) |

Tests: `tests/unit/test_checker.py::test_state_estimate_tracks_truth_on_clean_data`
