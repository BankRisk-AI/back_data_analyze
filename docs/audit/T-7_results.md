# T-7 results — revised design (post-hoc)

Everything below is **T-7 revised design (post-hoc)**. T3 (`data/ml/reference/`, LR, test ROC 0.595, PR-AUC 0.206 on its own label) stays the
pre-specified primary result; the pre-specified hypothesis criteria are unchanged. The labels of T3 and T-7 differ, so every
comparison with T3 is descriptive. Design choices and what they looked at: `docs/ml/T-7_decisions.md`.
Artefacts: `data/ml/T7_final/` (model, model card, dataset + manifest, `results.json`, `hypotheses.json`, `README.md`).

Provenance: git HEAD `fc4ab58c889eceb6a3ca7a7375bd3a221702f847`; panel hash of `eba` `71b718f15d65862e8565aac134421494950f8d3670429ddc6dfaedb121d09333`; config sha256 (combined) `24c2b883ab0c678fd0736a857217315d4a002805e7ce25829db18491a6ce11dd`
(`panel.yaml` `0274504a53611315…`, `bank_crosswalk.yaml` `41e884e1336ef0cf…`, eba_rules profiles incl. frozen v1.1 unchanged; full list in `results.json`).
Seeds fixed (model 20261121, CV groups 20261121, bootstrap 20261121, 2000 replicates).

## 1. Dataset (checkpoint passed)

Semiannual grid, non-specialist banks, economic bank = approved crosswalk group else bank_id, label `weak_12m_e3weak_exits_noscope`
(imported from `scripts/analyses/events.label_rows`, not re-implemented), 7 point-in-time features (`validity.FINAL`).

| number | analysis | T-7 |
|---|---|---|
| labelled rows | 2,099 | 2,099 |
| event rows | 88 | 88 |
| episodes | 49 | 49 |
| economic banks with an episode | 37 | 37 |
| E4 rows | 23 | 23 |
| test rows / events | 529 / 21 | 529 / 21 |

Train (<= 2020-12): 1,375 rows, 64 events; embargo 2021; test 2022-2024. Tail cut-offs from training periods:
CET1 change <= -0.0256, NPL change >= +0.0059; 95 windows set to unknown (scope change).
Economic banks: 143 in train, 117 in test, 102 in both.
Checks on the real data (`results.json: checks`): features at t recomputed from rows <= t: 0 differences;
label inputs (windows, E4, scope) at t recomputed from rows <= t+12 months for 20 periods: 0 differences.
Tests: `tests/unit/test_t7_dataset.py` (label equality with the analysis, no feature uses a row after t, no economic bank's training rows in a CV validation fold of the same bank, tie handling of top-10%).

## 2. Selected model and CV scores

Rule (pre-specified, `ml_design.md`): best mean validation PR-AUC. CV: 5 years 2016-2020 (train <= year-2), validation rows of one of 5 economic-bank
groups are never scored by a model trained on that group; PR-AUC of the pooled scores per year, mean over years. No test data in any choice.

| model | configurations | mean PR-AUC | 2016 | 2017 | 2018 | 2019 | 2020 | selected parameters |
|---|---|---|---|---|---|---|---|---|
| LR | 10 | 0.210 | 0.300 | 0.260 | 0.059 | 0.293 | 0.136 | `{"penalty": "l1", "solver": "liblinear", "C": 0.1}` |
| RF | 60 | 0.202 | 0.302 | 0.403 | 0.069 | 0.099 | 0.136 | `{"max_depth": 10, "min_samples_leaf": 1, "max_features": "log2"}` |
| XGB | 60 | 0.221 | 0.399 | 0.383 | 0.049 | 0.133 | 0.142 | `{"n_estimators": 300, "max_depth": 4, "learning_rate": 0.01, "subsample": 0.9, "colsample_bytree": 1.0, "reg_lambda": 1}` |

**Selected: XGB** (mean CV PR-AUC 0.221), refitted on all 1,375 training rows. The margin to LR (0.210) and RF (0.202) is small
(H1a below finds no significant difference); on the test period LR scores higher than XGB, but test data did not enter the selection.

## 3. Test metrics (2022-2024, 529 rows, 21 events, 117 economic banks, 26 countries)

Cells: point estimate [95% CI bootstrap by economic bank] / [95% CI bootstrap by country]. Top 10% = the 10% highest scores of the test set (ties fractional).
Brier scores of class-weighted models are not calibrated probabilities.

### Candidates
| model | ROC-AUC | PR-AUC (base rate 0.040) | Brier | recall top 10% | precision top 10% |
|---|---|---|---|---|---|
| LR | 0.798 [0.720, 0.871] / [0.698, 0.895] | 0.112 [0.047, 0.279] / [0.039, 0.382] | 0.105 [0.079, 0.134] / [0.073, 0.146] | 0.19 [0.00, 0.48] / [0.00, 0.60] | 0.08 [0.00, 0.20] / [0.00, 0.24] |
| RF | 0.685 [0.517, 0.809] / [0.455, 0.818] | 0.079 [0.028, 0.189] / [0.021, 0.209] | 0.039 [0.017, 0.064] / [0.012, 0.073] | 0.19 [0.00, 0.40] / [0.00, 0.43] | 0.08 [0.00, 0.17] / [0.00, 0.17] |
| **XGB (selected)** | 0.753 [0.597, 0.858] / [0.494, 0.862] | 0.099 [0.041, 0.191] / [0.030, 0.207] | 0.043 [0.023, 0.065] / [0.019, 0.070] | 0.38 [0.16, 0.54] / [0.14, 0.55] | 0.15 [0.04, 0.23] / [0.02, 0.25] |

### Baselines (same test rows)
| model | ROC-AUC | PR-AUC (base rate 0.040) | Brier | recall top 10% | precision top 10% |
|---|---|---|---|---|---|
| recurrence rule (24 m) | 0.586 [0.469, 0.668] / [0.450, 0.649] | 0.061 [0.019, 0.151] / [0.011, 0.156] | 0.095 [0.051, 0.142] / [0.051, 0.153] | 0.26 [0.04, 0.41] / [0.00, 0.38] | 0.10 [0.01, 0.22] / [0.00, 0.24] |
| npl_ratio:rank alone | 0.771 [0.671, 0.864] / [0.662, 0.882] | 0.149 [0.042, 0.324] / [0.034, 0.360] | 0.318 [0.270, 0.368] / [0.230, 0.420] | 0.29 [0.08, 0.54] / [0.09, 0.60] | 0.11 [0.02, 0.24] / [0.02, 0.28] |
| LR on 11 raw levels | 0.764 [0.635, 0.887] / [0.626, 0.895] | 0.094 [0.042, 0.204] / [0.041, 0.159] | 0.121 [0.100, 0.147] / [0.098, 0.142] | 0.29 [0.00, 0.59] / [0.08, 0.57] | 0.11 [0.00, 0.26] / [0.02, 0.19] |

Reading: the 21 events make every interval wide. `npl_ratio:rank` alone has a ROC-AUC (0.771) and PR-AUC (0.149) not below those of the selected model;
the recurrence rule is weakest in ROC-AUC. The model is not shown to beat the single-feature baseline.

## 4. Sensitivities (numbers only; selected family XGB, same pipeline incl. CV search)
| model | ROC-AUC | PR-AUC (base rate 0.040) | Brier | recall top 10% | precision top 10% |
|---|---|---|---|---|---|
| selected model (XGB), 7 features | 0.753 [0.597, 0.858] / [0.494, 0.862] | 0.099 [0.041, 0.191] / [0.030, 0.207] | 0.043 [0.023, 0.065] / [0.019, 0.070] | 0.38 [0.16, 0.54] / [0.14, 0.55] | 0.15 [0.04, 0.23] / [0.02, 0.25] |
| a) without sovereign_hhi:raw (6) | 0.731 [0.650, 0.796] / [0.607, 0.820] | 0.091 [0.035, 0.206] / [0.025, 0.184] | 0.046 [0.027, 0.067] / [0.023, 0.073] | 0.24 [0.07, 0.37] / [0.00, 0.32] | 0.09 [0.02, 0.20] / [0.00, 0.20] |
| b) plus rwa_density:rz (8) | 0.776 [0.656, 0.872] / [0.610, 0.859] | 0.120 [0.035, 0.318] / [0.026, 0.309] | 0.040 [0.020, 0.062] / [0.017, 0.066] | 0.29 [0.00, 0.52] / [0.00, 0.44] | 0.11 [0.00, 0.25] / [0.00, 0.25] |
| c) without HSH episode 2015-12 | 0.768 [0.623, 0.866] / [0.540, 0.864] | 0.102 [0.039, 0.214] / [0.029, 0.208] | 0.040 [0.019, 0.064] / [0.015, 0.070] | 0.24 [0.10, 0.43] / [0.12, 0.44] | 0.09 [0.02, 0.21] / [0.02, 0.21] |
| d) LR with country dummies | 0.751 [0.635, 0.850] / [0.573, 0.874] | 0.085 [0.033, 0.193] / [0.022, 0.261] | 0.104 [0.071, 0.139] / [0.061, 0.156] | 0.19 [0.00, 0.43] / [0.00, 0.55] | 0.08 [0.00, 0.19] / [0.00, 0.22] |
|    reference: LR without dummies | 0.798 [0.720, 0.871] / [0.698, 0.895] | 0.112 [0.047, 0.279] / [0.039, 0.382] | 0.105 [0.079, 0.134] / [0.073, 0.146] | 0.19 [0.00, 0.48] / [0.00, 0.60] | 0.08 [0.00, 0.20] / [0.00, 0.24] |

CV mean PR-AUC: a) 0.225, b) 0.213, c) 0.221 (1 row set to unknown; 1 HSH episode found), d) 0.211.
d) shows how much a country effect changes the LR; with dummies the test ROC-AUC is 0.751 against 0.798 without: no gain from country identity on the test period.

## 5. Known distress cases (`validity.KNOWN_CASES`), selected model

Alert = score in the top 10% of the rows scored in that period. Scores are out-of-fold (CV) for 2016-2020 and from the final model afterwards;
2014-2015 and unlabelled rows are not scored out of sample. First alert in the 24 months before the case date; lead in months from the reference date and from the
approximate publication date (`validity.published`; a value <= 0 means the first alert is only visible at or after the event date).

| case | date | first alert | lead from reference date | lead from publication |
|---|---|---|---|---|
| Monte dei Paschi | 2017-06-30 | 2016-12-31 (out-of-fold (CV)) | 6 | -6 |
| Banco Popular | 2017-06-07 | no scored row in the 24 months before | - | - |
| Veneto Banca | 2017-06-25 | 2016-06-30 (out-of-fold (CV)) | 12 | 6 |
| Popolare di Vicenza | 2017-06-25 | 2016-06-30 (out-of-fold (CV)) | 12 | 6 |
| Carige | 2019-01-02 | 2017-06-30 (out-of-fold (CV)) | 19 | 13 |
| Norddeutsche Landesbank | 2019-12-31 | no alert | - | - |
| Caixa Geral | 2017-03-31 | 2016-06-30 (out-of-fold (CV)) | 9 | 3 |
| Sberbank Europe | 2022-02-28 | no alert | - | - |
| HSH | 2018-11-28 | 2017-06-30 (out-of-fold (CV)) | 17 | 11 |
| Banco Mare Nostrum | 2017-12-29 | 2016-12-31 (out-of-fold (CV)) | 12 | 0 |
| Novo Banco | 2017-10-18 | 2016-06-30 (out-of-fold (CV)) | 16 | 10 |
| ABLV | 2018-02-23 | no alert | - | - |
| Etruria | 2015-11-22 | not in panel | - | - |
| Banca Marche | 2015-11-22 | not in panel | - | - |
| Piraeus | 2015-12-31 | no scored row in the 24 months before | - | - |
| National Bank of Greece | 2015-12-31 | no scored row in the 24 months before | - | - |
| Alpha | 2015-12-31 | no scored row in the 24 months before | - | - |
| Eurobank | 2015-12-31 | no scored row in the 24 months before | - | - |
| Popolare di Bari | 2019-12-31 | not in panel | - | - |

8 of 19 cases alerted; 3 had scored rows but no alert (NordLB, Sberbank Europe, ABLV); 5 had no scored row in the window (Banco Popular, Piraeus, NBG, Alpha, Eurobank:
their window rows are 2014-2015 reports or unlabelled rows, which are not scored out of sample); 3 not in the panel under that name (Etruria, Banca Marche, Popolare di Bari).
Cases are few, partly selected for being known, and their windows overlap the CV years of the model; read as illustration.

## 6. Hypotheses (criteria unchanged, `scripts/hypotheses`)

| hypothesis | criterion | T3 result (`data/ml/reference/hypotheses.json`) | T-7 result | verdict T-7 |
|---|---|---|---|---|
| H1a ensembles beat LR | pooled out-of-time CV predictions, paired bank-cluster bootstrap: 95% CI of dPR-AUC > 0 **and** dROC-AUC >= 0.03 for at least one ensemble (Table 3.2) | RF -0.058 [-0.147, +0.029]; XGB -0.078 [-0.166, +0.003]; not supported | RF +0.035 [-0.042, +0.159] (Holm p 0.32); XGB +0.050 [-0.035, +0.163] (Holm p 0.32); fold Wilcoxon p 0.31 / 0.50 (n=5) | not supported (RF: dPR CI includes 0, dROC +0.040 >= 0.03; XGB: dPR CI includes 0, dROC +0.007 < 0.03) |
| H1b ML vs rule R1 at equal alert volume | recall difference (final test) CI lower bound > 0 | diff +0.128 [0.000, 0.333] (R1 alerts on 98% of rows); not supported | R1 margin 2.5 pp chosen on training rows alerts on 0.4% of test rows (2 rows); recall ML 0.00, R1 0.00; diff +0.00 [0.00, 0.00] | not supported (degenerate: R1 catches none of the 21 test events) |
| H2 lead time before R0 breach | Wilcoxon (one-sided) needs >= 5 non-zero lead differences, else descriptive | 0 evaluated of 8 breach banks; exploratory | 8 breach banks, 0 evaluated (4 no pre-breach score, 3 no alert before the breach, 1 already alerting at its first score); operating point (F2 on OOF) 0.173 | descriptive only |
| H3 levels vs levels + trend | same algorithm and tuning budget; 95% CI of dPR-AUC (pooled out-of-time CV predictions, paired bank bootstrap) > 0; dROC-AUC and fold Wilcoxon complementary (Table 3.2) | T3: PR-AUC -0.0005 [-0.106, +0.133]; not supported | XGB: pooled CV dPR-AUC -0.003 [-0.026, +0.006], dROC-AUC +0.001 [-0.006, +0.007]; fold Wilcoxon exploratory (4 non-zero folds); test period dPR-AUC -0.004 [-0.050, +0.025] | not supported |
| H4 (BNM pilot) | - | pending | not evaluated | not evaluated |
| H5 SHAP families | grouped mean abs SHAP per Table 3.6 family on test-period predictions; supported if Capital and Earnings are the top two | Asset_quality 0.0067 > Capital 0.0030, Earnings rank 3; not supported (out-of-fold rows, Growth separate) | XGB: Earnings 0.623 > Asset quality 0.518 > Concentration 0.326 > Capital 0.239; Liquidity empty | not supported |

H3 as chapter 3 (Table 3.2) defines it (T-7e) is the H3 result. Trend = `loan_growth_yoy:raw` (Table 3.6: loan growth is "Asset quality (trend)"; the only trend variable among the 7 features). A = the other 6 features, B = all 7. Same algorithm and tuning budget: A has its own search (same space, same CV; XGB 60 configurations, LR 10), B is the primary search. Primary criterion: 95% CI of dPR-AUC on pooled out-of-time CV predictions (paired bank-cluster bootstrap, 1074 rows) > 0. Selected XGB: pooled dPR-AUC -0.003 [-0.026, +0.006], dROC-AUC +0.001 [-0.006, +0.007]. Verdict: **not supported**. Per fold PR-AUC (complementary; fold-wise Wilcoxon has 4 non-zero differences, exploratory under the T3 convention n >= 5):

| fold | A (6 features) | B (7 features) | B - A |
|---|---|---|---|
| 2016 | 0.399 | 0.399 | +0.000 |
| 2017 | 0.388 | 0.383 | -0.005 |
| 2018 | 0.053 | 0.049 | -0.004 |
| 2019 | 0.296 | 0.133 | -0.163 |
| 2020 | 0.136 | 0.142 | +0.006 |

Mean CV PR-AUC A 0.254, B 0.221: without the trend feature the CV score is not lower (the 2019 fold decides). Test period, reported separately: dPR-AUC -0.004 [-0.050, +0.025], dROC-AUC -0.019 [-0.122, +0.048]. LR check: pooled CV dPR-AUC +0.000 [-0.001, +0.001], test dPR-AUC -0.000 [-0.030, +0.015]; not supported. The T-7c version (ROC-AUC, same hyperparameters) and the two earlier mappings are kept in `hypotheses.json` as `H3_superseded_mapping_1_vol`, `_2_literal_T3_columns`, `_3_T7c_roc_same_hyperparameters`. Code `scripts/ml/t7/chapter3.py`.

**Implementation deviates from the chapter 3 definition (T3 pipeline; T3 verdicts not rerun or changed).** Real deviations from the current chapter 3:
1. H3: loan growth (`loan_growth_yoy`, `loan_growth_qoq`) is treated as a level in T3 (`h3.py` keeps every column without `_rank` / `_change12m`); chapter 3 lists it as "Asset quality (trend)".
2. H3: `_rank` columns are treated as trend in T3; chapter 3 does not list them.
3. H3: the NPL change enters as the 12-month change (`npl_ratio_change12m`) instead of `npl_ratio_delta_qoq`; this is a semiannual-grid adaptation, not a deviation of substance.
4. H5: T3 explains out-of-fold rows of the CV folds (`h5.py: _oof_shap`, 1,059 rows); chapter 3 says test-period predictions of the winning model.
5. H5: T3's primary families (`config/ml.yaml: shap_families`) have Growth as a separate family; chapter 3 puts loan growth in Asset quality (merged only in T3's sensitivity grouping).
Not deviations (removed from the earlier list): the metric (chapter 3 asks for PR-AUC for H3, as T3 tests) and the re-search of the levels-only model (chapter 3: same tuning budget; T3 uses the same budget, `h3_budget` 60).

## Feature rule and NPL-change variants (training data only)

No NPL-change variant passed the feature rule (`scripts/analyses/feature_cards.py: RULE`; card numbers in the F report): `npl_ratio:chg` coverage 59% in training, AUC 0.59 [0.48, 0.72], sign stability 75%, KS within training 0.08: **dropped, no signal** (CI lower bound below 0.5); `npl_ratio:chg_rank` AUC 0.51 [0.38, 0.64], stability 75%: **dropped, no signal**. Loan growth changes were dropped as well (`loan_growth_yoy:chg` AUC 0.51 [0.39, 0.62], `loan_growth_qoq:chg` 0.57 [0.43, 0.73], coverage below 50% in training). So only `loan_growth_yoy:raw` of the chapter 3 trend variables is among the 7 features.

## H5 — SHAP families (T-7e, Table 3.6)

Chapter 3: mean |SHAP| of each variable on the test-period predictions of the winning model, averaged within each Table 3.6 family; supported if Capital and Earnings are the top two. Families as Table 3.6 (Capital: cet1, tier1, total_capital, leverage; Asset quality: npl_ratio, npl_ratio_delta_qoq, stage2_share, loan_growth_qoq, loan_growth_yoy; Earnings: roe; Liquidity: lcr; Concentration: sovereign_hhi, nace_hhi). `loan_growth_yoy:raw` is in Asset quality, there is no Growth family. **Liquidity has no feature** (no LCR in the EBA transparency data, none among the 7): the family is empty and not ranked. Selected XGB, TreeExplainer, 529 test rows, log-odds:

| family | features | mean abs SHAP | rank |
|---|---|---|---|
| Earnings | roe_annualised:raw, roe_annualised:vol | 0.623 | 1 |
| Asset quality | npl_ratio:rank, npl_ratio:vol, loan_growth_yoy:raw | 0.518 | 2 |
| Concentration | sovereign_hhi:raw | 0.326 | 3 |
| Capital | total_capital_ratio:rz | 0.239 | 4 |
| Liquidity | none (no LCR in the EBA data) | - | not ranked |

**Verdict: not supported** (Capital rank 4 of 4 ranked families; Earnings and Asset quality are the top two). LR check (LinearExplainer, background `shap_background.csv`):

| family (LR) | mean abs SHAP | rank |
|---|---|---|
| Asset quality | 0.426 | 1 |
| Capital | 0.366 | 2 |
| Concentration | 0.282 | 3 |
| Earnings | 0.153 | 4 |

LR check: Capital and Earnings are not the top two either. Figure `data/ml/T7_final/shap_families.png` (regenerated); the T-7d version with a Growth family is kept as `H5_superseded_T7d` in `hypotheses.json`. T3 H5 used out-of-fold rows and a separate Growth family (deviations 4 and 5 above), so the comparison with T3 (Asset_quality 0.0067 > Capital 0.0030) is descriptive.

## Publication-aligned sensitivity (T-7d, numbers only, no new model)

Each test row is scored at its publication date (`validity.published`, about 1 December of the edition year); the score is the selected model's (features are point in time). Months left = months from publication to t+12: June dates 6, December dates 0.
Event date = t+12 for E2/E3 rows (the change is measured then), the last report for E4-only rows.

| rows | n | events | ROC-AUC [bank CI] | PR-AUC [bank CI] (base rate) | recall top 10% [bank CI] |
|---|---|---|---|---|---|
| all test rows | 529 | 21 | 0.753 [0.597, 0.858] | 0.099 [0.041, 0.191] (0.040) | 0.38 [0.158, 0.538] |
| >= 6 months of the window left after publication (June dates) | 320 | 11 | 0.761 [0.607, 0.867] | 0.083 [0.035, 0.177] (0.034) | 0.27 [0.000, 0.500] |

Events starting after publication: 19 of 21 test events (the other 2 are exits before the publication date). Recall of those 19 in the top 10% of the pooled test scores: 0.37 [0.182, 0.583] (bank bootstrap).
Reading: on the June rows (the only ones with a usable window after publication) ROC-AUC is similar (0.76), PR-AUC and recall are lower; with 11 events this is not distinguishable from the full test set. December rows keep no window after publication.

## Implausible-value sensitivity (T-7d, numbers only, no model file)

Bank-periods breaking any `validity.PLAUSIBILITY` rule (122 in the panel) dropped from the train and test rows (49 train rows, 11 test rows); labels and the features of the other rows unchanged; XGB, same hyperparameters, refitted.

| | rows | events | ROC-AUC [bank CI] | PR-AUC [bank CI] |
|---|---|---|---|---|
| selected model, all rows | 529 | 21 | 0.753 [0.597, 0.858] | 0.099 [0.041, 0.191] |
| implausible rows dropped | 518 | 20 | 0.759 [0.603, 0.860] | 0.095 [0.037, 0.200] |

Unchanged within the intervals (59 of 64 training events remain).

## Audit of CV purging, groups, Wilcoxon and Holm (AUDIT-ML)

Code: `scripts/ml/t7/models.py:35-42` (`fold_masks`), `:59-70` (`cv_one`), `:73-` (`search`); `scripts/ml/t7/audit_shap.py` (fold table, recomputed from the data). Fold = validation year Y (2016-2020) x bank group g (5 groups of economic banks); the table pools the five groups per year.

| validation year | training years (gap year) | training rows / events per fold | validation rows / events / economic banks | training windows reaching the validation year | validation banks in training |
|---|---|---|---|---|---|
| 2016 | 2014-2014 (gap 2015) | 74-78 / 6-8 | 217 / 9 / 116 | 0 | 0 |
| 2017 | 2014-2015 (gap 2016) | 231-246 / 18-24 | 221 / 8 / 116 | 0 | 0 |
| 2018 | 2014-2016 (gap 2017) | 401-423 / 24-31 | 220 / 6 / 115 | 0 | 0 |
| 2019 | 2014-2017 (gap 2018) | 570-602 / 29-38 | 214 / 4 / 117 | 0 | 0 |
| 2020 | 2014-2018 (gap 2019) | 737-783 / 33-43 | 202 / 12 / 108 | 0 | 0 |

- **Purging / embargo:** the training mask is `(design.years <= year - 2)` (`models.py:39`), so the latest training window (December Y-2 + 12 months) ends in December Y-1, before the validation year starts; year Y-1 is a gap year inside CV. Measured: 0 training windows reach the validation year in all 25 folds. Purging is therefore built in; no purging step was added and nothing was rerun.
- **Groups:** validation-group banks are excluded from the training rows of the same fold: `(design.groups != g)` (`models.py:39`), validation rows `(design.groups == g)` (`:40`); measured overlap of validation and training economic banks: 0 in every fold. Groups are assigned per economic bank (`dataset.py:121-125`).
- **Search and selection:** hyperparameter search (`models.py:73-`) and selection (`run.py:207`) use the same folds (`fold_masks`) and the same mean PR-AUC that is reported as CV score; there is no nesting, so the reported CV score of the selected configuration is optimistically biased by the search (60 configurations).
- **Residual leakage (unchanged):** the label tail cut-offs are global (training periods <= 2020, `events.py:172`), not refitted per fold.
- **Wilcoxon:** `wilcoxon_one_sided` (`scripts/hypotheses/stats.py:60-71`): exact, one-sided (alternative greater), zero differences dropped, fewer than 5 left = "exploratory" without p. Run on per-year PR-AUC differences (5 CV years): H1a RF-LR p 0.3125 (n=5), XGB-LR p 0.5 (n=5) (`hypotheses.py:45`); H3 (chapter 3 mapping) XGB n=4 exploratory, LR n=2 exploratory; H2 n=0 exploratory. The T-7c ROC-AUC Wilcoxon (superseded) was also n=4.
- **Holm:** applied to H1a: `holm_adjust` on the two one-sided bootstrap p-values of dPR-AUC (RF, XGB vs LR) (`hypotheses.py:41-43`, `stats.py:74`): adjusted p 0.32 for both. It is not applied to the Wilcoxon p-values (complementary, n=5) nor to H3 (single comparison). Nothing was missing, so no change.
- **Bootstrap:** hypotheses: 2,000 paired bank-cluster resamples, seed 20261121 (dROC seed+1) (`config/ml.yaml:119-120`, `stats.py:22-40`); test metric CIs: 2,000 resamples by economic bank (seed 20261121) and by country (seed+1) (`evaluate.py:10-11,41-63`).
- **Leakage checks in `results.json: checks`:** (1) the 7 features at 5 periods recomputed from rows <= t: 0 differences; (2) label inputs (windows, E4, scope, ends-weak flags) at 20 periods recomputed from rows <= t+12 months: 0 differences. Unit tests (`tests/unit/test_t7_dataset.py`): label equality with the analysis, features point in time, no bank leaks into its own CV fold. `results.json: audit_cv` now also holds the fold table.

## SHAP completion (selected XGB)

Beeswarm on the 529 test rows: `data/ml/T7_final/shap_beeswarm.png`.

Waterfalls for the first top-10% alert of four known cases. None of them has a test-period score (their alerts are 2016-2017), so each uses its **out-of-fold** score: the fold model of that year and bank group explains the row.

| case | first alert | figure | log-odds | largest contributions |
|---|---|---|---|---|
| Monte dei Paschi | 2016-12-31 | `shap_case_monte_dei_paschi.png` | 2.82 (base 0.14) | npl_ratio:rank +1.49, roe_annualised:raw +0.62, total_capital_ratio:rz +0.58 |
| Veneto Banca | 2016-06-30 | `shap_case_veneto_banca.png` | 3.07 (base 0.18) | npl_ratio:rank +1.97, roe_annualised:raw +0.50, total_capital_ratio:rz +0.43 |
| HSH | 2017-06-30 | `shap_case_hsh.png` | 0.63 (base 0.11) | npl_ratio:rank +1.69, total_capital_ratio:rz -0.39, sovereign_hhi:raw -0.29 |
| Novo Banco | 2016-06-30 | `shap_case_novo_banco.png` | 2.70 (base 0.14) | npl_ratio:rank +1.48, total_capital_ratio:rz +0.63, roe_annualised:raw +0.45 |

`npl_ratio:rank` is the largest contribution in all four cases (HSH: a high rank outweighs lower capital and sovereign terms).

Stability of the family ranking per CV year (out-of-fold SHAP of each fold model on its own validation rows; Table 3.6 families, Liquidity empty):

| year | rows | ranking (mean abs SHAP) | Capital and Earnings top two |
|---|---|---|---|
| 2016 | 217 | Capital > Asset quality > Earnings > Concentration | no |
| 2017 | 221 | Asset quality > Capital > Earnings > Concentration | no |
| 2018 | 220 | Asset quality > Earnings > Capital > Concentration | no |
| 2019 | 214 | Asset quality > Earnings > Concentration > Capital | no |
| 2020 | 202 | Asset quality > Concentration > Earnings > Capital | no |
| pooled_oof | 1074 | Asset quality > Capital > Earnings > Concentration | no |

Asset quality is first in 4 of 5 years (Capital in 2016, when training had one year); Earnings and Capital alternate in places 2-4. Capital and Earnings are never the top two in any year, in line with the H5 verdict (not supported).

## Indicators at t and publication

Chapter 3 already states the simplification that indicators at t are available to the supervisor at t (the original reporting precedes the EBA publication). The publication-aligned sensitivity supports it: on the June rows, the only ones with at least 6 months of the window left after publication, ROC-AUC is 0.761 (all test rows 0.753), PR-AUC and recall are lower with 11 events (see above).

## Reading the results

- The selected model (XGB, chosen by validation PR-AUC) does not exceed `npl_ratio:rank` alone on the test period (ROC 0.753 vs 0.771, PR-AUC 0.099 vs 0.149).
- Differences between the models (CV 0.202-0.221; test intervals of LR, RF, XGB) lie inside the confidence intervals; H1a finds no significant difference.
- The gain over T3 is not an unbiased out-of-sample gain: labels were chosen with test-period data visible and the labels differ.
- Country-cluster CIs are wider than bank CIs; the selected model's ROC-AUC lower bound by country is 0.49, so chance-level discrimination cannot be excluded.

## 7. Comparison with `data/ml/reference/` (descriptive)

| | T3 (pre-specified) | T-7 (post-hoc) |
|---|---|---|
| label | E2_or_E3, R0-compliant rows, 544 test rows, 39 positives (7.2%) | weak_12m_e3weak_exits_noscope, 529 test rows, 21 events (4.0%) |
| bank identity | bank_id | economic bank |
| model | LR | XGB (LR 0.798 / 0.112 on test) |
| test ROC-AUC | 0.595 | 0.753 |
| test PR-AUC | 0.206 | 0.099 (base rate 0.040) |

PR-AUC depends on the base rate and the label, so 0.206 vs 0.099 is not a ranking of the two designs. T-7 labels and features were
chosen with test-period results visible (decision log rows 5, 7): the higher ROC-AUC is not an unbiased out-of-sample gain.

## 8. Limitations

- Publication lag 6-15 months (`validity_semiannual_weak_12m_e3weak_exits_noscope.txt` §2): a model score at t is usable only after the exercise is published.
- 73% of episodes have no part of the 12-month window left after publication (same report, §2 summary); lead from publication is <= 0 or small for several known cases.
- 21 test events (8 + 10 + 3 over 3 years): all CIs are wide; PR-AUC 0.099 vs base rate 0.040 with a bank-CI lower bound of 0.041.
- Country concentration: the top 3 countries hold 23 of 49 episodes (report §7); the country CI is wider than the bank CI for several metrics.
- Post-hoc label choices (E3 "weak", 12-month horizon chosen after test results were seen; E2 "weak", E4 and the scope rule were also chosen with test-period data visible).
- CV: the 2016 fold trains on 2014 only; tail cut-offs of the label are global (training periods <= 2020) and not refitted per fold (as T3).
- CV difference between the three families is small (0.202-0.221); the selection of XGB is by the pre-specified rule, not by evidence of superiority (H1a).
- Known cases are scored out-of-fold for 2016-2020 only and partly unscored; the top-10% alert rule is per period.
- H1b: the R1 margin chosen by F2 on T-7 training rows (2.5 pp) is almost silent on the test period, so the equal-volume comparison is uninformative.
- Brier scores belong to class-weighted models.
