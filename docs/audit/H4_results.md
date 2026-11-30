# H4 results: rule benchmark R0/R1 and alert profile on Moldovan banks (BNM DRSB1)

Design: `docs/design/bnm_h4.md` (Phase A). Run: 2026-11-30, strict path (a), database `eba_bnm`. Baseline commit recorded before the work: `fd840f2f4ca44edfbd2685ae1584609a08f2b323` (HEAD at the run: `72d043ab0b4895eae61de78c6dcda946abc1b253`). Run files: `data/bnm/H4_run/` (`status_by_bank_quarter.csv`, `non_green_details.csv`, `descriptive_checks.csv`, `summary.json`, `git_verification.txt`).

## 1. Verdict by the fixed operationalisation

**H4 supported (strict).** The run completed on all 489 bank-quarters (14 banks, 2015Q1-2025Q4) with BNM configuration files and scripts only; nothing under `app/` changed.

```
$ git diff fd840f2f4ca44edfbd2685ae1584609a08f2b323 -- app/
(empty)
$ git diff fd840f2f4ca44edfbd2685ae1584609a08f2b323 -- app/modules/eba_rules app/core/panel_reader.py
(empty)
$ git status --short -- app/
(empty)
```

What changed in the repository for H4 (all outside `app/`): `config/bnm/*.yaml` (indicators, banks, sources, regulatory levels), `config/dimensions/BNM.yaml`, `config/profiles/bnm_v1_old.yaml`, `config/profiles/bnm_v1_basel3.yaml`, `scripts/bnm/*`, `tests/unit/test_bnm_*.py`, docs and the run output. The existing importer loaded the converted files unchanged (dry run into an empty `eba_bnm`, then again after `--recreate`: same 489 panel rows); the panel was built with `run_hooks=False` (no EU rule evaluation, no ML call); the engine was reached only through `eba_rules.public` (`evaluate_rows`, `r0_alert`, `r1_alert`).

Scope of the claim: H4 tests the portability of the rule engine to another regulatory framework. It holds for what the engine can express (capital-ratio level rules per regime). It does not hold for what the engine cannot express: those items were not added to the engine (that would be a code change) but reported as descriptive checks outside it (section 5).

## 2. Status counts (engine, profile of each row's regime)

| Regime | Rows | green | amber | red | not_evaluated |
|---|---|---|---|---|---|
| old (<= 2018Q2, `bnm_v1_old`: total capital >= 16%) | 163 | 155 | 0 | 8 | 0 |
| Basel III (>= 2018Q3, `bnm_v1_basel3`: CET1 5.5%, Tier 1 7.5%, total 10%, CET1 band 5.5-8.0%) | 326 | 326 | 0 | 0 | 0 |

Per bank (all rows of the bank): maib, Comertbank, EuroCreditBank, Energbank, Eximbank, FinComBank, Moldindconbank, OTP, ProCredit, Victoriabank: 44 green each; BCR Chisinau: 40 green; Banca de Economii: 3 red; Banca Sociala: 3 red; Unibank: 2 red, 1 green. No amber: no bank had CET1 between 5.5% and 8.0% (the buffer band is sourced, Regulation 110/2018 par. 9, and never triggered).

R0 / R1 (public `r0_alert` / `r1_alert`, levels from `config/bnm/regulatory_levels.yaml`; R1 = R0 level + fixed margin selected on EBA data, no BNM search):

| Regime | Rows | R0 alerts | R1 at 2.5 pp | R1 at 20 pp |
|---|---|---|---|---|
| old (total-ratio-only R0; CET1/Tier 1 levels 0.0, "no sourced minimum for the old regime") | 163 | 8 | 12 | 95 |
| Basel III | 326 | 0 | 0 | 151 |

R0 equals the engine's red on every row (163 + 326 of 489: 8 red / 481 not red, both). Margin source: 0.025 = `data/ml/T7_final/hypotheses.json` H1b `r1_margin` (revised design T-7, F2-best on EBA training rows); sensitivity 0.20 = `data/ml/reference/results_E2_or_E3_semiannual_robust.json` `r1_margin` (T3 primary; degenerate on EBA, 98% alerts). Reported as a transfer test only; no BNM events exist, so no recall or F2 is computed.

## 3. The three failed banks (descriptive, not early warning)

Banca de Economii, Banca Sociala and Unibank: licences withdrawn in 2015 after the 2014 fraud; their series start in 2015Q1, after it, so the first non-green status below is **descriptive, not early warning**.

| Bank | First non-green | Rule | Total capital ratio 2015Q1 / Q2 / Q3 |
|---|---|---|---|
| Banca de Economii | 2015Q1, red | `total_capital_regulatory_min` (< 16%) | 2.66% / 2.21% / -1,662% |
| Banca Sociala | 2015Q1, red | same | 3.15% / 3.22% / -93.7% |
| Unibank | 2015Q1, red | same | 13.71% / 16.10% (green) / -191.4% |

All three are red already in 2015Q1 and (except Unibank 2015Q2) in every quarter. The extreme values enter as reported; the panel's outlier flags do not alter them.

## 4. Source and conversion checks (in the script, all passed)

Primary file sha256 equals `config/bnm/sources.yaml` (15 files tracked). Computed ratios equal BNM's within 0.005 pp (max deviations: old total vs CNT/RWA 0.0048 pp; old Tier 1 vs T1/RWA 0.0050 pp; Basel III total vs own funds / total risk exposure 0.0050 pp; NPL from amounts vs row 2.9 0.0050 pp; a 1e-4 pp slack covers float rounding of the 2-decimal source). 489 bank-quarters converted, none dropped; 40 leverage values (2025Q1-Q4); AT1 = 0: own funds = CET1 + Tier 2 exact in 66 bank-quarters with Tier 2 reported; 8 quarters (ProCredit 2018Q3-2020Q2) have own funds above CET1 with no Tier 2 row. The file has 133 label rows, all keys (label, threshold) unique (the Phase A figure of 140 was an estimate). Zeros inside windows: only Tier 2 amounts (legitimate no-Tier-2), counted in `conversion_report.json`.

## 5. Descriptive checks outside the engine (thresholds from the file labels; checked in BNM-1c)

Full list: `data/bnm/H4_run/descriptive_breaches.csv` (group, bank, quarter, indicator, source Excel row, raw value, value, limit, threshold text, note); all checked cells: `descriptive_checks.csv`; unit check: `unit_check.json`.

**Unit check.** Every descriptive row has unit `%` in the file and the raw values are percent points (medians 4-23, not 0.04-0.23): "(<= 30)", "(<= 20)", "(<= 15%)" and "(<= 30%)" all mean percent. The converter divides each value by 100 and the config limits are fractions; a unit test asserts that every config limit equals the label's threshold text read as percent (`(≤30)` and `(≤30%)` both 0.30). Continuity at the one definition change with both rows populated (2019Q2) supports the scale: top ten old vs new differ by at most 0.05 pp. **No breach is a unit artefact.**

**Counting artefact found and fixed (118 -> 108).** In 2019Q2 two definitions of the same measure are both populated (rows 56/57 top ten, 2.21 own funds / eligible capital, 2.22/2.24 and 2.23/2.25). The same bank-quarter was counted twice. The older row is now marked `superseded_by_newer_definition` where the newer one has a value too, and is not counted (44 cells, 10 of them breaches; none is lost: each also breaches under the newer definition).

| Group | Bank-quarters checked | Breaches before / after | Banks with a breach | First breach |
|---|---|---|---|---|
| LCR >= 100% (new LCR 2025Q3-Q4; old LCR has no threshold in its label) | 20 | 0 / 0 | none | |
| Large exposure <= 15% | 425 | 27 / 23 | see below | 2016Q2, FinComBank |
| Top ten <= 30% | 489 | 51 / 49 | see below | 2015Q1, Banca de Economii |
| Affiliated parties (< 10% single, <= 20% total/aggregate) | 914 | 40 / 36 | see below | 2015Q1, Banca de Economii |
| Total | | 118 / 108 | | |

| Group | Bank | Breaches | Quarters | Indicators | Max value (quarter) | Limit |
|---|---|---|---|---|---|---|
| affiliated | Banca de Economii | 2 | 2015Q1-2015Q2 | total / Tier 1 | 56.9% (2015Q2) | 20% |
| affiliated | Energbank | 1 | 2018Q2 | total / Tier 1 | 21.9% | 20% |
| affiliated | Eximbank | 4 | 2019Q2-2019Q3 | single and aggregate / eligible capital | 44.2% (2019Q2) | 10% / 20% |
| affiliated | FinComBank | 1 | 2018Q2 | total / Tier 1 | 30.1% | 20% |
| affiliated | maib | 8 | 2018Q1-2019Q2 | single, total, aggregate | 45.1% (2018Q3) | 10% / 20% |
| affiliated | Moldindconbank | 10 | 2018Q1-2019Q1 | single, total | 31.6% (2018Q1) | 10% / 20% |
| affiliated | Victoriabank | 10 | 2018Q1-2019Q1 | single, total | 71.8% (2018Q2) | 10% / 20% |
| large exposure | Comertbank | 1 | 2019Q2 | eligible capital | 35.0% | 15% |
| large exposure | EuroCreditBank | 2 | 2019Q2, 2023Q1 | eligible capital | 38.5% (2019Q2) | 15% |
| large exposure | Eximbank | 2 | 2019Q2-2019Q3 | eligible capital | 44.1% (2019Q2) | 15% |
| large exposure | FinComBank | 2 | 2016Q2, 2019Q2 | CNT, eligible capital | 23.8% (2019Q2) | 15% |
| large exposure | maib | 1 | 2018Q3 | own funds | 16.9% | 15% |
| large exposure | Moldindconbank | 3 | 2016Q2-2016Q4 | CNT | 40.8% (2016Q2) | 15% |
| large exposure | Victoriabank | 12 | 2016Q3-2019Q2 | CNT, own funds, eligible capital | 32.6% (2016Q4) | 15% |
| top ten | Banca de Economii | 3 | 2015Q1-2015Q3 | old | 46.1% (2015Q2) | 30% |
| top ten | Banca Sociala | 3 | 2015Q1-2015Q3 | old | 1408.3% (2015Q2), flagged `over_100_percent` | 30% |
| top ten | BCR Chisinau | 23 | 2019Q2-2024Q4 | new | 56.4% (2024Q3) | 30% |
| top ten | EuroCreditBank | 7 | 2015Q1-2016Q3 | old | 33.2% (2016Q1) | 30% |
| top ten | Eximbank | 11 | 2015Q1-2020Q1 | old, new | 43.2% (2018Q1) | 30% |
| top ten | Victoriabank | 2 | 2019Q2-2019Q3 | new | 33.9% (2019Q2) | 30% |

The two values above 100% (Banca Sociala 2015Q1-Q2: 1321% and 1408%) are in the source (net-of-provisions denominator near zero); they are flagged, not corrected. The breaches that stay: no unit artefact, 2 source-extreme values.

**The three failed banks, 2015Q1-Q3 (raw source values, percent).** The large-exposure rows and the single-affiliate rows (2.21, 2.22) start in 2016Q2, so they are `0.0` (outside the window, omitted) for all three banks in 2015; only the total affiliated exposure over Tier 1 (2.23 old, limit 20) and the top-ten row exist:

| Bank | Large exposure / single affiliate (2.21, 2.22, 2.24) | Affiliated total / Tier 1 (2.23) Q1 / Q2 / Q3 | Top ten (2.20) Q1 / Q2 / Q3 |
|---|---|---|---|
| Banca de Economii | not reported in 2015 | 45.94 / 56.87 / -0.98 | 40.69 / 46.07 / 43.43 |
| Banca Sociala | not reported in 2015 | 1.83 / 1.59 / -0.05 | 1321.35 / 1408.32 / 69.15 |
| Unibank | not reported in 2015 | 8.34 / 6.88 / -1.58 | 16.27 / 14.34 / 8.47 |

Negative values (2015Q3) come from negative Tier 1 capital: the ratio is not meaningful and is not counted as a breach (note `negative_value_not_a_breach`). Only Banca de Economii shows an affiliated-party breach (2015Q1-Q2).

## 6. Limitations

1. Closed feature set of the engine (`profile_schema.py:6-11`): LCR and the concentration limits are not rules; they are only descriptive checks.
2. ROE is absent: BNM ROE (3.2) is on average equity, not RoCET1; no profit amount exists, so `roe_annualised` is missing (flag `missing_in_source`) and the profiles have no ROE rule.
3. NPL: no absolute NPL threshold is sourced, so the BNM profiles have no NPL rule. The EBA NPL break (`config/panel.yaml`, 2020-06-30) is therefore never triggered in the engine; the panel only marks NPL values before it with `series_break` (flag, no value change). Had NPL rules existed, trend/persistence across 2020-06-30 would have been `not_evaluated`.
4. Trend rules are absent before 2018Q3 (engine assumes semi-annual data before 2018-09); the BNM profiles have no trend or relative rules (D4).
5. Synthetic LEIs (`BNMMD` + 15 digits) in `bank.lei`; never a real LEI; BNM kept in a separate database.
6. BNM values are stored under EBA item codes (2520140/1/2, 2520905, 2520603). Old regime: no CET1, `cet1_ratio` = Tier 1 ratio (proxy). Basel III: `tier1_ratio` = `cet1_ratio` (AT1 = 0, exact only where Tier 2 is reported).
7. BNM definitions: NPL under regulation 231/2011 (not the EBA NPE definition); ROE on average equity; own LCR (regulation 329/2024 from 2025Q3) and leverage definitions; the leverage requirement of 3% (Reg. 109/2018 par. 130 item 4) applies from 2026-01-01, after the data, so no leverage rule exists.
8. Old-regime R0 is total-ratio-only (CET1/Tier 1 levels 0.0, no sourced minimum). BNM R0 has no buffer, EU R0 has 2.5%: not like-for-like.
9. Thresholds: Reg. 109/2018 par. 130 items 1)-3) read in the 2026-consolidated English text (items carry no amendment note, so they date from 2018-07-30); the original 2018 Official Monitor text (no. 183-194/899) could not be obtained, so the original wording remains **to confirm**. Reg. 110/2018 par. 9 (conservation buffer, 2.5% CET1 of the total risk exposure; in force 2018-07-30; no phase-in provision found; item 9 amended by NBM Decision 3 of 2025-01-09, in force 2025-02-16, earlier wording not read). Countercyclical and systemic risk buffers are not in the profile.
10. The amber band is expressed through the engine's severity convention (a band zone named "red" gives severity 2, family score 2, amber); `severity: amber` in the YAML is not read by the engine.
11. HEAD moved between Phase A and the run (`fd840f2` to `72d043a`); the `app/` diffs are against `fd840f2` and are empty.

## 7. Source deviation

Chapter 3 names the PDF disclosures under BNM Regulation 158/2020. This study uses the BNM report DRSB1 ("Informatie privind activitatea economico-financiara a bancilor din RM", https://bnm.md/bdi/pages/reports/drsb/DRSB1.xhtml; "in dinamica", quarterly, 2015-2025, XLSX; downloaded 2026-11-30) instead: structured, every bank, same authority. BNM data are not used for ML training and no model was applied to them.

## 8. NPL sensitivity (BNM-1c; separate run, not the H4 result)

Config only, never replacing the H4 run: `config/profiles/bnm_v1_old_npl_eba.yaml` and `bnm_v1_basel3_npl_eba.yaml`, generated by `scripts/bnm/make_npl_sensitivity.py` from the BNM profiles plus the NPL rules of the frozen `eu_eba` v1.1 profile (`npl_high` 5%, `npl_dashboard_band` 3% / 8%, `npl_yoy_rise` 1 pp, `high_npl_persistence` 5%, `npl_worst_decile` P90). Thresholds are read from the frozen file (sha256 checked against `module.yaml`; a unit test compares them), and every copied rule is labelled **"non-regulatory, EBA design thresholds"**. The old copy leaves out `npl_yoy_rise` (the engine compares a 4-period trend with 2 periods before 2018-09, wrong for quarterly data). Output: `data/bnm/H4_run/sensitivity_npl_eba/`. The BNM NPL ratio (row 2.9) follows Regulation 231/2011, not the EBA NPE definition, so these thresholds are not calibrated to it.

| Regime | Rows | Green | Amber | Red | Not evaluated |
|---|---|---|---|---|---|
| old | 163 | 22 | 133 | 8 | 0 |
| Basel III | 326 | 119 | 177 | 30 | 0 |

(H4 run for comparison: old 155 / 0 / 8, Basel III 326 / 0 / 0.) The Basel III reds are all "two families" (asset quality and dynamics): `npl_high`, `npl_dashboard_band` and `npl_yoy_rise` or `high_npl_persistence` together; none comes from a capital rule. Per bank (green / amber / red): maib 10/29/5, Comertbank 5/34/5, EuroCreditBank 10/27/7, Energbank 5/39/0, Eximbank 17/25/2, FinComBank 34/9/1, Moldindconbank 9/34/1, OTP 10/31/3, ProCredit 16/24/4, Victoriabank 9/34/1, BCR 16/23/1; Banca de Economii 0/0/3; Banca Sociala 0/0/3; Unibank 0/1/2. NPL rules would flag most banks most of the time: BNM NPL ratios are high relative to the EBA thresholds. NPL trend and persistence across 2020-06-30 are `not_evaluated` by the engine's EBA NPL break (config/panel.yaml); that break is not a BNM fact.

Failed banks per quarter under the sensitivity profile:

| Bank | 2015Q1 | 2015Q2 | 2015Q3 |
|---|---|---|---|
| Banca de Economii | red (capital + NPL rules) | red | red |
| Banca Sociala | red | red | red |
| Unibank | red | **amber** (NPL rules only: `npl_high`, `npl_dashboard_band`, `npl_worst_decile`; capital 16.10% is above 16%) | red |

## 9. Why the buffer band is a "red" zone in the YAML, and the amber limit

The engine derives a rule's severity from its id and band zone, not from the `severity` field of the YAML (`rule_evaluation.py:178-193`): ids ending `_regulatory_min` and `cet1_buffer_warning` give severity 3, a band rule gives 2 when the value falls in the zone named "red" and 1 otherwise, and the composite level is amber only when the summed family score is at least 2 (`alert_level.py:48-67`). A CET1 value between 5.5% and 8.0% must give amber, so `cet1_conservation_buffer_band` is written with the zone "red" below 8.0%: severity 2, family score 2, overall status **amber** (`family_score:capital`); below 5.5% `cet1_regulatory_min` (severity 3) makes it red. The id `cet1_buffer_warning` is not used because it would give red. The engine has **no explicit amber field**: this is an expressiveness limit of the engine, handled in configuration; no code was changed.

## 10. Reading the result

- H4 is supported on the strict reading: the BNM run needed only configuration and scripts, and `git diff` of `app/` and of the rule-engine paths is empty.
- Every Basel III bank-quarter (326) is green because the capital ratios are far above the minima (CET1 5.5%, Tier 1 7.5%, total 10%, band up to 8.0%); R0 is 0 and no band triggered. The BNM minima give the engine nothing to flag in those years.
- The risk dimensions that do breach in the data (affiliated parties, large-exposure and top-ten concentration, 108 breaches) are outside the engine's closed feature set; they are reported descriptively and do not enter the status.
- Unibank is green in 2015Q2 under the H4 profile although its NPL ratio is 79.8% (total capital 16.10%, above the 16% minimum): the H4 profiles contain no NPL rule. Under the NPL sensitivity profile the same quarter is amber.
- Portability is technical, not substantive: the engine runs on another framework's thresholds and data, but it detects only what its fixed features cover, and the BNM profiles carry only the sourced capital minima. The result says nothing about the predictive value of the rules on BNM banks (no BNM events, no ML).

## 11. Note after the record (BNM-UI-1b)

`data/bnm/H4_run/` is the frozen H4 record and is never written again (`scripts.bnm.run_h4` refuses it; operational runs go to `data/bnm/current/`, a test checks that the record stays byte-identical). After the run, the descriptive `status` field of `config/bnm/banks.yaml` was replaced by a recorded `licence_withdrawal` (with its source) for the three failed banks; the run does not read that field, so no result changes, but the sha256 of `banks.yaml` listed in the record's `summary.json` no longer matches the file; the recorded hash is of the file as run (git history, tag `h4-result`).
