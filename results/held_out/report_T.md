# Held-out evaluation (100 patients, 10 seeds, frozen checker)

Rendering: **T** · patients: 100 · visits: 1015 · letter sentences: 14664 (all accounted for: coverage 100%)

> Thresholds, checker model and checker code were frozen on dev data before this evaluation (configs/frozen.json).

## Fault detection (pooled, Wilson 95% intervals)

| Fault type | Detected |
|---|---|
| image_artefact | 39/42 = 0.93 (95% CI 0.81-0.98) |
| image_wrong_region | 14/14 = 1.00 (95% CI 0.78-1.00) |
| lab_shift | 30/60 = 0.50 (95% CI 0.38-0.62) |
| letter_number_error | 60/64 = 0.94 (95% CI 0.85-0.98) |
| **all faults** | 143/180 = 0.79 (95% CI 0.73-0.85) |

Lab-shift variants:

- albumin_assay: 25/31 = 0.81 (95% CI 0.64-0.91)
- crp_unit_slip: 5/13 = 0.38 (95% CI 0.18-0.64)
- hb_calibration: 0/16 = 0.00 (95% CI 0.00-0.19)
- lab shifts that are identifiable by design (CRP unit slips only count while CRP is clearly above the reporting limit): 30/53 = 0.57 (95% CI 0.43-0.69)

Letter number errors by kind: decimal_shift 20/21; digit_swap 20/20; proportional 20/23

Planted letter errors located in the text: 64/64. Sentence marked contradicted: 60/64 = 0.94 (95% CI 0.85-0.98). By error size: <30% 8/9; 30-100% 33/36; >=100% 19/19.

## False alarms (headline)

- on all clean cells: 7/1949 = 0.00 (95% CI 0.00-0.01)
- on cells inside genuine-change windows (G1-G3): 1/244 = 0.00 (95% CI 0.00-0.02)
- cell precision (flags that fall on a real fault): 274/281 = 0.98 (95% CI 0.95-0.99)

| Cell tag | False alarms / clean cells |
|---|---|
| B_benign_lab_change | 7/152 |
| B_copied_forward_dated | 0/158 |
| B_copied_forward_undated | 0/131 |
| B_crp_silent_patient | 0/80 |
| B_delayed_result | 3/674 |
| B_missing_result | 1/47 |
| B_noncanonical_unit | 0/222 |
| G1_flare_lagged_image | 1/61 |
| G2_response_lagged_image | 0/151 |
| G3_remission_persistent_stricture | 0/32 |
| none | 0/747 |

Genuine lag: of 9 image cells where the image truly lags (|A - lagged A| >= 0.2) and no fault is present, the checker said *lagging* for 6, *ok* for 3, other 0, fault 0. On 349 cells with no real lag it said *lagging* 0 times.

## State estimation

- RMSE of activity A: 0.069; fibrosis F: 0.028 (index units on [0, 1], 1015 visits)
- 95% interval coverage: A 1008/1015 = 0.99 (95% CI 0.99-1.00); F 1015/1015 = 1.00 (95% CI 1.00-1.00)
- mean 95% interval width: A 0.36; F 0.32

## Letter audit

- sentences with a claim marked contradicted although they contain no planted error: 7/4241
- status agrees with what the template meant: 12730/12742 = 1.00 (95% CI 1.00-1.00)
- non-claims kept as unverifiable: 10289/10289 = 1.00 (95% CI 1.00-1.00)
- copied-forward stale sentences recognised as temporally stale: 64/71 = 0.90 (95% CI 0.81-0.95)

## Abstention and verdicts

- visits with `insufficient_evidence`: 15/1015 = 0.01 (95% CI 0.01-0.02)
- verdict counts: agree 731, insufficient_evidence 15, lagging_change 9, view_fault 260

## Spread across seeds (mean ± SD over seeds)

| Metric | Mean | SD | Seeds |
|---|---|---|---|
| detection_all | 0.794 | 0.100 | 10 |
| false_alarm_rate_clean_cells | 0.003 | 0.010 | 10 |
| false_alarm_rate_genuine_change_cells | 0.004 | 0.012 | 10 |
| cell_precision | 0.982 | 0.055 | 10 |
| letter_error_sentence_contradicted | 0.955 | 0.074 | 10 |
| abstention_rate | 0.015 | 0.013 | 10 |
| a_coverage95 | 0.993 | 0.012 | 10 |
| f_coverage95 | 1.000 | 0.000 | 10 |
| detection_letter_number_error | 0.955 | 0.074 | 10 |
| detection_lab_shift | 0.508 | 0.208 | 10 |
| detection_image_artefact | 0.930 | 0.120 | 10 |
| detection_image_wrong_region | 1.000 | 0.000 | 9 |

## Failure taxonomy (all failures, automatically classified)

| Class | Count | Next step |
|---|---|---|
| lab_shift_below_detectability | 30 | add a paired-method check or a longer post-change baseline; report minimum detectable shift |
| false_alarm_benign_quirk | 6 | treat this quirk explicitly (units, missingness, copy-forward) before testing |
| letter_error_small_magnitude | 4 | tighten the numeric tolerance only with an assay-CV model; otherwise abstain |
| image_artefact_undetected | 3 | add a detector for this artefact type or a plausibility check against labs |
| false_alarm_lag_vs_fault | 1 | model a longer observation delay or widen the image predictive after a recent change |
