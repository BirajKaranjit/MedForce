# Representative cases (first match in sorted patient order; not cherry-picked)

## FALSE ALARM
patient `P9c1ef4cc`, reference `P9c1ef4cc-V06|labs`

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V04 | 2023-03-01 | 1.5 mg/L | 45.0 g/L (LAB-B) |  | 0.16 [0.00-0.43] | view_fault (labs) |
| V05 | 2023-07-16 | 2.4 mg/L | 46.0 g/L (LAB-B) | yes | 0.12 [0.00-0.33] | view_fault (labs) |
| V06 | 2023-10-21 | 2.8 mg/L | 46.0 g/L (LAB-B) |  | 0.14 [0.00-0.40] | view_fault (labs) |
| V07 | 2024-05-31 | 1.8 mg/L | 46.0 g/L (LAB-B) | yes | 0.15 [0.00-0.38] | view_fault (labs) |
| V08 | 2024-09-06 | 2.3 mg/L | 45.0 g/L (LAB-B) |  | 0.14 [0.00-0.40] | view_fault (labs) |

Checker at visit V06: **view_fault** (confidence 0.641). crp residual steps by -1.26 (z=-3.4) at the change of laboratory; before: 2 visits, after: 7


## MISSED: image_artefact (dropout)
patient `P83cc15d0`, reference `P83cc15d0-F00`

Injected (truth, evaluator only): `image_artefact` {'kind': 'dropout'}, severity 0.05, onset visit V03

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V01 | 2022-09-21 | 3.2 mg/L | 41.0 g/L (LAB-A) | yes | 0.28 [0.12-0.45] | agree |
| V02 | 2023-03-27 | <1.0 mg/L | 46.0 g/L (LAB-A) |  | 0.06 [0.00-0.20] | agree |
| V03 | 2023-06-09 | 1.5 mg/L | 44.0 g/L (LAB-A) | yes | 0.09 [0.00-0.25] | view_fault (letter) |
| V04 | 2023-09-04 | <1.0 mg/L | 44.0 g/L (LAB-A) |  | 0.06 [0.00-0.20] | agree |
| V05 | 2023-10-26 | 1.4 mg/L | 43.0 g/L (LAB-A) | yes | 0.12 [0.00-0.28] | agree |

Checker at visit V03: **view_fault** (confidence 0.99). L-P83cc15d0-V03-S008: dated value 724.0 10^9/L differs from the result of that date

- contradicted sentence: “On 25/03/2023 the platelet count measured 724 x 10^9/L.” — dated value 724.0 10^9/L differs from the result of that date

## MISSED: lab_shift (albumin_assay)
patient `P18322bd7`, reference `P18322bd7-F00`

Injected (truth, evaluator only): `lab_shift` {'lab_from': 'LAB-A', 'lab_to': 'LAB-B', 'variant': 'albumin_assay'}, severity 3.90, onset visit V07

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V05 | 2023-08-06 | 2.1 mg/L | 41.0 g/L (LAB-A) | yes | 0.22 [0.05-0.40] | view_fault (letter) |
| V06 | 2023-09-09 | 8.6 mg/L | 38.0 g/L (LAB-A) |  | 0.36 [0.18-0.55] | view_fault (letter) |
| V07 | 2024-03-31 |  | 42.0 g/L (LAB-B) | yes | 0.19 [0.00-0.40] | view_fault (letter) |
| V08 | 2024-06-26 | 10.0 mg/L | 39.0 g/L (LAB-B) |  | 0.39 [0.20-0.58] | agree |
| V09 | 2024-11-21 | 4.4 mg/L | 41.0 g/L (LAB-B) |  | 0.22 [0.05-0.40] | agree |

Checker at visit V07: **view_fault** (confidence 0.95). L-P18322bd7-V07-S007: claimed wall 60.0 mm differs from the measured 5.6 mm

- contradicted sentence: “MRE (28 Mar 2024): wall thickness 60 mm, no active inflammation.” — claimed wall 60.0 mm differs from the measured 5.6 mm

## MISSED: lab_shift (crp_unit_slip)
patient `P0d843829`, reference `P0d843829-F01`

Injected (truth, evaluator only): `lab_shift` {'lab_from': 'LAB-A', 'lab_to': 'LAB-B', 'variant': 'crp_unit_slip'}, severity 0.90, onset visit V03

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V01 | 2022-05-31 | 2.5 mg/L | 37.0 g/L (LAB-A) | yes | 0.28 [0.10-0.48] | agree |
| V02 | 2022-11-19 | 1.4 mg/L | 39.0 g/L (LAB-A) |  | 0.10 [0.00-0.28] | agree |
| V03 | 2023-01-28 | <1.0 mg/L | 40.0 g/L (LAB-B) | yes | 0.08 [0.00-0.25] | view_fault (image) |
| V04 | 2023-04-28 | <1.0 mg/L | 39.0 g/L (LAB-B) |  | 0.10 [0.00-0.30] | agree |
| V05 | 2023-07-30 | <1.0 mg/L | 41.0 g/L (LAB-B) |  | 0.11 [0.00-0.35] | agree |

Checker at visit V03: **view_fault** (confidence 0.85). image quality check failed: bowel not identifiable (severe artefact); ghosting artefact


## MISSED: lab_shift (hb_calibration)
patient `P171f2b1f`, reference `P171f2b1f-F00`

Injected (truth, evaluator only): `lab_shift` {'lab_from': 'LAB-A', 'lab_to': 'LAB-B', 'variant': 'hb_calibration'}, severity 5.37, onset visit V08

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V06 | 2024-05-06 | 1.4 mg/L | 41.0 g/L (LAB-A) | yes | 0.16 [0.00-0.35] | agree |
| V07 | 2024-08-17 | 16.0 mg/L | 35.0 g/L (LAB-A) |  | 0.52 [0.33-0.70] | agree |
| V08 | 2024-11-11 | 3.9 mg/L | 37.0 g/L (LAB-B) |  | 0.37 [0.20-0.58] | agree |
| V09 | 2025-01-26 | 22.0 mg/L | 37.0 g/L (LAB-B) |  | 0.58 [0.43-0.73] | agree |
| V10 | 2025-02-13 | 18.0 mg/L | 33.0 g/L (LAB-B) | yes | 0.59 [0.43-0.75] | view_fault (letter) |

Checker at visit V08: **agree** (confidence 0.7). the available views agree


## MISSED: letter_number_error (decimal_shift)
patient `P1951d423`, reference `P1951d423-F03`

Injected (truth, evaluator only): `letter_number_error` {'kind': 'decimal_shift', 'original': 6.0, 'shown': 1.0, 'target': 'imaging_wall_mm'}, severity 1.79, onset visit V08

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V06 | 2024-09-27 | 4.9 mg/L | 37.0 g/L (LAB-A) | yes | 0.36 [0.20-0.53] | agree |
| V07 | 2024-12-02 | 4.6 mg/L | 36.0 g/L (LAB-A) |  | 0.38 [0.23-0.55] | agree |
| V08 | 2025-01-15 | 8.3 mg/L | 36.0 g/L (LAB-A) | yes | 0.44 [0.28-0.60] | view_fault (image) |
| V09 | 2025-06-21 | 3.4 mg/L | 36.0 g/L (LAB-A) |  | 0.29 [0.12-0.48] | agree |
| V10 | 2025-08-04 | 3.1 mg/L | 38.0 g/L (LAB-A) | yes | 0.26 [0.10-0.43] | agree |

Checker at visit V08: **view_fault** (confidence 0.85). image quality check failed: bowel not identifiable (severe artefact); ghosting artefact


## MISSED: letter_number_error (proportional)
patient `P55493aa7`, reference `P55493aa7-F01`

Injected (truth, evaluator only): `letter_number_error` {'kind': 'proportional', 'original': 6.0, 'shown': 4.0, 'target': 'imaging_wall_mm'}, severity 0.41, onset visit V03

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V01 | 2022-09-23 | 19.0 mg/L | 35.0 g/L (LAB-A) |  | 0.60 [0.43-0.78] | agree |
| V02 | 2022-11-30 |  |  | yes | 0.42 [0.12-0.73] | agree |
| V03 | 2023-04-28 | 1.6 mg/L | 42.0 g/L (LAB-A) |  | 0.16 [0.00-0.38] | agree |
| V04 | 2023-07-07 | 3.0 mg/L | 43.0 g/L (LAB-B) |  | 0.23 [0.05-0.40] | agree |
| V05 | 2023-12-26 | 1.5 mg/L | 44.0 g/L (LAB-B) | yes | 0.16 [0.00-0.35] | agree |

Checker at visit V03: **agree** (confidence 0.7). the available views agree


## caught: image_artefact (banding)
patient `P1951d423`, reference `P1951d423-F00`

Injected (truth, evaluator only): `image_artefact` {'kind': 'banding'}, severity 0.92, onset visit V00

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V00 | 2022-09-25 | 63.0 mg/L | 30.0 g/L (LAB-A) | yes | 0.88 [0.73-1.00] | view_fault (image) |
| V01 | 2022-11-26 | 4.5 mg/L | 33.0 g/L (LAB-A) |  | 0.46 [0.25-0.73] | view_fault (letter) |
| V02 | 2023-04-07 | 1.4 mg/L | 38.0 g/L (LAB-A) | yes | 0.18 [0.03-0.38] | agree |

Checker at visit V00: **view_fault** (confidence 0.85). image quality check failed: banding artefact


## caught: image_artefact (dropout)
patient `P14cdcddb`, reference `P14cdcddb-F00`

Injected (truth, evaluator only): `image_artefact` {'kind': 'dropout'}, severity 0.31, onset visit V00

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V00 | 2022-09-13 | 86.0 mg/L | 41.0 g/L (LAB-A) | yes | 0.71 [0.25-0.98] | view_fault (image) |
| V01 | 2023-01-20 | 1.8 mg/L | 45.0 g/L (LAB-A) | yes | 0.16 [0.00-0.38] | agree |
| V02 | 2023-06-05 | 2.8 mg/L | 43.0 g/L (LAB-A) |  | 0.17 [0.00-0.38] | agree |

Checker at visit V00: **view_fault** (confidence 0.85). image quality check failed: signal dropout


## caught: image_artefact (ghost)
patient `P05db6643`, reference `P05db6643-F00`

Injected (truth, evaluator only): `image_artefact` {'kind': 'ghost'}, severity 0.69, onset visit V03

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V01 | 2022-12-20 | 0.61 mg/dL | 42.0 g/L (LAB-A) |  | 0.35 [0.18-0.53] | agree |
| V02 | 2023-07-14 | 0.15 mg/dL | 45.0 g/L (LAB-A) | yes | 0.08 [0.00-0.23] | agree |
| V03 | 2024-01-19 | <0.1 mg/dL | 47.0 g/L (LAB-A) | yes | 0.04 [0.00-0.18] | view_fault (image) |
| V04 | 2024-03-29 | 0.15 mg/dL | 44.0 g/L (LAB-A) |  | 0.10 [0.00-0.25] | agree |
| V05 | 2024-06-10 | 0.25 mg/dL | 43.0 g/L (LAB-A) |  | 0.16 [0.00-0.33] | agree |

Checker at visit V03: **view_fault** (confidence 0.85). image quality check failed: bowel not identifiable (severe artefact); ghosting artefact


## caught: image_wrong_region (wrong_region)
patient `P29d31ed7`, reference `P29d31ed7-F00`

Injected (truth, evaluator only): `image_wrong_region` {'kind': 'wrong_region'}, severity 1.00, onset visit V07

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V05 | 2024-02-03 | <1.0 mg/L | 4.0 g/dL (LAB-A) |  | 0.09 [0.00-0.28] | agree |
| V06 | 2024-02-26 | 1.0 mg/L | 4.5 g/dL (LAB-B) |  | 0.12 [0.00-0.33] | view_fault (labs) |
| V07 | 2024-09-21 | 1.6 mg/L | 4.4 g/dL (LAB-B) | yes | 0.21 [0.03-0.53] | view_fault (letter) |
| V08 | 2025-04-15 | 1.7 mg/L | 4.2 g/dL (LAB-B) | yes | 0.19 [0.03-0.40] | view_fault (labs) |
| V09 | 2025-06-27 | <1.0 mg/L | 4.4 g/dL (LAB-B) |  | 0.14 [0.00-0.43] | view_fault (labs) |

Checker at visit V07: **view_fault** (confidence 0.99). L-P29d31ed7-V07-S005: dated value 0.1 mg/L differs from the result of that date

- contradicted sentence: “On 26th February 2024 the blood results were: C-reactive protein 0.1 mg/L, albumin 4.5 g/dL, haemoglobin 140 g/L and platelet count 284 x10^9/L.” — dated value 0.1 mg/L differs from the result of that date

## caught: lab_shift (albumin_assay)
patient `P0e76d1a3`, reference `P0e76d1a3-F00`

Injected (truth, evaluator only): `lab_shift` {'lab_from': 'LAB-A', 'lab_to': 'LAB-B', 'variant': 'albumin_assay'}, severity 3.90, onset visit V07

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V05 | 2024-04-03 | 1.3 mg/L | 43.0 g/L (LAB-A) |  | 0.12 [0.00-0.30] | agree |
| V06 | 2024-05-24 | 2.3 mg/L | 45.0 g/L (LAB-A) |  | 0.18 [0.03-0.35] | view_fault (letter) |
| V07 | 2024-07-13 | 3.0 mg/L | 39.0 g/L (LAB-B) |  | 0.28 [0.08-0.53] | view_fault (labs) |
| V08 | 2024-12-13 | 2.5 mg/L | 39.0 g/L (LAB-B) | yes | 0.23 [0.05-0.43] | view_fault (labs) |
| V09 | 2025-03-08 | 2.2 mg/L | 38.0 g/L (LAB-B) |  | 0.27 [0.08-0.55] | view_fault (labs) |

Checker at visit V07: **view_fault** (confidence 0.709). alb residual steps by -4.20 (z=-4.1) at the change of laboratory; before: 7 visits, after: 4


## caught: lab_shift (crp_unit_slip)
patient `P43132e16`, reference `P43132e16-F02`

Injected (truth, evaluator only): `lab_shift` {'lab_from': 'LAB-A', 'lab_to': 'LAB-B', 'variant': 'crp_unit_slip'}, severity 0.90, onset visit V03

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V01 | 2023-01-22 | 2.7 mg/L | 39.0 g/L (LAB-A) | yes | 0.19 [0.03-0.38] | view_fault (image) |
| V02 | 2023-04-14 | 1.9 mg/L | 38.0 g/L (LAB-A) |  | 0.19 [0.03-0.38] | agree |
| V03 | 2023-08-17 | <1.0 mg/L | 3.9 g/dL (LAB-B) | yes | 0.25 [0.03-0.48] | view_fault (letter) |
| V04 | 2023-12-24 | <1.0 mg/L | 3.8 g/dL (LAB-B) | yes | 0.21 [0.03-0.43] | view_fault (image) |
| V05 | 2024-01-09 | <1.0 mg/L | 3.7 g/dL (LAB-B) |  | 0.26 [0.03-0.55] | view_fault (labs) |

Checker at visit V03: **view_fault** (confidence 0.99). L-P43132e16-V03-S012: dated value 529.0 10^9/L differs from the result of that date

- contradicted sentence: “Platelet count was 529 x10^9/L on 14th August 2023.” — dated value 529.0 10^9/L differs from the result of that date

## caught: letter_number_error (decimal_shift)
patient `P0abb8ac0`, reference `P0abb8ac0-F00`

Injected (truth, evaluator only): `letter_number_error` {'kind': 'decimal_shift', 'original': 4.0, 'shown': 40.0, 'target': 'albumin'}, severity 2.30, onset visit V03

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V01 | 2023-03-16 | 5.7 mg/L | 4.0 g/dL (LAB-A) | yes | 0.34 [0.18-0.50] | agree |
| V02 | 2023-07-29 | 2.6 mg/L | 4.2 g/dL (LAB-A) | yes | 0.23 [0.08-0.40] | agree |
| V03 | 2023-11-21 | 3.4 mg/L | 4.0 g/dL (LAB-A) |  | 0.24 [0.05-0.43] | view_fault (letter) |
| V04 | 2024-01-22 | 3.0 mg/L | 4.2 g/dL (LAB-B) |  | 0.22 [0.05-0.40] | agree |
| V05 | 2024-04-19 | 2.2 mg/L | 3.9 g/dL (LAB-B) |  | 0.23 [0.05-0.45] | agree |

Checker at visit V03: **view_fault** (confidence 0.99). L-P0abb8ac0-V03-S006: dated value 40.0 g/dL differs from the result of that date

- contradicted sentence: “On 18 November 2023 the albumin measured 40.0 g/dL.” — dated value 40.0 g/dL differs from the result of that date

## caught: letter_number_error (digit_swap)
patient `P0e76d1a3`, reference `P0e76d1a3-F02`

Injected (truth, evaluator only): `letter_number_error` {'kind': 'digit_swap', 'original': 43.0, 'shown': 34.0, 'target': 'albumin'}, severity 0.23, onset visit V06

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V04 | 2023-12-25 | 1.6 mg/L | 44.0 g/L (LAB-A) | yes | 0.13 [0.00-0.30] | agree |
| V05 | 2024-04-03 | 1.3 mg/L | 43.0 g/L (LAB-A) |  | 0.12 [0.00-0.30] | agree |
| V06 | 2024-05-24 | 2.3 mg/L | 45.0 g/L (LAB-A) |  | 0.18 [0.03-0.35] | view_fault (letter) |
| V07 | 2024-07-13 | 3.0 mg/L | 39.0 g/L (LAB-B) |  | 0.28 [0.08-0.53] | view_fault (labs) |
| V08 | 2024-12-13 | 2.5 mg/L | 39.0 g/L (LAB-B) | yes | 0.23 [0.05-0.43] | view_fault (labs) |

Checker at visit V06: **view_fault** (confidence 0.785). L-P0e76d1a3-V06-S005: dated value 34.0 g/L differs from the result of that date

- contradicted sentence: “On 2 Apr 2024 the blood results were: CRP 1.3 mg/l, albumin 34 g/l, Hb 126 g/l and platelets 268 x 10^9/L.” — dated value 34.0 g/L differs from the result of that date

## caught: letter_number_error (proportional)
patient `P0e76d1a3`, reference `P0e76d1a3-F01`

Injected (truth, evaluator only): `letter_number_error` {'kind': 'proportional', 'original': 4.0, 'shown': 2.0, 'target': 'imaging_wall_mm'}, severity 0.69, onset visit V03

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V01 | 2022-12-25 | 4.9 mg/L | 38.0 g/L (LAB-A) |  | 0.41 [0.23-0.62] | agree |
| V02 | 2023-04-09 |  | 42.0 g/L (LAB-A) | yes | 0.15 [0.00-0.38] | agree |
| V03 | 2023-09-27 | 1.6 mg/L | 46.0 g/L (LAB-A) |  | 0.11 [0.00-0.33] | view_fault (letter) |
| V04 | 2023-12-25 | 1.6 mg/L | 44.0 g/L (LAB-A) | yes | 0.13 [0.00-0.30] | agree |
| V05 | 2024-04-03 | 1.3 mg/L | 43.0 g/L (LAB-A) |  | 0.12 [0.00-0.30] | agree |

Checker at visit V03: **view_fault** (confidence 0.67). L-P0e76d1a3-V03-S008: claimed wall 2.0 mm differs from the measured 4.4 mm

- contradicted sentence: “The MRE on 8 Apr 2023 demonstrated no active inflammation with ileal wall thickness 2 mm.” — claimed wall 2.0 mm differs from the measured 4.4 mm

## genuine change, lagging view (no fault raised)
patient `P24f75c82`, reference `P24f75c82-V08`

| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |
|---|---|---|---|---|---|---|
| V06 | 2024-07-21 | 1.4 mg/L | 40.0 g/L (LAB-A) |  | 0.12 [0.00-0.28] | view_fault (letter) |
| V07 | 2024-10-04 | 1.1 mg/L | 45.0 g/L (LAB-A) | yes | 0.09 [0.00-0.25] | agree |
| V08 | 2024-12-12 | 22.0 mg/L | 39.0 g/L (LAB-A) | yes | 0.45 [0.20-0.65] | lagging_change (image) |
| V09 | 2025-04-26 | 3.2 mg/L | 39.0 g/L (LAB-A) |  | 0.21 [0.05-0.38] | agree |
| V10 | 2025-06-27 | <1.0 mg/L | 39.0 g/L (LAB-A) | yes | 0.10 [0.00-0.30] | agree |

Checker at visit V08: **lagging_change** (confidence 0.7). image reflects an earlier disease state; consistent once observation delay is modelled (z_lag=0.7, z_nolag=1.0, z_if_no_fibrosis=0.7, fibrosis estimate=0.22)

