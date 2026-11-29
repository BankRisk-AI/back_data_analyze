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
| H1a ensembles beat LR | dPR-AUC (pooled OOF, bank-cluster bootstrap) 95% CI lower bound > 0 | RF -0.058 [-0.147, +0.029]; XGB -0.078 [-0.166, +0.003]; not supported | RF +0.035 [-0.042, +0.159] (Holm p 0.32); XGB +0.050 [-0.035, +0.163] (Holm p 0.32); fold Wilcoxon p 0.31 / 0.50 (n=5) | not supported |
| H1b ML vs rule R1 at equal alert volume | recall difference (final test) CI lower bound > 0 | diff +0.128 [0.000, 0.333] (R1 alerts on 98% of rows); not supported | R1 margin 2.5 pp chosen on training rows alerts on 0.4% of test rows (2 rows); recall ML 0.00, R1 0.00; diff +0.00 [0.00, 0.00] | not supported (degenerate: R1 catches none of the 21 test events) |
| H2 lead time before R0 breach | Wilcoxon (one-sided) needs >= 5 non-zero lead differences, else descriptive | 0 evaluated of 8 breach banks; exploratory | 8 breach banks, 0 evaluated (4 no pre-breach score, 3 no alert before the breach, 1 already alerting at its first score); operating point (F2 on OOF) 0.173 | descriptive only |
| H3 levels vs levels + trend (chapter 3 definition) | ROC-AUC increase, Wilcoxon on CV folds, p < 0.05 (chapter 3) | T3 implementation: PR-AUC dPR -0.0005 [-0.106, +0.133]; not supported (see deviations below) | XGB: mean CV dROC-AUC +0.008 (folds 0.000, -0.004, -0.001, +0.043, +0.002); Wilcoxon exploratory (4 non-zero folds, exact one-sided p 0.44, smallest possible 0.0625); test dROC-AUC -0.019 [-0.114, +0.046] (bank bootstrap); secondary dPR-AUC -0.004 [-0.050, +0.025] | not supported |
| H4 (BNM pilot) | - | pending | not evaluated | not evaluated |
| H5 (SHAP families) | - | computed in T3 | not evaluated in T-7 (outside H1-H3) | not evaluated |

H3 as chapter 3 defines it (T-7c) is the H3 result. Chapter 3: trend variables = quarterly/annual loan growth and the change in the NPL ratio (Table 3.4: `npl_ratio_delta_qoq`, `loan_growth_qoq`, `loan_growth_yoy` = "Trend"); test = same algorithm and hyperparameters on levels vs levels + trend; criterion = ROC-AUC increase significant at p < 0.05, Wilcoxon on CV folds. T-7: trend = `loan_growth_yoy:raw` (the only Table 3.4 trend variable among the 7); A = the other 6 features, B = all 7; hyperparameters of the primary search, no re-search; same CV and test rows. Per-fold ROC-AUC of the selected XGB (A / B): 2016 0.917 / 0.917; 2017 0.857 / 0.853; 2018 0.579 / 0.578; 2019 0.753 / 0.796; 2020 0.747 / 0.749; mean 0.771 / 0.779. Fold 2016 is identical because `loan_growth_yoy` is missing for that training window. Only 4 folds differ, so the one-sided exact Wilcoxon cannot go below p = 0.0625 and is reported as exploratory under the T3 convention (n >= 5); informative p on the 4 non-zero differences = 0.44. Verdict: **not supported**. LR (same rule, C=0.1 L1): mean CV dROC-AUC -0.0001, test dROC-AUC +0.004 [-0.004, +0.011]; not supported. Details: `hypotheses.json: H3`; `scripts/ml/t7/h3_chapter3.py`. The two earlier mappings (`:vol` as trend; literal T3 columns, `npl_ratio:rank` as trend) are kept in `hypotheses.json` as `H3_superseded_mapping_1_vol` and `H3_superseded_mapping_2_literal_T3_columns` and are superseded.

**Implementation deviates from the chapter 3 definition (T3 pipeline, `scripts/hypotheses/h3.py`; T3 verdict not rerun or changed).** The code treats as level every dataset column without `_rank` and without `_change12m` (so base columns, including `loan_growth_yoy`, and the `_missing` indicators), and as trend the `_rank` and `_change12m` columns of all indicators. Deviations: (1) `loan_growth_yoy` / `loan_growth_qoq` are levels in T3, trend in chapter 3; (2) `_rank` columns are trend in T3, not in chapter 3; (3) the NPL change enters as `npl_ratio_change12m` (12-month), not `npl_ratio_delta_qoq`; (4) the metric tested is PR-AUC (bank-cluster bootstrap dPR CI, Wilcoxon on fold PR-AUC as complement), chapter 3 asks for ROC-AUC with Wilcoxon p < 0.05; (5) T3 re-searches 60 configurations for the levels-only model, chapter 3 says same hyperparameters. The T3 H3 verdict (not supported) therefore rests on a different comparison than chapter 3 defines.

## Feature rule and NPL-change variants (training data only)

No NPL-change variant passed the feature rule (`scripts/analyses/feature_cards.py: RULE`; card numbers in the F report): `npl_ratio:chg` coverage 59% in training, AUC 0.59 [0.48, 0.72], sign stability 75%, KS within training 0.08: **dropped, no signal** (CI lower bound below 0.5); `npl_ratio:chg_rank` AUC 0.51 [0.38, 0.64], stability 75%: **dropped, no signal**. Loan growth changes were dropped as well (`loan_growth_yoy:chg` AUC 0.51 [0.39, 0.62], `loan_growth_qoq:chg` 0.57 [0.43, 0.73], coverage below 50% in training). So only `loan_growth_yoy:raw` of the chapter 3 trend variables is among the 7 features.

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
