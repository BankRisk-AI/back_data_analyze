# Chapter 6 inputs: final design T-7 (CH6-DATA, 2026-11-30)

Read-only. Database: SELECT only (`eba`; the active panel and the `alert` table). Nothing in `data/ml/T7_final` was changed.
Numbers marked **[stored]** are read from a stored file (file and key given); **[recomputed]** were computed now by a scratch script
from stored inputs (the scratch script is in the session scratchpad, not in the repository) and are labelled as such.
Checks that the recomputation is faithful: the 19 known-case records recomputed with my scores equal `results.json:772-994` field by field;
the H2 status of all 8 breach banks equals `hypotheses.json:297-` ; the CV mean PR-AUC of LR, RF and XGB equals `results.json:cv.*.mean_pr_auc`.

Files copied unchanged to `docs/thesis/ch6_files/`: `results.json`, `hypotheses.json`, `model_card.json`, `shap_beeswarm.png`, `shap_families.png`,
`shap_case_hsh.png`, `shap_case_monte_dei_paschi.png`, `shap_case_novo_banco.png`, `shap_case_veneto_banca.png`, `oof_predictions.csv`, `validation_threshold.json`,
`bnm_H4_summary.json` (= `data/bnm/H4_run/summary.json`), `bnm_H4_descriptive_breaches.csv` (= `data/bnm/H4_run/descriptive_breaches.csv`),
`bnm_H4_sensitivity_npl_eba_summary.json` (= `data/bnm/H4_run/sensitivity_npl_eba/summary.json`), `validity_semiannual_weak_12m_e3weak_exits_noscope.txt`,
`learning_curve_...png`, `countries_...png`, `exits_...png` (same suffix `semiannual_weak_12m_e3weak_exits_noscope`, from `scripts/analyses/report/`).
`results.json` in the bundle has no `known_cases` for the F2 mode and no rule benchmark: those two come from section 3 and 5 below ([recomputed]).

## 1. Design in one place
Label `weak_12m_e3weak_exits_noscope`; 7 features; model XGB (selected by best mean CV PR-AUC, `results.json:selected_model`, `selection_rule`); train rows 1,375 with 64 events, test rows 529 with 21 events (`results.json:dataset`: `train_rows`, `train_events`, `test_rows`, `test_events`).
Test period 2022-01-01 .. 2024-12-31, embargo year 2021 (`manifest.json:split`). Alert modes in the app (`model_card.json` in the registry, not in the bundle): default `top_10pct_per_period`; fixed threshold 0.172820 = F2-optimal on the out-of-fold validation predictions (`validation_threshold.json:threshold`, `f2_oof` 0.3776, `oof_rows` 1,074, `oof_events` 39).

## 2. Base rates and PR-AUC lift
Base rate = events / rows.
| sample | rows | events | base rate | source |
|---|---|---|---|---|
| validation, pooled out-of-fold 2016-2020 | 1,074 | 39 | 0.03631 | `validation_threshold.json:oof_rows`, `oof_events` (39/1074); `oof_predictions.csv` has 1,375 train rows of which 1,074 carry an OOF score |
| test 2022-2024 | 529 | 21 | 0.03970 | `results.json:candidates.*.base_rate` = 0.039698, `n_rows`, `n_events` |
(The other 301 of the 1,375 training rows never lie in a validation fold: years <= 2015 and the first fold needs training years <= year-2.)

PR-AUC lift = PR-AUC / base rate of the same sample.
| model | test PR-AUC [stored] (`results.json:candidates.<m>.pr_auc`) | test lift | validation pooled-OOF PR-AUC [recomputed] | validation lift | CV mean PR-AUC [stored] (`results.json:cv.<m>.mean_pr_auc`) | lift of CV mean vs pooled base |
|---|---|---|---|---|---|---|
| LR | 0.1124 | 2.83 | 0.1350 | 3.72 | 0.2096 | 5.77 |
| RF | 0.0792 | 1.99 | 0.1703 | 4.69 | 0.2018 | 5.56 |
| XGB | 0.0988 | 2.49 | 0.1848 | 5.09 | 0.2212 | 6.09 |
Notes. (a) The stored CV score is the **mean over five years of the yearly PR-AUC** (each year pooled over five bank groups); it is not the PR-AUC of the pooled OOF predictions, so dividing it by the pooled base rate (last column) overstates the lift: yearly base rates differ, and years with few events give high yearly PR-AUC (2016: 0.399, 2017: 0.383, 2018: 0.049, XGB, `model_card.json:cv_scores.pr_auc_by_year`). Use the pooled column for a like-for-like lift. (b) The pooled OOF PR-AUC of LR and RF are [recomputed] with the stored best parameters (`results.json:cv.<m>.params`), canonical row order; XGB's pooled OOF equals `oof_predictions.csv`. (c) Test ROC-AUC: LR 0.798, RF 0.685, XGB 0.753 (`results.json:candidates.<m>.roc_auc`); T-7 selected XGB by the validation rule, not by test.

## 3. Rule benchmark on the 529 T-7 test rows [recomputed]
Rows = `dataset.csv split=test` (= `data.test()` of `scripts/ml/t7/dataset.py`), events 21. Panel rows of the active `eba` version; R0/R1 from `eba_rules.public` with `regulatory_levels.yaml`; the eu_eba levels from the stored `alert` table.
| rule | alerts | events caught | precision | recall |
|---|---|---|---|---|
| (a) R0 (any ratio below its alert level) | 0 | 0 | n/a | 0 |
| (b) R1, margin 0.025 (the T-7 margin, `hypotheses.json:H1b.r1_margin`, chosen on training F2 0.306) | 2 | 0 | 0.000 | 0 |
| (c1) eu_eba v1.1 profile, amber + red | 307 | 19 | 0.062 | 0.905 |
| (c2) eu_eba v1.1 profile, red only | 22 | 6 | 0.273 | 0.286 |
Profile check: the `alert` table has 4,367 rows, all with profile `eu_eba`, sha256 prefix `28a28fa0f89d` = `app/modules/eba_rules/config/profiles/eu_eba_v1.1.yaml` (copy in `docs/thesis/ch5_files/eu_eba_v1.1.yaml`). Levels over the 529 test rows: green 222, amber 285, red 22, not_evaluated 0.
Reading: R0 never fires in the test period (no bank is below an R0 level after 2019, see section 4), R1 at 0.025 fires twice. The profile's amber level covers 58% of test rows (307 of 529), so its recall of 0.905 comes with 94% false alarms; red only is closer to the ML volume.
For comparison, the ML modes on the same rows (app registry, model_id 1, test rows 529): `results.json:candidates.XGB` pooled top 10% = 53 alerts, 8 caught, precision 0.1509, recall 0.3810 [stored; cut chosen on the test scores, a descriptive upper reference]; `top_10pct_per_period` = 57 alerts, 6 caught, precision 0.105, recall 0.286; fixed validation threshold = 37 alerts, 4 caught, precision 0.108, recall 0.190 (`validation_threshold.json:test`). The per-period and fixed numbers were read from `ml_prediction` of `eba` (SELECT) and joined to `dataset.csv`.
H1b in the bundle (`hypotheses.json:H1b`): R1 alert share 0.378% of test rows, R1 recall 0.0, ML recall at equal volume 0.0, difference 0, CI [0, 0]: not supported.

## 4. H2, lead time before the first R0 breach
Definition (`scripts/ml/t7/hypotheses.py:86-111`, `scripts/hypotheses/h2.py:42-60`): per economic bank, t_B = first June/December period with an R0 breach; t_A = first period before t_B whose score is at or above the threshold; L = quarters between them; the bank is censored when its first scored period already alerts; a bank with no scored period before t_B, or no alert before t_B, is not evaluable. The semester is the grid unit, so L in semesters = L in quarters / 2.
Scores used (as in the run, `scripts/ml/t7/run.py:337-344`): out-of-fold up to 2020, final model for 2022-2024 test rows; **none for 2021** and none for 2014-2015 (no OOF). Two alert modes [recomputed]: fixed validation threshold 0.1728; top 10% per period among the scored rows of the period. The stored H2 (`hypotheses.json:H2`) uses the fixed F2 threshold (`operating_point_threshold` 0.17282).

| bank (unit) | name | t_B (first R0 breach) | all R0 breach periods | fixed threshold: t_A / L | top 10% per period: t_A / L | censored? |
|---|---|---|---|---|---|---|
| 39 | Banco Mare Nostrum | 2014-12-31 | 2014-12, 2015-06 | no score before t_B | no score before t_B | not evaluable |
| 43 | Veneto Banca | 2014-12-31 | 2014-12, 2015-06, 2015-12 | no score before t_B | no score before t_B | not evaluable |
| 103 | Banca Popolare di Vicenza | 2015-06-30 | 2015-06, 2015-12 | no score before t_B | no score before t_B | not evaluable |
| 107 | Caixa Economica Montepio Geral | 2015-12-31 | 2015-12 | no score before t_B | no score before t_B | not evaluable |
| 101 | Caixa Geral de Depositos | 2016-12-31 | 2016-12 | first scored period 2016-06 already alerts | same | **censored** (L would be >= 2 quarters, unknown) |
| hsh_hamburg_commercial_bank | Hamburg Commercial Bank (HSH) | 2016-12-31 | 2016-12 | one scored period (2016-06), no alert | same | not evaluable (no alert before t_B) |
| 81 | Banca Monte dei Paschi di Siena | 2016-12-31 | 2016-12, 2017-06 | one scored period (2016-06), no alert | same | not evaluable |
| 73 | Norddeutsche Landesbank | 2018-12-31 | 2018-12, 2019-06 | five scored periods, no alert | same | not evaluable |
Result: **n_breach_banks 8, n_evaluated 0, median L undefined, Wilcoxon not computable ("exploratory")**, 159 banks never breach (right-censored) (`hypotheses.json:H2.n_breach_banks, n_evaluated, n_right_censored, wilcoxon`). Both modes give the same statuses. H2 is "descriptive only", `supported` false.
Why no bank is evaluable in the test period 2022-2024 (counts [recomputed] from the panel with `r0_alert`):
1. **No R0 breach occurs in the test period**: June/December breach rows by year: 2014: 2, 2015: 6, 2016: 3, 2017: 1, 2018: 1, 2019: 1, none from 2020 on; 0 banks with a breach row in 2022-2024. H2 needs a first breach t_B to measure a lead before it; the test period only contributes scores.
2. All 8 first breaches lie in 2014-12 .. 2018-12, i.e. in the training/validation window, where scores are out-of-fold and start only in 2016-06 (the first fold has validation year 2016 and trains on years <= 2014): four banks (39, 43, 103, 107) breached before any score exists.
3. Of the four with a score before t_B, bank 101 already alerts at its first scored period (censored) and 73, 81 and HSH never alert before their breach (1, 5, 1 scored periods before).
The 686 scored test-period keys (June/December 2022-2024, all banks) therefore enter no H2 record.

## 5. Known distress cases [recomputed; top-10% mode equals `results.json:known_cases`]
Window = 24 months before the case date; first alert = first scored row in the window that is an alert. Lead (months) from the reference date (the period end of the alerting row to the case date) and from the **publication date** (`scripts/analyses/validity.py:published`: the period's EBA exercise appears late November / early December, so an alert row is usable only from then; negative = published after the case). Scores out-of-fold up to 2020, final model 2021+ (`results.json:known_cases_note`).
| case | unit / bank | case date | top 10% per period: first alert, lead ref. / pub. | fixed threshold 0.1728: first alert, lead ref. / pub. |
|---|---|---|---|---|
| Monte dei Paschi | 81 | 2017-06-30 | 2016-12-31; 6 / -6 | 2016-12-31; 6 / -6 |
| Banco Popular | 51 | 2017-06-07 | no scored row in the 24 months before | same |
| Veneto Banca | 43 | 2017-06-25 | 2016-06-30; 12 / 6 | 2016-06-30; 12 / 6 |
| Popolare di Vicenza | 103 | 2017-06-25 | 2016-06-30; 12 / 6 | 2016-06-30; 12 / 6 |
| Carige | 76 | 2019-01-02 | 2017-06-30; 19 / 13 | 2017-06-30; 19 / 13 |
| Norddeutsche Landesbank | 73 | 2019-12-31 | no alert | no alert |
| Caixa Geral | 101 | 2017-03-31 | 2016-06-30; 9 / 3 | 2016-06-30; 9 / 3 |
| Sberbank Europe | 116 | 2022-02-28 | no alert | no alert |
| HSH (Hamburg Commercial Bank) | hsh_hamburg_commercial_bank | 2018-11-28 | 2017-06-30; 17 / 11 | 2016-12-31; 23 / 11 |
| Banco Mare Nostrum | 39 | 2017-12-29 | 2016-12-31; 12 / 0 | 2016-12-31; 12 / 0 |
| Novo Banco | novo_banco_to_lsf_nani (LSF NANI Investments) | 2017-10-18 | 2016-06-30; 16 / 10 | 2016-06-30; 16 / 10 |
| ABLV | 34 | 2018-02-23 | no alert | no alert |
| Etruria | none | 2015-11-22 | not in panel | not in panel |
| Banca Marche | none | 2015-11-22 | not in panel | not in panel |
| Piraeus | 134 | 2015-12-31 | no scored row in the 24 months before | same |
| National Bank of Greece | 123 | 2015-12-31 | no scored row in the 24 months before | same |
| Alpha Bank | alpha_services_to_alpha_bank | 2015-12-31 | no scored row in the 24 months before | same |
| Eurobank | 133 | 2015-12-31 | no scored row in the 24 months before | same |
| Popolare di Bari | none | 2019-12-31 | not in panel | not in panel |
Summary of the 19 cases: **8 with a first alert in both modes** (Monte dei Paschi, Veneto Banca, Popolare di Vicenza, Carige, Caixa Geral, HSH, Banco Mare Nostrum, Novo Banco), lead from the reference date 6 to 23 months; **3 with no alert** (Norddeutsche Landesbank, Sberbank Europe, ABLV); **5 with no scored row** in the 24 months before (Banco Popular, Piraeus, National Bank of Greece, Alpha, Eurobank); **3 not in the panel** (Etruria, Banca Marche, Popolare di Bari). Lead from the publication date is positive for 6 of the 8 (Veneto 6, Vicenza 6, Carige 13, Caixa Geral 3, HSH 11, Novo Banco 10), zero for Mare Nostrum and negative for Monte dei Paschi (-6): its alert row, the 2016-12 reference date, was published after the 2017-06 date. The two modes differ only for HSH (17 vs 23 months). Source of the top-10% column: `results.json:known_cases` lines 772-994 (`first_alert`, `lead_months_reference`, `published`, `lead_months_publication`, `score_source`: all alerts up to 2016-12 and 2017-06 are out-of-fold (CV)).

## 6. Initial design T3 (one line)
T3 (LR, own label) test ROC-AUC 0.595: `data/ml/reference/results_E2_or_E3_semiannual_robust.json`, key `final_test.LR.roc_auc` = 0.594923 (also `docs/audit/T-7_results.md:3,263`).

## 7. Caveats to state in the chapter
- The top-10% known-case alerts use per-period ranking among rows that have a score in that period; the pooled top-10% metrics in `results.json` use the pooled test scores.
- 2021 rows have no out-of-sample score in H2 (embargo) and 2014-2015 rows have none (no OOF); of the 19 cases, 5 have no scored row in their window (Banco Popular, and the four Greek banks of 2015) and 3 are not in the panel.
- H2 and the case table both rest on very few banks; no inference is drawn (H2 "descriptive only").
- The rule benchmark compares volumes that differ by a factor of 5 or more (2, 22, 37-57, 307 alerts); precision and recall should be read with the volume.

---

# CH6-DATA2 (appended 2026-11-30): equal-volume comparison with the v1.1 profile, and its provenance

All numbers tagged **[computed]** come from a scratch script (session scratchpad) on stored inputs: `data/ml/T7_final/dataset.csv` test rows (529, 21 events; the stored `model.joblib`, scores verified identical to `results.json`), the `alert` table of `eba` (SELECT only; profile `eu_eba`, sha256 prefix `28a28fa0f89d`), seed 20261121, 2,000 bank-cluster resamples (117 economic banks in the test rows). The test rows lie in 5 periods (2022-06, 2022-12, 2023-06, 2023-12, 2024-06): the 2024-12 row has no 12-month label yet, so it is not in the 529.

## 1. Equal-volume comparison [computed]

### 1a. Pooled top-k by score (T-7 model) against the v1.1 alerts at the same total volume
| selection | alerts | events caught | precision | recall |
|---|---|---|---|---|
| T-7, top 22 by score (pooled over the 529 rows) | 22 | 2 | 0.091 | 0.095 |
| v1.1 red | 22 | 6 | 0.273 | 0.286 |
| T-7, top 307 by score (pooled) | 307 | 19 | 0.062 | 0.905 |
| v1.1 amber + red | 307 | 19 | 0.062 | 0.905 |
Events in the test rows: 21; base rate 0.0397 (precision of a random selection).

### 1b. Per period, at the same count as v1.1 in each period (the H1b construction, `scripts/hypotheses/h1b.py:29-38`)
| period | rows | events | v1.1 red | v1.1 amber+red | v1.1 red: caught | T-7 at red volume: caught | v1.1 amber+red: caught | T-7 at amber+red volume: caught |
|---|---|---|---|---|---|---|---|---|
| 2022-06 | 107 | 2 | 12 | 82 | 0 | 1 | 2 | 2 |
| 2022-12 | 107 | 6 | 3 | 77 | 1 | 0 | 6 | 5 |
| 2023-06 | 110 | 6 | 1 | 50 | 1 | 0 | 5 | 5 |
| 2023-12 | 102 | 4 | 2 | 52 | 2 | 1 | 3 | 4 |
| 2024-06 | 103 | 3 | 4 | 46 | 2 | 1 | 3 | 3 |
| total | 529 | 21 | 22 | 307 | 6 | 3 | 19 | 19 |
Per-period totals: T-7 at the red volume: 22 alerts, 3 caught, precision 0.136, recall 0.143; v1.1 red: 22 alerts, 6 caught, precision 0.273, recall 0.286. T-7 at the amber+red volume: 307 alerts, 19 caught (0.062 / 0.905), equal to v1.1.

### 1c. Overlap of the v1.1 red alerts with the T-7 top 22
| comparison | T-7 alerts | v1.1 alerts | in both | union | events by T-7 | events by v1.1 | events by both | **T-7 only** | **v1.1 only** | events in the union |
|---|---|---|---|---|---|---|---|---|---|---|
| pooled top 22 vs red | 22 | 22 | 6 | 38 | 2 | 6 | 2 | **0** | **4** | 6 |
| per-period top-k vs red | 22 | 22 | 8 | 36 | 3 | 6 | 2 | **1** | **4** | 7 |
| pooled top 307 vs amber+red | 307 | 307 | 199 | 415 | 19 | 19 | 17 | 2 | 2 | 21 (all) |
So with the pooled top 22 the model catches no event that red misses (both of its events are also red); the union of the two is no better than red alone (6 of 21). With per-period volumes, the model catches one event red misses, and the union reaches 7 of 21. At the amber+red volume each catches 19, they overlap on 17 events, and together they cover all 21.

## 2. The eu_eba v1.1 profile: freezing, rules, origin of the thresholds
**File and hash.** `app/modules/eba_rules/config/profiles/eu_eba_v1.1.yaml`, sha256 `28a28fa0f89da8435abdb0d6042a69cb2bff421c456926374dd202e0089f7e40`, 221 lines, `frozen: true` (line 3). The hash is pinned in `config/ml.yaml:29` (`comparator_profile_sha`) and verified on load for frozen profiles (`app/modules/eba_rules/application/profiles.py:1-4`).
**Git history** (`git log --follow`): created as `config/rules/eu_eba.yaml`, version "1.0", `frozen: true`, in commit `5df8a66` on **2026-11-16** ("add rules"); version string changed 1.0 to 1.1 in `52e8afa` on 2026-11-21 ("finished rules implements"); moved to its present path in `6b29032` on 2026-11-25 ("architecture of rules"). I compared the contents: v1.0 of 2026-11-16 with the version line set to 1.1 has exactly the present sha256. **No threshold has changed since 2026-11-16.**
**Rules and thresholds** (file lines):
| family | rule | threshold | source named in the file |
|---|---|---|---|
| capital | cet1_regulatory_min (below 4.5%, severity 3, lines 28-36), tier1_regulatory_min (6%), total_capital_regulatory_min (8%), leverage_regulatory_min (3%), cet1_buffer_warning (7%: 4.5% + 2.5% conservation buffer, "simplified warning proxy") | regulatory | Regulation (EU) 575/2013 Art. 92, 465; Directive 2013/36/EU Art. 129 (`status: verified`) |
| capital | tier1_dashboard_band (red below 12%, amber 12-15%), cet1_supervisory_low (red below 11%, amber 11-14%), leverage_supervisory_low (red below 5%, amber 5-8%) | bands | "EBA Risk Dashboard Q3 2025, heatmap buckets" (`verified`) |
| asset quality | npl_high (above 5%), npl_dashboard_band (amber 3-8%, red above 8%) | bands | same dashboard (`verified`) |
| profitability | rocet1_supervisory_low (red below 7.20%, amber 7.20-12.00% of ROCET1) | ROE 6% and 10% of the dashboard x 1.2001447434 ("Accounting ROE 6% and 10% multiplied by 1.2001447434") | dashboard bucket, **converted with a factor measured on the database** (see below) |
| dynamics | cet1_yoy_drop (2 pp over 4 periods), npl_yoy_rise (1 pp), negative_rocet1_persistence (below 0 for 2 periods), high_npl_persistence (above 5% for 2 periods), npl_worst_decile (90th percentile), cet1_worst_decile (10th) | "publication" or "guideline", **no reference given** | `status: to_verify` (7 rules, lines 152-212) |
| composite | composite_alert cutoffs amber 2, red 5 | "publication", `to_verify` | **not used**: the file says `composite_logic: family_max`, `weights: unused` (lines 5-7) |
**How the level is formed** (`app/modules/eba_rules/domain/alert_level.py:1-5, 61-67`): each family scores its highest triggered severity (regulatory 3, trend/persistence/red band 2, otherwise 1); **red** = a regulatory breach (severity 3) or two families with severity >= 2; **amber** = summed family score >= 2; else green. These cut-offs (2, 2, 3) are code constants; the file's `alert_levels` and `composite_alert.cutoffs` do not drive them, and no source is recorded for them.
**Where each threshold comes from:** regulation (4 minima + the 7% buffer proxy), the EBA Risk Dashboard Q3 2025 heatmap buckets (8 band rules, all in the file marked verified; the Q3 2025 edition refers to data after the 2022-2024 test period, and the file names it as the source, so these look like fixed external numbers rather than values fitted to the panel; I did not check the publication date offline), "publication/guideline" without reference (the 7 `to_verify` rules and the family cut-offs), and **one calibrated value**:
- `conversion.accounting_roe_to_rocet1` (lines 213-221): `value: 1.2001447434` = median of equity / CET1, IQR [1.1151567110, 1.3135999112], `observations: 2382`, **`measured_on: prod`, `period: 2020A-2025S`**.
**Were any thresholds set with 2022-2024 visible? Yes, exactly one: the ROE to ROCET1 conversion factor.** It was measured on the production database over editions 2020A to 2025S (2,382 observations), a window that contains the whole test period 2022-2024 (and 2025), and the file carrying it was written on 2026-11-16, i.e. when those editions were already loaded (the file itself records the period). The other thresholds are regulatory or published bands; I found no calibration script or record that fits them to the panel, but there is no record either that they were chosen before the data were seen: the profile was written with the full panel available, and the 7 `to_verify` rules have no citation. The profile is therefore **not pre-specified in the sense of T3** and should not be called out-of-sample.
**How much the red level depends on the converted band** [computed on the 529 test rows, stored `rule_results`, method check: factor 1.2001 reproduces the stored 22 red / 307 amber+red exactly]:
| ROE to ROCET1 factor | v1.1 red alerts / caught / precision | amber+red alerts / caught |
|---|---|---|
| 1.0 (no conversion) | 12 / 4 / 0.333 | 280 / 19 |
| 1.1152 (IQR lower bound) | 18 / 6 / 0.333 | 300 / 19 |
| **1.2001 (as frozen)** | **22 / 6 / 0.273** | **307 / 19** |
| 1.3136 (IQR upper bound) | 25 / 6 / 0.240 | 330 / 19 |
| rule `rocet1_supervisory_low` removed | 2 / 0 / 0.000 | (154 amber rows become green, 20 of 22 red become amber) |
The rule is triggered on 233 of the 529 test rows. Red depends on it because red needs two families at severity >= 2 and the profitability band is the usual second one. Within the IQR of the factor the recall of red at 6 of 21 does not change; its volume does (18 to 25), and so does its precision (0.24 to 0.33). The comparison "T-7 against v1.1 red at 22 alerts" is stated at the frozen factor; at other factors the red volume changes (12 to 25) and I did not recompute the T-7 comparison for those volumes (only 22 and 307 were requested).

## 3. Bootstrap by bank: difference in recall at equal volume [computed]
Method: `scripts/hypotheses/stats.py:42-57` (`bootstrap_recall_difference`, the H1b routine): resample the 117 economic banks with replacement, 2,000 times, seed 20261121, percentile 95% interval of recall(T-7) minus recall(v1.1).
| comparison | recall T-7 | recall v1.1 | difference | 95% CI |
|---|---|---|---|---|
| **T-7 pooled top 22 minus v1.1 red** | 0.095 (2/21) | 0.286 (6/21) | **-0.190** | **[-0.385, 0.000]** |
| T-7 per-period at red volume minus v1.1 red | 0.143 (3/21) | 0.286 (6/21) | -0.143 | [-0.333, +0.091] |
| T-7 pooled top 307 minus v1.1 amber+red | 0.905 | 0.905 | 0.000 | [-0.308, +0.286] |
| T-7 per-period at amber+red volume minus v1.1 amber+red | 0.905 | 0.905 | 0.000 | [-0.308, +0.286] |
Reading for the chapter: at the red volume the point estimate favours the rule (6 against 2 events, or 6 against 3 with per-period volumes) but the interval of the pooled comparison reaches 0.000 at its upper end and the per-period interval contains zero, so the data do not show a significant difference in either direction; with 21 events and 117 banks the interval is wide. At the amber+red volume the two are identical. Note the asymmetry of the comparison: the model's top 22 and top 307 are chosen with knowledge of the test volume of the rule (that is what "equal volume" means), the rule's volume is fixed by its frozen thresholds, which include the one calibrated factor of section 2.
