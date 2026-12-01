# Development evaluation (60 patients, tuning data; optimistic by construction)

Rendering: **T** · patients: 60 · visits: 617 · letter sentences: 8879 (all accounted for: coverage 100%)

> Thresholds, checker model and checker code were frozen on dev data before this evaluation (configs/frozen.json).

## Fault detection (pooled, Wilson 95% intervals)

| Fault type | Detected |
|---|---|
| image_artefact | 21/22 = 0.95 (95% CI 0.78-0.99) |
| image_wrong_region | 6/6 = 1.00 (95% CI 0.61-1.00) |
| lab_shift | 17/41 = 0.41 (95% CI 0.28-0.57) |
| letter_number_error | 39/39 = 1.00 (95% CI 0.91-1.00) |
| **all faults** | 83/108 = 0.77 (95% CI 0.68-0.84) |

Lab-shift variants:

- albumin_assay: 14/20 = 0.70 (95% CI 0.48-0.85)
- crp_unit_slip: 2/7 = 0.29 (95% CI 0.08-0.64)
- hb_calibration: 1/14 = 0.07 (95% CI 0.01-0.31)
- lab shifts that are identifiable by design (CRP unit slips only count while CRP is clearly above the reporting limit): 17/38 = 0.45 (95% CI 0.30-0.60)

Letter number errors by kind: decimal_shift 11/11; digit_swap 13/13; proportional 15/15

Planted letter errors located in the text: 39/39. Sentence marked contradicted: 39/39 = 1.00 (95% CI 0.91-1.00). By error size: <30% 8/8; 30-100% 23/23; >=100% 8/8.

## False alarms (headline)

- on all clean cells: 0/1178 = 0.00 (95% CI 0.00-0.00)
- on cells inside genuine-change windows (G1-G3): 0/171 = 0.00 (95% CI 0.00-0.02)
- cell precision (flags that fall on a real fault): 152/152 = 1.00 (95% CI 0.98-1.00)

| Cell tag | False alarms / clean cells |
|---|---|
| B_benign_lab_change | 0/65 |
| B_copied_forward_dated | 0/90 |
| B_copied_forward_undated | 0/90 |
| B_crp_silent_patient | 0/76 |
| B_delayed_result | 0/413 |
| B_missing_result | 0/27 |
| B_noncanonical_unit | 0/133 |
| G1_flare_lagged_image | 0/71 |
| G2_response_lagged_image | 0/86 |
| G3_remission_persistent_stricture | 0/14 |
| none | 0/445 |

Genuine lag: of 16 image cells where the image truly lags (|A - lagged A| >= 0.2) and no fault is present, the checker said *lagging* for 6, *ok* for 10, other 0, fault 0. On 203 cells with no real lag it said *lagging* 1 times.

## State estimation

- RMSE of activity A: 0.077; fibrosis F: 0.028 (index units on [0, 1], 617 visits)
- 95% interval coverage: A 605/617 = 0.98 (95% CI 0.97-0.99); F 617/617 = 1.00 (95% CI 0.99-1.00)
- mean 95% interval width: A 0.38; F 0.32

## Letter audit

- sentences with a claim marked contradicted although they contain no planted error: 7/2582
- status agrees with what the template meant: 7685/7695 = 1.00 (95% CI 1.00-1.00)
- non-claims kept as unverifiable: 6192/6192 = 1.00 (95% CI 1.00-1.00)
- copied-forward stale sentences recognised as temporally stale: 44/49 = 0.90 (95% CI 0.78-0.96)

## Abstention and verdicts

- visits with `insufficient_evidence`: 5/617 = 0.01 (95% CI 0.00-0.02)
- verdict counts: agree 462, insufficient_evidence 5, lagging_change 12, view_fault 138

## Spread across seeds (mean ± SD over seeds)

| Metric | Mean | SD | Seeds |
|---|---|---|---|
| detection_all | 0.755 | 0.150 | 10 |
| false_alarm_rate_clean_cells | 0.000 | 0.000 | 10 |
| false_alarm_rate_genuine_change_cells | 0.000 | 0.000 | 10 |
| cell_precision | 1.000 | 0.000 | 10 |
| letter_error_sentence_contradicted | 1.000 | 0.000 | 10 |
| abstention_rate | 0.008 | 0.016 | 10 |
| a_coverage95 | 0.980 | 0.022 | 10 |
| f_coverage95 | 1.000 | 0.000 | 10 |
| detection_letter_number_error | 1.000 | 0.000 | 10 |
| detection_lab_shift | 0.425 | 0.308 | 10 |
| detection_image_artefact | 0.975 | 0.079 | 10 |
| detection_image_wrong_region | 1.000 | 0.000 | 4 |

## Failure taxonomy (all failures, automatically classified)

| Class | Count | Next step |
|---|---|---|
| lab_shift_below_detectability | 24 | add a paired-method check or a longer post-change baseline; report minimum detectable shift |
| image_artefact_undetected | 1 | add a detector for this artefact type or a plausibility check against labs |
