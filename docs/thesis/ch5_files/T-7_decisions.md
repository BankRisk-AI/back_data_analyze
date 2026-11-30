# T-7 decision log — revised design (post-hoc)

T3 (`data/ml/reference/`) stays the pre-specified primary result. T-7 is a revised design derived from the data analysis in
`scripts/analyses`; every T-7 output is labelled "revised design (post-hoc)". The pre-specified hypothesis criteria are not
changed. Reports are in `scripts/analyses/report/` (R = `validity_semiannual_weak_12m_e3weak_exits_noscope.txt`,
F = `events-event_study-feature_cards_semiannual_weak_12m_e3weak_exits_noscope.txt`).

"Looked at test data" = the choice was made, or confirmed, while results on the 2022-2024 period were visible to the
decision maker. Where the reports only show training numbers but the analysis was run on the same panel, this is said.

| # | Choice | Value | Source (file, section) | Looked at test-period data? |
|---|---|---|---|---|
| 1 | Grid | June/December rows only (semiannual) | `docs/design/ml_design.md` (Sampling grid); `--semiannual` in the report commands | No (T3 design, pre-specified) |
| 2 | Sample | non-specialist banks (`is_specialist` false), as `scripts/analyses/main.py` | `main.py: load_rows` | No |
| 3 | Economic bank | approved crosswalk group, else `bank_id`; used for exits, episodes, CV folds, bootstrap, train/test overlap | `docs/memory/DECISIONS.md` D010, D011; `docs/audit/CW-1_crosswalk_evidence.md`; R §1 | No: data correction (CW-1/CW-2), not a modelling choice |
| 4 | E2 (CET1 fall) | 12-month fall in CET1 beyond the 5% tail of training changes **and** CET1 ends in the bottom quartile of its period ("weak") | `scripts/analyses/events.py` (docstring, `LabelSpec`); R §10 (variant "fall into bottom quartile") | **Yes**: test-period data visible when chosen (exploratory tables covered 2014-2025, including 2022-2024) |
| 5 | E3 (NPL rise) | 12-month rise beyond the 95th percentile of training changes **and** NPL ends in the top quartile of its period ("weak"); windows crossing the 2020-06 NPL break get no E3 | `events.py`; `config/panel.yaml` NPL break; F (cut-offs line) | **Yes**: "weak" E3 was chosen after test-period results had been seen (owner's statement for T-7) |
| 6 | E4 (exit) | bank leaves the sample inside the window and was weak at its last report (E1 breach, negative ROE, or NPL in the top decile of its period); uses nothing after t+12 (checked in `results.json: checks`) | `events.py: label_rows`; R §1 (informative censoring) | **Yes**: test-period data visible when chosen (exploratory tables covered 2014-2025, including 2022-2024) |
| 7 | Horizon | 12 months | `events.py: HORIZON`; R §10 (horizon 6m / 24m rows); R §2 (publication lag) | **Yes**: the 12-month horizon was chosen after test-period results had been seen (owner's statement for T-7) |
| 8 | Tail | 5%, cut-offs from training periods (<= 2020-12) only | `events.py: TAIL, label_rows`; `docs/design/thesis_alignment.md` (Tail threshold) | No (cut-offs use training periods only; the 5% level is the T3 level) |
| 9 | Scope-change rule | window with \|loan_growth_yoy\| >= 0.30 in any reported quarter of the window -> label unknown | `events.py: SCOPE_CHANGE, _scope_change`; R §5 | **Yes**: test-period data visible when chosen (exploratory tables covered 2014-2025, including 2022-2024) |
| 10 | Feature selection rule | coverage >= 50%, AUC CI lower bound > 0.5, same sign in >= 60% of training years, KS within training <= 0.15, redundancy |rho| < 0.8; all from training periods | `scripts/analyses/feature_cards.py: RULE`; F (feature cards, decision column) | No: the rule uses training periods only. The test-period columns are printed next to it but are not used |
| 11 | The 7 features | `validity.FINAL`: total_capital_ratio:rz, npl_ratio:rank, npl_ratio:vol, roe_annualised:raw, roe_annualised:vol, sovereign_hhi:raw, loan_growth_yoy:raw — each point in time (rank / robust z within period t; vol from t, t-6, t-12) | `validity.py: FINAL`; F | No for the rule (see 10). The set was fixed for the recommended label, which was itself chosen with test results visible (rows 5, 7); so the set depends on that choice |
| 12 | Split | train <= 2020-12, embargo 2021, test 2022-2024 | `scripts/analyses/dataset.py`; `docs/design/thesis_alignment.md` (Final test split) | No (T3 split, pre-specified) |
| 13 | CV | time-ordered, 5 test years 2016-2020 (train <= year-2, one embargo year), validation rows of one bank group never trained on their own economic bank (5 groups), selection by mean validation PR-AUC | `docs/design/ml_design.md` (Models and validation); `scripts/ml/t7/models.py` | No (training periods only) |
| 14 | Models and search spaces | LR, RF, XGB, T3 space `table35` | `app/modules/eba_ml/application/models.py` | No |
| 15 | Sensitivities | a) no sovereign_hhi:raw, b) + rwa_density:rz, c) no HSH episode 2015-12, d) LR with country dummies | task T-7 step 5; R §7, §8 | a)-b) b chosen from R §8 (training evidence); c) motivated by R §3/§4 episode lists; none of them influences the selected model |

## H1a, H3, H5 as chapter 3 defines them (T-7e)

Authoritative text (quoted by the owner; not in the repository): Table 3.2 H1a: paired bank-cluster bootstrap on pooled out-of-time predictions, fold-wise Wilcoxon complementary, supported if 95% CI of dPR-AUC > 0 and dROC-AUC >= 0.03 for at least one ensemble; H3: levels vs levels + trends, same algorithm and tuning budget, paired bootstrap + fold-wise Wilcoxon, supported if 95% CI of dPR-AUC > 0; H5: grouped mean |SHAP| per family, supported if Capital and Earnings are the top two; section 3.6: H5 on test-period predictions of the winning model; Table 3.6 families (loan growth = Asset quality (trend), Liquidity = lcr). T-7 choices: trend = `loan_growth_yoy:raw`; H1a was already computed on pooled out-of-time CV predictions (verdict unchanged with the dROC >= 0.03 condition added); H3 on pooled CV dPR-AUC with an own search for A; H5 with Table 3.6 families, Liquidity empty. No test data in these choices; test-period differences are reported separately. Code `scripts/ml/t7/chapter3.py`; the T-7c (ROC-AUC) H3 and the T-7d (Growth family) H5 are superseded and kept in `hypotheses.json`.

**Implementation of T3 deviates from the chapter 3 definition** (T3 verdicts not rerun): (1) loan growth treated as level in H3; (2) `_rank` columns treated as trend in H3; (3) NPL change as 12-month change (semiannual adaptation); (4) H5 on out-of-fold rows, not test-period predictions; (5) H5 with a separate Growth family. Not deviations: PR-AUC for H3 and the same tuning budget. Observation: `scripts/hypotheses/h1a.py` computes dPR and dROC but encodes no verdict rule; T3's H1a dROC (RF -0.021, XGB -0.029) is below 0.03, so the added condition would not change the T3 verdict.

## H5 criterion note (T-7d)

Publication-aligned evaluation uses `validity.published` (approximate 1 December of the edition year) and no new model; the plausibility sensitivity uses `validity.PLAUSIBILITY` and a refit with the same hyperparameters. Code `scripts/ml/t7/extras_d.py`. These use test rows for description only and change no earlier choice.

## AUDIT-ML (CV audit and SHAP completion)

Findings (details and code references in `docs/audit/T-7_results.md`): CV has an embargo/gap year by construction (training years <= validation year - 2; 0 training windows reach the validation year), validation banks are excluded from training in the same fold, search and selection share the folds (no nesting: the CV score of the selected configuration is optimistic), Holm is applied to H1a. No change to the CV, the selected model or any verdict. SHAP additions use the final model on test rows (beeswarm) and out-of-fold fold models (case waterfalls, family stability); they influence no choice. Code `scripts/ml/t7/audit_shap.py`.

## Consequences

- The label and feature set of T-7 rest on choices 5 and 7 made after test-period results were seen: T-7 test metrics are
  not an unbiased out-of-sample estimate. They are a description of the revised design on the rebuilt `eba`.
- The identity change (3) is a data correction and applies to T-7 only; T3 numbers are not recomputed.
- Hypothesis criteria (H1a, H1b, H2, H3) are those of `scripts/hypotheses` and are unchanged; see
  `data/ml/T7_final/hypotheses.json` and `docs/audit/T-7_results.md`.
