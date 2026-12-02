# BNM-ML-1 results: the frozen T-7 model applied to Moldovan banks (exploratory)

Run `data/bnm/ml_explore/` (written once, protected), design `docs/design/bnm_ml.md` (sections 1-5 and the amendments 4a / 5a written before scoring). Model `thesis-T7-final-xgb` (`data/ml/T7_final/model.joblib`, sha256 `917803d4c4eedb10…`), threshold **0.172820** (F2-optimal threshold (beta=2) on the pooled out-of-fold validation predictions 2016-2020 of the T-7 model (card operating_point_validation_f2); the test rows play no part in it). DRSB1 export sha256 `b7389763880a9857…`, `eba_bnm` panel hash `256e039d0795708f…`, git head `f89fbe0d0d` (the adapter and this run were not yet committed: script sha256 `f79eb252a249d6dd…`, cases sha256 `8e7a504de37a3336…`).

**Experimental: EU model, not validated on Moldova.** No performance metric exists or is claimed (no labels). The scores are not probabilities for Moldova, `sovereign_hhi` is missing in every row, ROE is a proxy with a different definition (see the limitations at the end).

Scored: 243 semiannual rows (22 periods, June and December 2015-2025), 14 banks, nothing written to any database. Loan growth check: the adapter's values equal `eba_bnm` on 392 cells (max abs diff 0.0).

## 1. Per period

| period | banks | at or above threshold | share | median score | highest score (bank) |
|---|---|---|---|---|---|
| 2015-06-30 | 14 | 5 | 36% | 0.051 | 0.924 (banca_economii) |
| 2015-12-31 | 11 | 3 | 27% | 0.068 | 0.518 (eximbank) |
| 2016-06-30 | 11 | 3 | 27% | 0.072 | 0.448 (bcr) |
| 2016-12-31 | 11 | 1 | 9% | 0.079 | 0.669 (eximbank) |
| 2017-06-30 | 11 | 1 | 9% | 0.072 | 0.437 (eximbank) |
| 2017-12-31 | 11 | 2 | 18% | 0.072 | 0.630 (eximbank) |
| 2018-06-30 | 11 | 1 | 9% | 0.085 | 0.282 (eximbank) |
| 2018-12-31 | 11 | 2 | 18% | 0.080 | 0.743 (victoriabank) |
| 2019-06-30 | 11 | 0 | 0% | 0.076 | 0.169 (eximbank) |
| 2019-12-31 | 11 | 1 | 9% | 0.068 | 0.246 (energbank) |
| 2020-06-30 | 11 | 4 | 36% | 0.070 | 0.549 (energbank) |
| 2020-12-31 | 11 | 1 | 9% | 0.065 | 0.519 (energbank) |
| 2021-06-30 | 11 | 0 | 0% | 0.071 | 0.172 (eximbank) |
| 2021-12-31 | 11 | 0 | 0% | 0.072 | 0.111 (moldindconbank) |
| 2022-06-30 | 11 | 0 | 0% | 0.069 | 0.128 (moldindconbank) |
| 2022-12-31 | 11 | 1 | 9% | 0.064 | 0.325 (comertbank) |
| 2023-06-30 | 11 | 1 | 9% | 0.066 | 0.174 (comertbank) |
| 2023-12-31 | 11 | 1 | 9% | 0.064 | 0.511 (comertbank) |
| 2024-06-30 | 11 | 4 | 36% | 0.070 | 0.606 (comertbank) |
| 2024-12-31 | 11 | 4 | 36% | 0.075 | 0.559 (bcr) |
| 2025-06-30 | 10 | 0 | 0% | 0.055 | 0.169 (comertbank) |
| 2025-12-31 | 10 | 1 | 10% | 0.068 | 0.431 (comertbank) |

All rows: 36 of 243 at or above the threshold (14.8%; the EU test rows had 37 of 529 = 7.0% at this threshold). The share is a description of where the EU operating point falls on BNM rows, not an alert rate to be trusted.

Rows at or above the threshold by bank: eximbank 8, comertbank 7, bcr 5, energbank 5, eurocreditbank 3, victoriabank 3, otp 2, banca_economii 1, banca_sociala 1, unibank 1.

## 2. Score path of every bank

![score paths](BNM_ML_files/score_paths.png)

Shaded = listed regime (BNM page, `config/bnm/ml_cases.yaml`); dotted orange line = escalation (Moldindconbank 2016-10-20 early intervention, maib and Victoriabank 2016-10-04 intensive supervision); solid orange line = licence withdrawal 2015-10-16 (the three failed banks have one row, 2015-06).

## 3. Reference cases (rule of docs/design/bnm_ml.md section 5 and 5a)

Label rule: *consistent* = at least one pre-start row at or above the threshold or among the 3 highest of its period (the top 27% at 11 banks); *inconsistent* = every pre-start row in the lower half (rank > n/2) and below the threshold; *inconclusive* = otherwise. Fewer than 2 pre-start rows: *not labelled*. No pre-start row (regime starts before the first row 2015-06-30): *descriptive only*, never labelled. Descriptive, not a test.

| case | bank | regime (BNM page) | pre-start rows | label | in-regime rows | in-regime: rows ≥ threshold | median rank / banks | median score − comparison median |
|---|---|---|---|---|---|---|---|---|
| banca_economii_licence | banca_economii | licence_withdrawal 2015-10-16 → open | 1 | **not labelled** | 0 | 0 | – | – |
| banca_sociala_licence | banca_sociala | licence_withdrawal 2015-10-16 → open | 1 | **not labelled** | 0 | 0 | – | – |
| unibank_licence | unibank | licence_withdrawal 2015-10-16 → open | 1 | **not labelled** | 0 | 0 | – | – |
| maib_special_supervision | maib | special_then_intensive_supervision 2015-06-11 → 2019-04-04 | 0 | **descriptive only** | 8 | 0 | 6 / 11 | -0.004 |
| victoriabank_special_supervision | victoriabank | special_then_intensive_supervision 2015-06-11 → 2018-08-22 | 0 | **descriptive only** | 7 | 1 | 3 / 11 | +0.030 |
| moldindconbank_supervision_and_early_intervention | moldindconbank | special_supervision_then_early_intervention 2015-06-11 → 2020-02-10 | 0 | **descriptive only** | 10 | 0 | 6 / 11 | +0.002 |
| energbank_early_intervention | energbank | early_intervention 2019-01-11 → 2023-01-20 | 8 | **inconclusive** | 8 | 3 | 3 / 11 | +0.039 |

Comparison group (A2): the banks of the period not under any listed regime in that period, without the bank itself; fewer than 3 → "no comparison group". Size per period:

(periods with at least one case row)

| period | comparison group size by case (min – max) |
|---|---|
| 2015-06-30 | 10 – 11 |
| 2015-12-31 | 7 – 8 |
| 2016-06-30 | 7 – 8 |
| 2016-12-31 | 7 – 8 |
| 2017-06-30 | 7 – 8 |
| 2017-12-31 | 7 – 8 |
| 2018-06-30 | 7 – 8 |
| 2018-12-31 | 8 – 9 |
| 2019-06-30 | 9 – 9 |
| 2019-12-31 | 9 – 9 |
| 2020-06-30 | 10 – 10 |
| 2020-12-31 | 10 – 10 |
| 2021-06-30 | 10 – 10 |
| 2021-12-31 | 10 – 10 |
| 2022-06-30 | 10 – 10 |
| 2022-12-31 | 10 – 10 |

### Energbank: the only labelled case (pre-start rows, regime from 2019-01-11)

| bank | period | banks | score | rank | ≥ threshold | comparison n | comparison median | score − median |
|---|---|---|---|---|---|---|---|---|
| energbank | 2015-06-30 | 14 | 0.066 | 6 | no | 10 | 0.243 | -0.177 |
| energbank | 2015-12-31 | 11 | 0.069 | 5 | no | 7 | 0.047 | +0.022 |
| energbank | 2016-06-30 | 11 | 0.080 | 4 | no | 7 | 0.072 | +0.009 |
| energbank | 2016-12-31 | 11 | 0.039 | 11 | no | 7 | 0.079 | -0.041 |
| energbank | 2017-06-30 | 11 | 0.072 | 7 | no | 7 | 0.071 | +0.001 |
| energbank | 2017-12-31 | 11 | 0.071 | 7 | no | 7 | 0.068 | +0.002 |
| energbank | 2018-06-30 | 11 | 0.072 | 7 | no | 7 | 0.067 | +0.004 |
| energbank | 2018-12-31 | 11 | 0.039 | 10 | no | 8 | 0.083 | -0.043 |

### Failed banks 2015: the single pre-withdrawal row (not labelled; fraud of 2014 predates the data)

| bank | period | banks | score | rank | ≥ threshold | comparison n | comparison median | score − median |
|---|---|---|---|---|---|---|---|---|
| banca_economii | 2015-06-30 | 14 | 0.924 | 1 | yes | 10 | 0.056 | +0.868 |
| banca_sociala | 2015-06-30 | 14 | 0.920 | 2 | yes | 10 | 0.056 | +0.865 |
| unibank | 2015-06-30 | 14 | 0.877 | 3 | yes | 10 | 0.056 | +0.822 |

### Rows while under a regime, descriptive only (maib, Victoriabank, Moldindconbank, and Energbank in regime)

| bank | period | banks | score | rank | ≥ threshold | comparison n | comparison median | score − median |
|---|---|---|---|---|---|---|---|---|
| maib | 2015-06-30 | 14 | 0.039 | 11 | no | 11 | 0.066 | -0.027 |
| maib | 2015-12-31 | 11 | 0.068 | 6 | no | 8 | 0.058 | +0.010 |
| maib | 2016-06-30 | 11 | 0.062 | 9 | no | 8 | 0.072 | -0.010 |
| maib | 2016-12-31 | 11 | 0.065 | 8 | no | 8 | 0.076 | -0.011 |
| maib | 2017-06-30 | 11 | 0.099 | 4 | no | 8 | 0.072 | +0.027 |
| maib | 2017-12-31 | 11 | 0.072 | 6 | no | 8 | 0.070 | +0.002 |
| maib | 2018-06-30 | 11 | 0.085 | 6 | no | 8 | 0.069 | +0.016 |
| maib | 2018-12-31 | 11 | 0.068 | 7 | no | 9 | 0.080 | -0.012 |
| victoriabank | 2015-06-30 | 14 | 0.058 | 7 | no | 11 | 0.066 | -0.008 |
| victoriabank | 2015-12-31 | 11 | 0.038 | 8 | no | 8 | 0.058 | -0.020 |
| victoriabank | 2016-06-30 | 11 | 0.185 | 3 | yes | 8 | 0.072 | +0.113 |
| victoriabank | 2016-12-31 | 11 | 0.135 | 3 | no | 8 | 0.076 | +0.059 |
| victoriabank | 2017-06-30 | 11 | 0.099 | 3 | no | 8 | 0.072 | +0.028 |
| victoriabank | 2017-12-31 | 11 | 0.099 | 4 | no | 8 | 0.070 | +0.030 |
| victoriabank | 2018-06-30 | 11 | 0.131 | 3 | no | 8 | 0.069 | +0.062 |
| moldindconbank | 2015-06-30 | 14 | 0.039 | 10 | no | 11 | 0.066 | -0.027 |
| moldindconbank | 2015-12-31 | 11 | 0.154 | 4 | no | 8 | 0.058 | +0.096 |
| moldindconbank | 2016-06-30 | 11 | 0.067 | 7 | no | 8 | 0.072 | -0.006 |
| moldindconbank | 2016-12-31 | 11 | 0.170 | 2 | no | 8 | 0.076 | +0.094 |
| moldindconbank | 2017-06-30 | 11 | 0.072 | 6 | no | 8 | 0.072 | +0.001 |
| moldindconbank | 2017-12-31 | 11 | 0.072 | 5 | no | 8 | 0.070 | +0.003 |
| moldindconbank | 2018-06-30 | 11 | 0.097 | 4 | no | 8 | 0.069 | +0.027 |
| moldindconbank | 2018-12-31 | 11 | 0.104 | 4 | no | 9 | 0.080 | +0.025 |
| moldindconbank | 2019-06-30 | 11 | 0.052 | 8 | no | 9 | 0.076 | -0.024 |
| moldindconbank | 2019-12-31 | 11 | 0.040 | 9 | no | 9 | 0.068 | -0.027 |
| energbank | 2019-06-30 | 11 | 0.102 | 5 | no | 9 | 0.076 | +0.026 |
| energbank | 2019-12-31 | 11 | 0.246 | 1 | yes | 9 | 0.068 | +0.179 |
| energbank | 2020-06-30 | 11 | 0.549 | 1 | yes | 10 | 0.067 | +0.482 |
| energbank | 2020-12-31 | 11 | 0.519 | 1 | yes | 10 | 0.065 | +0.454 |
| energbank | 2021-06-30 | 11 | 0.071 | 6 | no | 10 | 0.071 | +0.000 |
| energbank | 2021-12-31 | 11 | 0.078 | 4 | no | 10 | 0.071 | +0.007 |
| energbank | 2022-06-30 | 11 | 0.121 | 2 | no | 10 | 0.069 | +0.052 |
| energbank | 2022-12-31 | 11 | 0.063 | 7 | no | 10 | 0.067 | -0.005 |

### Descriptive reading (no test, no performance claim)

- **Energbank** (8 pre-start rows, 2015-06 … 2018-12): label *inconclusive*. No pre-start row is at or above the threshold (highest 0.080) and the best rank is 4 of 11 (2016-06); ranks 5 and 4 are in the upper half, the others (6, 11, 7, 7, 7, 10) in the lower half. After the start (regime 2019-01-11), the rows 2019-12, 2020-06 and 2020-12 are at or above the threshold with rank 1 (0.246, 0.549, 0.519); these rows are not pre-start rows and are not part of the label.
- **Failed banks 2015**: in their single pre-withdrawal row (2015-06, 3 of 7 features) Banca de Economii, Banca Sociala and Unibank have the three highest scores of 14 (0.924, 0.920, 0.877). Not labelled (one row each, the fraud of 2014 predates the data): this is a description of one row, not early warning.
- **maib, Victoriabank, Moldindconbank** (under a regime from 2015-06-11, before the first row): described only. Median rank in regime 6, 3 and 6 of 11; Victoriabank is at or above the threshold once (2016-06, 0.185) and is ranked 3 or 4 in five of its seven regime rows; Moldindconbank has rank 2 in 2016-12 (0.170, just below the threshold 0.1728) and is mid-table otherwise; maib is mid-table.
- The rows at or above the threshold are concentrated on banks that are in no listed regime: eximbank 8, comertbank 7, bcr 5 rows (out of 36). They are not reference cases, no BNM source describes a problem there, and they carry the same unvalidated inputs; they are not claimed as findings.

## 4. Sensitivities

Primary: 36 rows at or above the threshold. Every variant is scored on all 243 rows.

| variant | what changes | rows ≥ threshold | rows changing status | to alert | from alert | max abs score change |
|---|---|---|---|---|---|---|
| S1_1.0 | sovereign_hhi = 1.0 (**assumption, not data**: banks hold almost only Moldovan government securities) | 43 | 7 | 7 | 0 | 0.064 |
| S1_median | sovereign_hhi = 0.432 (training median) | 35 | 9 | 4 | 5 | 0.266 |
| S1_p10 | sovereign_hhi = 0.152 (training p10) | 21 | 15 | 0 | 15 | 0.579 |
| S1_p90 | sovereign_hhi = 0.813 (training p90) | 41 | 5 | 5 | 0 | 0.064 |
| S2_no_npl_vol_across_2016 | npl_ratio:vol missing where its window crosses 2016Q1-Q2 | 37 | 1 | 1 | 0 | 0.033 |
| S3_no_roe | roe_annualised:raw and :vol missing | 9 | 31 | 2 | 29 | 0.713 |

Reading: the alert status of a BNM row depends strongly on the two inputs the data cannot give faithfully. The ROE inputs (S3) change the status of 31 rows and the score by up to 0.71; the sovereign value (S1) changes it by up to 0.58. The primary run is therefore one point of a wide band, not an estimate.

## 5. Limitations (from docs/design/bnm_ml.md section 5; what is not claimed)

- No recall, precision, ROC-AUC, PR-AUC or any performance figure, no hypothesis test: BNM has no usable event labels.
- No calibrated probability for Moldova: the model and the threshold come from EU banks and the EU base rate; a score at or above 0.172820 means "above the EU operating point" only.
- No early-warning claim for the three failed banks: one pre-withdrawal row each (2015-06), 3 of 7 features, the 2014 fraud predates the data.
- maib, Victoriabank and Moldindconbank were under a regime from 2015-06-11, before the first semiannual row: described, never labelled. Only Energbank (8 pre-start rows) is labelled.
- The triggers of the regimes were ownership transparency, irregularities and risky lending, not financial ratios alone; the model uses seven ratio features, so "inconsistent" is an expected outcome and "consistent" would not show that the model sees the governance problem.
- `sovereign_hhi` is missing in every row (no BNM source); the default branch of the stored XGB sends it to the high-concentration side in 82% of its splits. S1 bounds the effect; S1 = 1.0 is an assumption.
- ROE is the DRSB1 ROE on average equity, not RoCET1; loan growth is nominal lei growth including FX revaluation; NPL follows Regulation 231/2011, not EBA NPE; capital changes definition at 2018Q3.
- 10-14 banks per period: `rank` is coarse (steps of 1/n) and `rz` uses a median and IQR of 10-14 values; "top 3 of the period" is the top 27% at 11 banks (21% at 14, 30% at 10).
- No change to H4 and no reinterpretation of the H4 statuses; the rule engine results (`data/bnm/H4_run`) are untouched.
- Results are in `data/bnm/ml_explore/` (file, not `ml_prediction`); any display must carry the label "experimental, EU model, not validated on Moldova" (BNM-ML-2).
