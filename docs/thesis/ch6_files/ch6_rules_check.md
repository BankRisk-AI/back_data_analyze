# CH6-RULES-CHECK: thesis section 6.2 claims

Read-only. Scope: the 529 T-7 test rows (`data/ml/T7_final/dataset.csv`, split=test, 21 event rows, periods 2022-06 to 2024-06). Rules: profile `eu_eba` v1.1 evaluated in memory through `eba_rules.public.evaluate_rows` on the active panel of `eba` (read-only session, no alert writes). Scores: champion `thesis-T7-final-xgb` (model 1), probabilities read from `ml_prediction` (the app's scoring); they equal `model.joblib` on the dataset features exactly (max abs diff 0.0). In-memory v1.1 levels equal the stored `alert` rows on all 529 rows (0 mismatches).

"Caught" = event rows (of 21) flagged; "alerts" = distinct flagged rows among the 529. Event rows repeat banks (e.g. unit 23 four times); one row = one event as in the T-7 label.

## A. Counts and checks

| selection | alerts | events caught | thesis claim | match |
|---|---|---|---|---|
| red v1.1 | 22 | 6 | 22 / 6 | yes |
| amber+red v1.1 | 307 | 19 | 307 / 19 | yes |
| xgb top22 pooled | 22 | 2 | 2 caught | yes |
| xgb per-period 22 | 22 | 3 | 3 caught | yes |
| xgb per-period 10% (app) | 57 | 6 | 57 / 6 | yes |

All five claims reproduce; no difference.

Unions with the red rule alerts:

| union | alerts (distinct rows) | events caught |
|---|---|---|
| red ∪ xgb_per_period_22 | 36 | 7 |
| red ∪ xgb_top22 | 38 | 6 |
| red ∪ xgb_per_period_10pct | 68 | 7 |

Selection definitions:
- `xgb_top22`: the 22 highest scores pooled over the 529 test rows (no tie at the cut: 22nd 0.2166, 23rd 0.2156).
- `xgb_per_period_22`: per period, the top k scores, k = number of red v1.1 rows in that period ({'2022-06-30': 12, '2022-12-31': 3, '2023-06-30': 1, '2023-12-31': 2, '2024-06-30': 4}; sum 22). Order: score descending, then bank_id ascending (the app's tie rule); no tie falls on any of the five cut points, so ties and rounding do not matter. No rounding is needed because k is an integer count, not a share.
- `xgb_per_period_10pct`: the app default `top_10pct_per_period`, as stored in `ml_prediction.alert`: per period, top ceil(10% x n) over every scored panel row of that period (not only test rows). It gives 57 of the 529 test rows. Recomputed on the test rows alone it would give 55 alerts, 6 caught (information only; the app definition is used).
- Scores have ties among 41 rows (identical feature vectors); none at a cut.

## A. Event table (21 test events)

Unit = economic bank (crosswalk group or bank_id). Same content in `ch6_rules_check_events.csv`.

| unit | bank | period | type | score | v1.1 level | red_v11 | xgb_top22 | xgb_per_period_22 | xgb_per_period_10pct |
|---|---|---|---|---|---|---|---|---|---|
| 171 | Bank Polska Kasa Opieki S.A. | 2022-06-30 | E3 | 0.1569 | amber | no | no | yes | yes |
| magyar_bankholding | MBH bankcsoport | 2022-06-30 | E3 | 0.0650 | amber | no | no | no | no |
| 23 | Raiffeisenbankengruppe OÖ Verbund eGen | 2022-12-31 | E3 | 0.2012 | amber | no | no | no | no |
| 49 | OP Osuuskunta | 2022-12-31 | E3 | 0.1178 | amber | no | no | no | no |
| 69 | Hellenic Bank Public Company Ltd | 2022-12-31 | E4 | 0.2527 | red | yes | yes | no | yes |
| 480 | Banque Internationale à Luxembourg | 2022-12-31 | E3 | 0.0315 | amber | no | no | no | no |
| hsh_hamburg_commercial_bank | Hamburg Commercial Bank AG | 2022-12-31 | E3 | 0.0505 | amber | no | no | no | no |
| hypo_real_estate_to_pfandbriefbank | Deutsche Pfandbriefbank AG | 2022-12-31 | E3 | 0.0421 | amber | no | no | no | no |
| 23 | Raiffeisenbankengruppe OÖ Verbund eGen | 2023-06-30 | E3 | 0.0722 | amber | no | no | no | no |
| 69 | Hellenic Bank Public Company Ltd | 2023-06-30 | E4 | 0.0779 | amber | no | no | no | no |
| 480 | Banque Internationale à Luxembourg | 2023-06-30 | E3 | 0.0342 | amber | no | no | no | no |
| hsh_hamburg_commercial_bank | Hamburg Commercial Bank AG | 2023-06-30 | E3 | 0.0932 | amber | no | no | no | no |
| hypo_real_estate_to_pfandbriefbank | Deutsche Pfandbriefbank AG | 2023-06-30 | E3 | 0.0749 | red | yes | no | no | no |
| volksbank_wien | VOLKSBANK WIEN AG VB | 2023-06-30 | E3 | 0.0605 | green | no | no | no | no |
| 23 | Raiffeisenbankengruppe OÖ Verbund eGen | 2023-12-31 | E3 | 0.0801 | amber | no | no | no | no |
| 72 | Landesbank Hessen-Thüringen Girozentrale | 2023-12-31 | E3 | 0.1192 | red | yes | no | no | yes |
| hypo_real_estate_to_pfandbriefbank | Deutsche Pfandbriefbank AG | 2023-12-31 | E3 | 0.2166 | red | yes | yes | yes | yes |
| volksbank_wien | VOLKSBANK WIEN AG VB | 2023-12-31 | E3 | 0.0759 | green | no | no | no | no |
| 23 | Raiffeisenbankengruppe OÖ Verbund eGen | 2024-06-30 | E3 | 0.0636 | amber | no | no | no | no |
| hypo_real_estate_to_pfandbriefbank | Deutsche Pfandbriefbank AG | 2024-06-30 | E3 | 0.1997 | red | yes | no | yes | yes |
| volksbank_wien | VOLKSBANK WIEN AG VB | 2024-06-30 | E3 | 0.1231 | red | yes | no | no | yes |

## B. Without the EBA Risk Dashboard band rules

Scratch copy (outside the repo): `/tmp/claude-1000/-var-projects-python-eba-analyst/33128939-7109-4a70-8145-42cb2ae7c46d/scratchpad/profile_scratch/eu_eba_v1.1_noband.yaml` (sha256 `dfb13259f7730f161f8cf8ea1d82b5f3d97d5fb634738b98119ee5320d0eb846`), made by deleting whole rule blocks from the v1.1 text; everything else is byte-identical (family logic, R0 minima, composite cutoffs, conversion). Selection criterion: the rule's `source` field names the EBA Risk Dashboard heatmap buckets.

| removed rule | feature | condition | why it counts as a band rule |
|---|---|---|---|
| tier1_dashboard_band | tier1_ratio | band | three-colour bands (green/amber/red) from the dashboard heatmap buckets (source: EBA Risk Dashboard Q3 2025, heatmap buckets (share of total assets)) |
| cet1_supervisory_low | cet1_ratio | band | three-colour bands (green/amber/red) from the dashboard heatmap buckets (source: EBA Risk Dashboard Q3 2025, heatmap buckets (share of total assets)) |
| npl_high | npl_ratio | above | single cut-off 5% (above), source is the dashboard heatmap bucket; not a `band` condition but the threshold comes from the dashboard (source: EBA Risk Dashboard Q3 2025, heatmap buckets (share of total assets)) |
| npl_dashboard_band | npl_ratio | band | three-colour bands (green/amber/red) from the dashboard heatmap buckets (source: EBA Risk Dashboard Q3 2025, heatmap buckets (share of total assets)) |
| leverage_supervisory_low | leverage_ratio | band | three-colour bands (green/amber/red) from the dashboard heatmap buckets (source: EBA Risk Dashboard Q3 2025, heatmap buckets (share of total assets)) |
| rocet1_supervisory_low | roe_annualised | band | three-colour bands (green/amber/red) from the dashboard heatmap buckets (source: EBA Risk Dashboard Q3 2025, heatmap buckets (share of total assets)) |

Kept (12): cet1_regulatory_min, tier1_regulatory_min, total_capital_regulatory_min, leverage_regulatory_min, cet1_buffer_warning, cet1_yoy_drop, npl_yoy_rise, negative_rocet1_persistence, high_npl_persistence, npl_worst_decile, cet1_worst_decile, composite_alert.

Not removed, borderline: `high_npl_persistence` uses the same 5% NPL level but its source is tagged `guideline`, not the dashboard. Sensitivity with it removed too: red 0 / 0 caught; amber+red 50 / 9 caught.

| profile | red alerts | red caught | amber+red alerts | amber+red caught |
|---|---|---|---|---|
| v1.1 (frozen) | 22 | 6 | 307 | 19 |
| v1.1 without band rules | 0 | 0 | 70 | 12 |

Levels on the 529 rows: v1.1 {'green': 222, 'amber': 285, 'red': 22}; without band rules {'green': 459, 'amber': 70}. No row is red without the band rules (no R0 minimum is breached on the test rows), so red catches no event.

Events caught by amber+red without band rules (12): 
171 Bank Polska Kasa Opieki S.A. 2022-06-30; 69 Hellenic Bank Public Company Ltd 2022-12-31; hsh_hamburg_commercial_bank Hamburg Commercial Bank AG 2022-12-31; 69 Hellenic Bank Public Company Ltd 2023-06-30; hsh_hamburg_commercial_bank Hamburg Commercial Bank AG 2023-06-30; hypo_real_estate_to_pfandbriefbank Deutsche Pfandbriefbank AG 2023-06-30; 23 Raiffeisenbankengruppe OÖ Verbund eGen 2023-12-31; 72 Landesbank Hessen-Thüringen Girozentrale 2023-12-31; hypo_real_estate_to_pfandbriefbank Deutsche Pfandbriefbank AG 2023-12-31; 23 Raiffeisenbankengruppe OÖ Verbund eGen 2024-06-30; hypo_real_estate_to_pfandbriefbank Deutsche Pfandbriefbank AG 2024-06-30; volksbank_wien VOLKSBANK WIEN AG VB 2024-06-30.

## Integrity

sha256 of `app/modules/eba_rules/config/profiles/eu_eba_v1.1.yaml` before: `28a28fa0f89da8435abdb0d6042a69cb2bff421c456926374dd202e0089f7e40`; after: `28a28fa0f89da8435abdb0d6042a69cb2bff421c456926374dd202e0089f7e40` (equal, starts 28a28fa0). No database writes, no protected file touched.
