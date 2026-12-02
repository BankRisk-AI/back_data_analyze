# BNM-ML-0: scoring Moldovan banks with the frozen T-7 model — feasibility and pre-specified reading

Status: design, 2026-12-02. **Nothing has been scored.** Read-only on `eba_bnm` (BNM_DATABASE_URL) and on the primary DRSB1 export; no table or protected file was written. H4 (`docs/design/bnm_h4.md`, `data/bnm/H4_run`, tag `h4-result`) is untouched and stays "no model was applied to BNM data"; this is a separate, exploratory extension.

Model: `thesis-T7-final-xgb` (`data/ml/T7_final/model.joblib`, XGB, 7 features), applied as is. No retraining, no BNM training data. BNM has 14 banks, 489 bank-quarters, no usable event labels, therefore **no performance metric**: the result is descriptive.

Figures and tables used here: `docs/design/bnm_ml_files/` (`feature_shift.png`, `feature_shift.csv`, `coverage_by_period.csv`).

## 1. Feature mapping

The model uses `total_capital_ratio:rz`, `npl_ratio:rank`, `npl_ratio:vol`, `roe_annualised:raw`, `roe_annualised:vol`, `sovereign_hhi:raw`, `loan_growth_yoy:raw` (model card order = XGB columns f0..f6).

| T-7 feature | Built from (eba_bnm / DRSB1) | Definition difference to the EU panel | Coverage on the June/December grid (243 rows) |
|---|---|---|---|
| `total_capital_ratio:rz` (robust z of the period cross-section) | `total_capital_ratio` of `panel_row`: row 1.5 "Suficienta capitalului ponderat la risc" (≥16%) up to 2018Q2, row 1.7 "Rata fondurilor proprii totale" (≥10%) from 2018Q3 | EU: own funds / total risk exposure (COREP). BNM old regime: regulatory capital CNT / risk-weighted assets; Basel III own funds from 2018Q3 (Reg. 109/2018). Level break at 2018Q3; `rz` is relative to the period's median and IQR, so the level break is neutralised to first order, a change of dispersion is not | all 243 rows |
| `npl_ratio:rank` | `npl_ratio` of `panel_row` = row 2.9 NPL balance / loan balance ("suma de baza"); equals row 2.6 / row 2.5 within 0.005 pp (H4 §2) | EU: NPE ratio (EBA definition, FINREP/COREP). BNM: NPLs classified under **Regulation 231/2011** (export footnotes 5 and 6), gross "base amount" balances. Rank only needs the ordering inside the period, so a level difference matters less than a different ordering | all 243 rows |
| `npl_ratio:vol` | same series, std (ddof 1) of t, t-6, t-12 | as above; also sensitive to the 2016 level change (see section 2) | 218 rows; none for 2015-06 and 2015-12 (no data before 2015Q1) |
| `roe_annualised:raw` | **proxy**: DRSB1 row 3.2 "Rentabilitatea capitalului (ROE)" / 100. Not in `panel_row` (empty there, flags `numerator_missing`/`denominator_missing`); the adapter reads the primary XLSX | EU: **RoCET1** = annualised profit / CET1 amount at the period end (`app/core/panel.py` `_roe`). BNM: profit of the year to date, annualised (x12/N), over **average total capital** (export footnote 9). Different denominator (average equity vs period-end CET1) and no profit or average-capital amount in the export to rebuild RoCET1. Typically BNM ROE < RoCET1 when equity > CET1 (EU factor 1.2001, `eu_eba_v1.1` conversion block). Used only as a proxy | all 243 rows |
| `roe_annualised:vol` | same, std of t, t-6, t-12 | as above | 218 rows |
| `sovereign_hhi:raw` | **no source**. No row of the primary export (row labels and footnotes searched for sovereign, state-securities and government keywords; the row list is in `bnm_h4.md` §1.4) gives exposures by sovereign/counterparty country; the 2.x rows only give totals, top-10 and large-exposure ratios | EU: HHI of sovereign exposures by country (June/December templates) | **missing for every row (0 of 243)** |
| `loan_growth_yoy:raw` | row 2.5 "Soldul datoriei la credite (suma de baza)" (mil. lei), growth against the same quarter of the previous year, computed in the adapter | EU: FINREP loans, growth over 12 months, NULL across the 2020-06 template break. BNM: gross loan balance in lei, **nominal, includes FX revaluation** of foreign-currency loans (row 2.17 gives the FX share). Verified: the computed values equal the `loan_growth_yoy` of `eba_bnm` on all 392 cells that exist there (max abs diff 0.0). `eba_bnm` has NULL for 2020-06 and 2020-12 only because the EU break date of `config/panel.yaml` is applied to it; BNM has no documented loans break, so the adapter fills them (22 more cells) | 218 rows; none for 2015-06 and 2015-12 |

Banks per period (cross-section size used for rank and rz): **14 in 2015-06** (including the three banks that failed in October 2015), **11 from 2015-12 to 2024-12**, **10 in 2025-06 and 2025-12** (BCR Chisinau ends 2024Q4). Rows by feature availability: 2015-06 and 2015-12 have 3 of 7 features (rz, rank, ROE), 2016-06 onwards 6 of 7. No row is empty. Full table: `bnm_ml_files/coverage_by_period.csv`.

**`sovereign_hhi` and the stored model.** In every tree that splits on it (421 splits) a missing value follows a fixed default branch: in 347 splits (82%, 78% of that feature's gain) it goes to the **right branch (value ≥ threshold, i.e. "high concentration")**, in 74 (18%) to the left branch. So a BNM row is treated as if its sovereign concentration were on the high side of most splits. The feature is 6.3% of the model's total gain (npl rank 46%, ROE raw 15%, loan growth 8%, npl vol 3%, capital rz 8%, ROE vol 13%). In T-7 training data the feature was missing in **35.1% of train rows** (482 of 1,375; all banks in 2014-12, 2015-06 and 2018-12, about 30% of rows in 2015-12 to 2017-12 from the pre-2019 template, 2-5% otherwise) and in 1.1% of test rows; the event rate of train rows with missing sovereign_hhi is 6.4% against 3.7% for the others. So the model has seen "missing" often, but never missing together with a fully 2022-2025-like profile for all rows of a period. Its effect on BNM scores cannot be read from the trees; BNM-ML-1 will bound it with a sensitivity (section 5).

Regulatory or definition changes found (BNM series 2015-2025):

| Date | Change | Source |
|---|---|---|
| 2018Q3 (decision in force 2018-07-30, to confirm against the Official Monitor) | capital in the Basel III definition: own funds / total risk exposure; total capital minimum 16% (old label) → 10% (Reg. 109/2018 par. 130) | `docs/design/bnm_h4.md` §2 and §4.4; DRSB1 labels (rows 14, 19) |
| 2018-01-01 | transition from IAS 39 to IFRS 9 for licensed banks (provisioning); the NPL rows still cite Reg. 231/2011 classification | DRSB1 export note (row 139) and footnotes 5-6, `https://bnm.md/bdi/pages/reports/drsb/DRSB1.xhtml` |
| 2020Q3 | Tier 2 row reported (zero before); does not enter the 7 features | `config/bnm/indicators.yaml` |
| 2025Q3 | LCR under Reg. 329/2024; does not enter the 7 features | `config/bnm/indicators.yaml` |

No change of the NPL definition is documented in the export, and I did not find one. Not verified outside the export: whether Regulation 231/2011 was amended or replaced between 2015 and 2025 (open question 2). Descriptive observation that a break test could not exclude: the median bank NPL ratio goes 9.1% (2015Q4) → 11.4% (2016Q1) → 14.9% (2016Q2) and the sector total 11.1% → 16.1% between 2016Q1 and 2016Q2; this is during the 2015-2016 banking crisis and is also visible bank by bank, but a definition change cannot be told apart from a real deterioration with the data in hand.

## 2. Computation rules (fixed now, applied in BNM-ML-1)

- **Grid**: June and December quarter-ends (2015-06 … 2025-12, 22 periods, 243 rows), as T-7. Quarterly rows stay in the input so that t-6 and t-12 exist, exactly as the app passes all panel rows to `build_features`.
- **Cross-section**: all BNM banks with a value in the period; the sector total ("total pe sectorul bancar") is never a bank. No specialist-institution list exists for BNM, so no row is excluded. Minimum 5 banks per feature and period (as `build_features`): met in every period (10 to 14). Number of banks per period reported with every result.
- **rank / rz**: within the BNM cross-section of the period. With 10-14 banks `rank` takes steps of 1/n (0.07-0.10), so it is coarse; `rz` uses median and IQR of 10-14 values and is noisy. Both follow from using the EU function unchanged.
- **vol**: std (ddof 1) of t, t-6, t-12 as in `t7_features.py`; absent where t-12 is before 2015Q1.
- **NPL break**: none (adapter passes `date.max`, so `_crosses_break` never fires), because no definition change is documented (section 1). Sensitivity in BNM-ML-1: no `npl_ratio:vol` across 2016Q1-Q2.
- **Code**: `app/modules/eba_ml/domain/t7_features.py` is reused **unchanged** (checked: `build_features(rows, npl_break)` with BNM rows). Adapter (new, outside `app/`, e.g. `scripts/bnm/ml_explore.py`, not written in this task) needs: (a) BNM rows with every key of `INDICATORS` (missing ones `None`), `is_specialist=False`, bank id of `eba_bnm`; (b) `roe_annualised` from DRSB1 row 3.2 / 100; (c) `loan_growth_yoy` from row 2.5 without the EU loans break; (d) `sovereign_hhi=None`; (e) read `eba_bnm` through the read-only role (guard `scripts/bnm/guard.py`), model from `data/ml/T7_final` (sha256 verified, read only). `score_t7` is **not** reusable: it reads the EU panel, writes `ml_prediction` in `eba`.
- Prototype used for the numbers in this document (scratch, not in the repo) computed the 243 feature rows with these rules; no model was called.

## 3. Distribution shift (descriptive, no scores)

BNM semiannual rows (n=243, 218 for vol and growth) against the T-7 training rows (2014-12 … 2020-12, n=1,375) and the test rows (2022-06 … 2024-06, n=529). Median (Q1–Q3). "Outside" = share of BNM rows outside the training min-max, or outside the training 1st-99th percentile.

| feature | EU train | EU test | BNM | BNM outside train min-max | BNM outside train p1-p99 |
|---|---|---|---|---|---|
| total_capital_ratio:rz | -0.009 (-0.419–0.600) | -0.024 (-0.462–0.533) | 0.000 (-0.333–0.679) | 0.0% | 1.6% |
| npl_ratio:rank | 0.505 (0.259–0.761) | 0.519 (0.258–0.770) | 0.545 (0.273–0.818) | 0.0% | 9.1% |
| npl_ratio:vol | 0.004 (0.001–0.009) | 0.001 (0.001–0.004) | 0.013 (0.008–0.023) | 1.8% | 6.0% |
| roe_annualised:raw | 0.071 (0.030–0.111) | 0.123 (0.080–0.169) | 0.092 (0.053–0.151) | 0.0% | 0.8% |
| roe_annualised:vol | 0.020 (0.010–0.042) | 0.021 (0.011–0.040) | 0.023 (0.013–0.036) | 0.0% | 1.4% |
| sovereign_hhi:raw | 0.432 (0.238–0.637) | 0.402 (0.208–0.674) | **missing** | – | – |
| loan_growth_yoy:raw | 0.021 (-0.024–0.071) | 0.025 (-0.007–0.065) | 0.113 (0.016–0.204) | 1.8% | 11.5% |

![BNM vs EU training, six computable features](bnm_ml_files/feature_shift.png)

Reading:

- **No computable feature is mostly outside the training range** (largest share outside min-max 1.8%, outside p1-p99 11.5%). Trees are step functions, so values beyond the range fall into the outermost leaf rather than being extrapolated.
- **Location shifts, not range shifts**: `loan_growth_yoy:raw` median 11.3% is the 88th percentile of the training distribution, 45% of BNM rows are above the training p90 (nominal lei growth with FX effects, a high-growth, high-inflation economy); `npl_ratio:vol` median 0.013 is the 83rd percentile (30% above p90); `roe_annualised:raw` has 26% of rows above the training p90 (different definition). These three push scores in a direction learned on EU banks and cannot be interpreted as EU-like.
- `rz` and `rank` are relative by construction (median 0, uniform ranks), so they cannot shift in level; they only differ in resolution (10-14 banks). The 9% "outside p1-p99" of `rank` is the resolution effect: with 11 banks the lowest rank is 0.09, above the training p1 of 0.018.
- **The structural gap is `sovereign_hhi:raw`**: absent in every row (section 1).

## 4. Reference cases (proposal; the user confirms the list)

Only episodes with a primary BNM source are listed. Dates from BNM pages, read on 2026-12-02; some dates come from a model-extracted summary of the page rather than verbatim text and are marked "check". Semiannual rows before the start are rows of the June/December grid strictly before the start date.

| # | Bank (id) | Episode | Start | End | Primary source | Semiannual rows before start | Early warning testable? |
|---|---|---|---|---|---|---|---|
| 1 | Banca de Economii (`banca_economii`) | licence withdrawal, forced liquidation | 2015-10-16 | liquidation | https://www.bnm.md/en/content/withdrawal-licences-banca-de-economii-sa-bc-banca-sociala-sa-and-bc-unibank-sa-and (also in `config/bnm/banks.yaml`); RO: https://www.bnm.md/ro/content/retragerea-licentelor-bancii-de-economii-sa-bc-banca-soiala-sa-si-bc-unibank-sa-si-initierea | 1 (2015-06; 3 of 7 features) | weak: one row, 3.5 months before, fraud (2014) predates the data; descriptive as in H4 §6 |
| 2 | Banca Sociala (`banca_sociala`) | same | 2015-10-16 | same | same | 1 (2015-06) | same |
| 3 | Unibank (`unibank`) | same | 2015-10-16 | same | same | 1 (2015-06) | same |
| 4 | Moldindconbank (`moldindconbank`) | early intervention + temporary administrators (concerted shareholders holding 63.89% without BNM permission); Law 232/2016, Title III | 2016-10-20 | lifted 2020-02-10/11 (check: the page names both days) | start: https://www.bnm.md/ro/content/intrebari-si-raspunsuri-privind-interventia-timpurie-la-bc-moldindconbank-sa ; end: https://www.bnm.md/ro/content/banca-nationala-ridicat-regimul-de-interventie-timpurie-bc-moldindconbank-sa ; mandate extensions: https://www.bnm.md/en/content/mandates-temporary-administrators-bc-moldindconbank-sa-have-been-extended | 3 (2015-06, 2015-12, 2016-06; vol and growth only at 2016-06) | yes, but the trigger is ownership, not financial condition |
| 5 | Energbank (`energbank`) | early intervention, temporary administrators (shareholders acting in concert, stake above 50%) | 2019-01-11 (decision date of the Executive Board) | lifted 2023-01-20 (check: summary of the page) | start: https://bnm.md/en/content/nbm-suspended-rights-certain-shareholders-two-banks-republic-moldova ; end: https://www.bnm.md/ro/content/banca-nationala-ridicat-regimul-de-interventie-timpurie-bc-energbank-sa | 8 (2015-06 … 2018-12) | yes, same ownership trigger |

Not included, with the reason:

- **Banca de Finanţe şi Comerţ**: same Executive Board session of 2019-01-11, but only a suspension of shareholder rights under the Law on banks' activity (no early intervention found), and it is **not one of the 14 banks of the DRSB1 export**: no rows.
- **BCR Chisinau**: licence withdrawn after the merger into Victoriabank (BNM decision no. 71 of 2025-03-13, secondary reading of the BNM bank directory); a merger, not distress; its series just ends 2024Q4 (`no_longer_reported`).
- Special administration of the three failed banks before the withdrawal: the BNM page on card blocking (https://www.bnm.md/ro/content/blocarea-operatiuni-lor-cu-carduri-la-bancile-sub-administrare-speciala) is titled "banks under special administration", but I could not read a start date on it (card operations stopped 2015-10-09). No date is used.
- No other bank of the 14 had a regime found in two searches of bnm.md (early intervention, temporary administration, special supervision). The search was not exhaustive (open question 3).

### 4a. Amendment A1 / A2 (2026-12-02, **amended before scoring**; supersedes rows 4 and 5 of the table above where they differ)

Decided by the user before BNM-ML-1; dates checked against the **verbatim text of the BNM pages** (downloaded and extracted on 2026-12-02; the fetch tool gave only summaries, so the pages were read with `curl`; quotes below are exact). Machine-readable copy: `config/bnm/ml_cases.yaml`.

Regimes (a bank is "under a regime" in a semiannual period when start ≤ period end ≤ end):

| Bank (id) | Regime | Start | End | Verbatim BNM text (URL) |
|---|---|---|---|---|
| maib (`maib`) | special supervision, replaced by intensive supervision 2016-10-04 | 2015-06-11 | 2019-04-04 | "BC „MOLDOVA-AGROINDBANK” S.A. a fost plasată în supraveghere specială pe 11 iunie 2015 din cauza neregulilor stabilite atunci de către Banca Națională. Ulterior, regimul de supraveghere specială a fost înlocuit cu supravegherea intensivă (4 octombrie 2016), urmare modificărilor legislative." and "Pe data de 04 aprilie 2019, Comitetul executiv … a revocat măsurile prescrise în perioada supravegherii speciale" — https://www.bnm.md/ro/content/banca-nationala-ridicat-regimul-de-supraveghere-intensiva-bc-moldova-agroindbank-sa (EN page has the typo "4 April 20019") |
| Victoriabank (`victoriabank`) | same | 2015-06-11 | 2018-08-22 | "B.C. „VICTORIABANK S.A. a fost plasată în supraveghere specială pe 11 iunie 2015 din cauza neregulilor stabilite atunci de către Banca Națională. Ulterior, supravegherea specială a fost înlocuită cu supravegherea intensivă (4 octombrie 2016) …" and "Pe data de 22 august 2018, Comitetul executiv … a ridicat regimul de supraveghere intensivă" — https://bnm.md/ro/content/banca-nationala-ridicat-regimul-de-supraveghere-intensiva-bc-victoriabanksa |
| Moldindconbank (`moldindconbank`) | special supervision → intensive supervision → **early intervention 2016-10-20** | 2015-06-11 | 2020-02-10 (decision approved with the new management members "pe 10 februarie 2020"; page also says "Comitetul de conducere de astăzi, 11 februarie 2020": no semiannual row is between the two dates) | "Banca Națională a Moldovei, la 11 iunie 2015, în conformitate cu prevederile Legii instituțiilor financiare, a instituit procedura de supraveghere specială pe un termen de trei luni" for "3 bănci (BC „Moldindconbank” S.A., B.C. „VICTORIABANK” S.A. și BC „MOLDOVA - AGROINDBANK” S.A." — https://www.bnm.md/ro/content/raport-anual-2015 ; "la data de 20.10.2016, la BC „Moldindconbank” S.A. regimul de supraveghere intensivă a fost schimbat în regim de intervenție timpurie" — https://www.bnm.md/ro/content/situatia-financiara-sectorului-bancar-semestrul-i-2017 ; "Regimul de intervenție timpurie a fost instituit la B.C. „Moldindconbank” S.A. pe 20 octombrie 2016, după ce la această bancă s-au constatat activități concertate a unui grup de persoane ce deținea o cotă de 63,89% din capitalul social al băncii, fără permisiunea BNM." — https://www.bnm.md/ro/content/banca-nationala-ridicat-regimul-de-interventie-timpurie-bc-moldindconbank-sa |
| Energbank (`energbank`) | early intervention, temporary administrators | 2019-01-11 | 2023-01-20 | "Regimul de intervenție timpurie a fost instituit la B.C. „ENERGBANK” S.A. pe data de 11.01.2019, ca urmare a constatării activității concertate a unui grup de persoane ce aveau o deținere calificată de 52,55 la sută din capitalul social al băncii" and "din 20.01.2023 B.C. „ENERGBANK” S.A. își reia activitatea independentă în regim normal" — https://www.bnm.md/ro/content/banca-nationala-ridicat-regimul-de-interventie-timpurie-bc-energbank-sa |
| Banca de Economii, Banca Sociala, Unibank | licence withdrawal | 2015-10-16 | – (forced liquidation) | unchanged (section 4, rows 1-3) |

Reasons stated by BNM: 2015 special supervision of the three large banks "structura netransparentă a acționarilor" and "angajarea în operațiuni de creditare cu risc sporit" (Annual Report 2015, URL above); the lifting at maib and Victoriabank is explained by "transparentizarea structurii acționariatului" (pages above). The 2015 start reason on the maib/Victoriabank lifting pages is worded as "neregulilor stabilite" (irregularities), not only shareholder transparency.

Consequences for the reading:

- Episodes that start **before the first semiannual row (2015-06-30)**, that is maib, Victoriabank and Moldindconbank (all 2015-06-11), have **no pre-start rows**: they are reported **descriptively** (score, rank, above-threshold flag, score minus comparison-group median, per period while under the regime) and are **never labelled** consistent / inconsistent / inconclusive. The Moldindconbank escalation of 2016-10-20 is shown as a marker only; its earlier rows are in-regime rows.
- **Energbank** (start 2019-01-11, rows 2015-06 … 2018-12, 8 rows) is the only episode that can be labelled under the rule of section 5. The three failed banks have 1 pre-start row each (2015-06) and are never labelled (rule of section 5).
- Moldindconbank's 2015 special supervision is confirmed by BNM text; section 4 row 4 above (testable, 3 pre-start rows) is withdrawn. BFC remains excluded (not in the export). The dates marked "check" in section 4 are confirmed: Energbank end 2023-01-20 (verbatim), Moldindconbank end 2020-02-10/11 (no row between).
- **Comparison group (A2)**: for an episode bank and a period, "other banks" are the banks of that period **not under any listed regime in that period** (table above; the three failed banks count as under no regime at 2015-06-30 because their regime starts 2015-10-16), excluding the episode bank itself. The number of such banks is reported for every period; **fewer than 3 → "no comparison group"** and no difference is computed.

All episodes 4 and 5 are triggered by **ownership/governance** breaches, not by financial ratios; the model uses ratios only. That limits what "consistent" can mean (section 5).

## 5. Pre-specified reading (written before any scoring)

**What is scored.** All 243 semiannual rows of the 14 banks, 22 periods, banks per period 14 / 11 / 10 as in section 1, including the 2015-06 rows of the three failed banks. They are in the 2015-06 cross-section anyway (excluding them would change the rank and rz of the other 11 banks) and they are the only pre-withdrawal rows; they are tagged `episode=licence_withdrawal` and reported apart. Primary scoring: the features of section 1 as they are (`sovereign_hhi` missing). Sensitivities, also pre-specified and reported next to the primary: (S1) `sovereign_hhi` set to the training median, to the training p10 and to the training p90 for all rows, to bound the effect of the missing-value branch; (S2) no `npl_ratio:vol` across 2016Q1-Q2. No other variant.

**Alert rule.** Fixed threshold **0.172820** (F2-optimal on the out-of-fold validation predictions 2016-2020; `data/ml/current/T7/validation_threshold.json`, card `operating_point_validation_f2`; the test rows play no part in it). The top-10%-per-period rule of the app is not used: with 10-14 banks it flags `ceil(0.1 n)` = 2 banks in every period whatever the scores. A score above the threshold means "above the EU operating point", not a probability for Moldova. Descriptive view next to it: the **rank of the bank within the period** (1 = highest score) and the share of banks above the threshold per period.

**What would count as consistent / inconsistent (descriptive, no test).** For every episode bank and every semiannual row before its start (section 4):
- *consistent*: in at least one pre-start row the bank is above the threshold or among the 3 highest scores of its period;
- *inconsistent*: in all pre-start rows the bank is in the lower half of its period and below the threshold;
- *inconclusive*: anything else, and any bank with fewer than 2 pre-start rows (the three failed banks have 1 row each: reported, never labelled consistent or inconsistent).
Also reported, per episode bank, the score minus the median score of the other banks in the same periods. With four episode banks of which two are testable, no frequency, rate or p-value is computed. Because the Moldindconbank and Energbank episodes were triggered by ownership, "inconsistent" is an expected outcome and says nothing against the model on financial grounds, and "consistent" would not show that the model sees the governance problem.

### 5a. Amendments A3 / A4 / A5 (2026-12-02, **amended before scoring**)

- **A3, sensitivity S1** (replaces the three values of S1): `sovereign_hhi:raw` set for all rows to (i) the training median, (ii) the training p10, (iii) the training p90 (statistics of the non-missing train values of `data/ml/T7_final/dataset.csv`, split=train), and (iv) **1.0**. Value (iv) is an **assumption, not data**: Moldovan banks are assumed to hold almost only Moldovan government securities, so the HHI over sovereign counterparties would be close to 1; no BNM source confirms it.
- **A4, new sensitivity S3**: `roe_annualised:raw` and `roe_annualised:vol` set to missing for all rows (the model then sees five of seven features, plus the missing sovereign feature in the primary run).
- **S2 unchanged** (no `npl_ratio:vol` across 2016Q1-Q2). Primary = features as they are. Every variant is scored on all 243 rows; per variant the report gives the number of rows that change alert status against the primary and the maximum absolute score change.
- **A5, "top 3 of the period"**: the rule "among the 3 highest scores of its period" is the **top 27% at 11 banks** (3/11 = 27.3%); at 14 banks (2015-06) it is the top 21%, at 10 banks (2025) the top 30%. It is a fixed count of 3, not a fixed share.
- **Labelling** (section 5) is applied only to episodes with at least 2 pre-start rows (Energbank). Descriptive-only episodes (section 4a) get the per-period description, never a label.

**What will not be claimed.**
- no recall, precision, ROC-AUC, PR-AUC or any performance figure, no hypothesis test;
- no calibrated probability for Moldova (EU base rate, EU banks, different definitions);
- no early-warning claim for the three failed banks (one pre-event row, fraud before the data);
- no statement that the model is valid, transferable or portable to Moldova; no change to H4 or to its verdict, no comparison that would reinterpret the H4 statuses;
- no score for `sovereign_hhi`-dependent behaviour beyond the sensitivity S1.

**Where results go.** New folder `data/bnm/ml_explore/` (not `data/bnm/H4_run`, not `data/bnm/current`), written once and protected like `H4_run` (path added to the protected list in BNM-ML-1): `scores.csv` (bank, period, banks in period, 7 features, score, rank, alert, episode tag), `sensitivity.csv`, `cases.csv`, `run.json` (model sha256, threshold, source file sha256, adapter and git head, panel hash). A file, not `ml_prediction` of `eba` and no write to `eba`; a separate table in `eba_bnm` only if the owner asks. The BNM page panel that shows it carries the label **"experimental, EU model, not validated on Moldova"**.

## Open questions for the user

1. **Include or exclude the three failed banks' 2015-06 rows?** Proposed: include (they shape the 2015-06 cross-section), reported apart.
2. **NPL definition**: confirm with BNM whether Regulation 231/2011 was amended or replaced between 2015 and 2025, and whether the 2016 level change (median bank NPL 9.1% → 14.9%) is real or a definition effect. Until then no break is applied.
3. **Reference cases**: confirm the list (rows 1-5), the dates marked "check" (Moldindconbank end 2020-02-10 or 11; Energbank end 2023-01-20), and whether you know of another bank with early intervention, special supervision or temporary administration 2015-2025 (my search of bnm.md was not exhaustive); no source, no episode.
4. **ROE**: accept the BNM ROE (average equity) as a proxy for RoCET1 despite the different definition, or drop `roe_annualised` (the model then gets two features missing, five of seven present).
5. **Sovereign**: accept that `sovereign_hhi` is missing for every row (default branch to the high-concentration side in 82% of its splits) with sensitivity S1, or is there a BNM source for exposures by sovereign that I did not find?
6. **Loan growth**: nominal lei loan growth includes FX revaluation; accept as is, or add an FX-neutral variant (row 2.17 only gives the FX share, not the currency split).
