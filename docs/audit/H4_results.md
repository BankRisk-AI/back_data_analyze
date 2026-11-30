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

## 5. Descriptive checks outside the engine (thresholds from the file labels)

| Group | Bank-quarters checked | Breaches | Banks with a breach | First breach |
|---|---|---|---|---|
| LCR >= 100% (new LCR, 2025Q3-Q4; the old LCR has no threshold in its label) | 20 | 0 | none | |
| Large exposure <= 15% | 436 | 27 | Comertbank, EuroCreditBank, Eximbank, FinComBank, maib, Moldindconbank, Victoriabank | 2016Q2, FinComBank |
| Top ten <= 30% | 500 | 51 | Banca de Economii, Banca Sociala, BCR, EuroCreditBank, Eximbank, Victoriabank | 2015Q1, Banca de Economii |
| Affiliated parties (< 10% single, <= 20% total/aggregate) | 936 | 40 | Banca de Economii, Energbank, Eximbank, FinComBank, maib, Moldindconbank, Victoriabank | 2015Q1, Banca de Economii |

They do not enter the green/amber/red status.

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
