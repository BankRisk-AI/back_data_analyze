# BNM-1: Moldovan banks (BNM DRSB1) for H4 — Phase A design

Status: design only, nothing implemented, nothing loaded. Commit before the work: `fd840f2f4ca44edfbd2685ae1584609a08f2b323` (branch `feature/acceptance-of-the-hypothesis`).
Owner note kept from the earlier one-line draft (Romanian): H4 tests the portability of the rule engine; input preparation from a source with another format (BNM XLSX instead of EBA CSV) is done by a script separate from the application; "no code change" is verified on the application code (`app/`), and the diff on the rule engine is reported separately. Section 5 makes this precise.

## 0. Summary

- The primary file confirms the layout described, with small differences (section 1.1).
- The rule engine can evaluate BNM data **without any change under `app/`**, provided (i) the run uses a separate database/schema, (ii) the profile is loaded by a script and passed to the public `evaluate_rows`, (iii) the BNM profile only uses what the engine can express (closed feature set, scalar thresholds).
- The engine **cannot** express: LCR, large-exposure / top-ten / affiliated-party limits (feature set is closed, `profile_schema.py:6-11`), thresholds that change by period (scalars only). Adding any of these is a rule-engine code change, so H4 would be "not supported" if they were put into the engine. Recommendation: two profiles by regime (config), concentration limits and LCR reported only as descriptive checks outside the engine.
- Path (a) (strict) is feasible by code reading. Hard rule for it: never load BNM into schema `eba` (a normal load supersedes the active EBA version of the same quarter, `load_executor.py:333-340`). Open items that only a dry run can settle are marked "dry run" below.
- Recommendation: path (a). Path (b) is only needed if the dry run shows a blocker.
- Thresholds found in the regulation text: Reg. 109/2018 par. 130 (CET1 5.5%, Tier 1 7.5%, total own funds 10.0%, leverage 3% from 2026-01-01); file labels (16%, 10%, 100%, 15%, 30%, 20%). Everything else is "to verify".

## 1. Files

### 1.1 Layout check (primary file, read with openpyxl, values only)

`bnm_data/drsb1_all_banks_2015Q1_2025Q4.xlsx`: one sheet `BNM`, range A1:TQ144, 537 columns, 44 merged ranges in row 4.

| Described | Found |
|---|---|
| row 4 period headers, newest first, merged cells | confirmed. Text is `Trimestrul 4, 2025` (quarter, then year). 44 blocks (2025Q4 ... 2015Q1), the period is on the first column of each block only; forward-fill needed |
| row 5 bank name per column | confirmed. Block width 11 (sector + 10 banks), 12 (with BCR), 15 (2015Q1-Q3: sector + 14 banks) |
| data from column index 4; code col 1, label col 2, unit col 3 | confirmed (0-based). 533 data columns |
| values are strings | **differs**: numbers are floats; only `"X"` and `"**"` are strings. 3,198 empty cells = the 6 blank trailing rows (rows 139-144) |
| (not stated) | data rows start at Excel row 6. Rows with codes 1-7 (CAPITAL, ACTIVE, ...) are section headers (`X` in all 533 columns) |
| `X` / `**` | `X`: section headers; rows 50, 76-79 (all banks, only the sector has a value); row 98, 128; rows 27/28 for part of the quarters; rows 58-62, 60, 67, 90, 108, 129, 130 for some bank-quarters. `**`: only 26 cells, rows 76-77, sector column only. **None of the indicators used in section 2 contains `X` or `**`** |
| zeros outside validity | confirmed (e.g. old ratio rows are 0.0 from 2018Q3, new ones 0.0 before it) |
| LCR "from 2025Q2" | **differs**: the old LCR row (4.2) is non-zero 2022Q1-2025Q2 (14 quarters); the new row (4.1.5¹, label with `(≥ 100%)`) is non-zero from **2025Q3** (2 quarters). The series break is between 2025Q2 and 2025Q3 |
| leverage from 2025Q1 | confirmed (4 quarters) |
| regime boundary 2018Q2/2018Q3 | confirmed: old rows non-zero 14 quarters (2015Q1-2018Q2), new rows 30 quarters (2018Q3-2025Q4) |

Normalised-label key (strip `\xa0`, footnote superscripts and trailing footnote digits and asterisks; threshold text such as `(≥ 16%)` moved to a separate field): 140 label rows. **One label is not unique after normalisation**: `Indicatorul de acoperire a necesarului de lichiditate (LCR)` (row 97 code 4.2, old; row 95 code 4.1.5¹, new). They differ only by the threshold field (new has `(≥ 100%)`), so the key must be (normalised label, threshold text); this also makes the break explicit. Some rows are the same indicator written with different diacritics (rows 58/59, 61/62), they sit in different regimes.

### 1.2 Per-bank files

14 files, each one bank (names below). Compared to the primary on the key (code, raw label, bank, period): 64,048 values compared, **0 differences, 0 values missing in the primary**. The primary has 989 more non-empty values for banks: all are `0.0` for rows the per-bank file simply leaves out (BCR 440, each of the three failed banks 183). The per-bank files have 83 rows (3 failed banks), 133 (BCR) or 144 rows (others). They are used only to re-verify. Both are never imported.

sha256 (computed before any work; the files are read-only and untouched):

| file | sha256 |
|---|---|
| `bnm_data/drsb1_all_banks_2015Q1_2025Q4.xlsx` | `b7389763880a985774ebb2ac5a22dc58701abcd84916ab8598482b917d95aacb` |
| `bnm_data/per_bank/agroimbank.xlsx` | `3127ba9a0cafff84b0b64159e830d642f55fa254619d704aa7f016577f3edaf4` |
| `bnm_data/per_bank/banca_economii.xlsx` | `d4594ed3e81cb71180135f182ed28f70aafe937e26030d6a5182f0853a94522c` |
| `bnm_data/per_bank/banca_sociala.xlsx` | `a385674df99df3d0a9bef13b6ff6c358cf66bc1a61306db89cf2923938b3c1e7` |
| `bnm_data/per_bank/bcr_chisinau.xlsx` | `562be9c6a64ecf54e7d4aa260bd3c9d478c80a62c440955a81a538d00814bdf3` |
| `bnm_data/per_bank/comert_bank.xlsx` | `745948ae847665eb5cbcfbaf5337ab126f42213e1f400eefb19f4dd9e977e890` |
| `bnm_data/per_bank/energ_bank.xlsx` | `416d85824d7ce4bb23fc5217a2b9903d5d6a8b9717a5841d54d0cc03502d53f5` |
| `bnm_data/per_bank/euro_credit_bank.xlsx` | `a11d479e7622fbd0ac1f3f84fe3977ce3dba00f77e855abaff5e79ebac5052c3` |
| `bnm_data/per_bank/exim_bank.xlsx` | `48254673436177480cf39f45bb78012506c84f5e26060bdc43176faee293f0fb` |
| `bnm_data/per_bank/fin_com_bank.xlsx` | `69b62c7e9eeffcf5c821dc31a3aa6c1abf84b6ea5057eaa5c1ab9e6bcb84042f` |
| `bnm_data/per_bank/moldicombank.xlsx` | `fb4c00cc09f75990fa8283da7bc5f597b90e3c6b63a11ba4f27d441bd317fbc3` |
| `bnm_data/per_bank/otp.xlsx` | `0096f7c70f7ee078ee9c0804524214bb6b867c294cbaaf1665e85cfadb9173ec` |
| `bnm_data/per_bank/pro_credit_bank.xlsx` | `b0edda4b2251b9da227458deca07bd4e79251429d555c2066e890d15e2541306` |
| `bnm_data/per_bank/uni_bank.xlsx` | `f6469bd93ed7da165c5df2ae478e12c5361297da18bbf4948432a8c45b3c99d6` |
| `bnm_data/per_bank/victoria.xlsx` | `7933859cc95f3708921f37cc3ee7769fc1d1f12b241a9c59181a0abe9741eb07` |

Note: `bnm_data` is listed in `.gitignore` (owner's uncommitted change), so the source files are not under version control; the hashes above are the only record. They go into `config/bnm/sources.yaml` and into the run report.

### 1.3 Banks and quarters (primary file)

| Name in the file | Quarters | n | per-bank file |
|---|---|---|---|
| total pe sectorul bancar (benchmark, not a bank) | 2015Q1-2025Q4 | 44 | — |
| BC „MOLDOVA - AGROINDBANK” S.A. | 2015Q1-2025Q4 | 44 | agroimbank |
| B.C. „COMERTBANK” S.A. | 2015Q1-2025Q4 | 44 | comert_bank |
| BC „EuroCreditBank” S.A. | 2015Q1-2025Q4 | 44 | euro_credit_bank |
| B.C. „ENERGBANK” S.A. | 2015Q1-2025Q4 | 44 | energ_bank |
| B.C. „EXIMBANK” S.A. | 2015Q1-2025Q4 | 44 | exim_bank |
| „FinComBank” S.A. | 2015Q1-2025Q4 | 44 | fin_com_bank |
| OTP Bank S.A. | 2015Q1-2025Q4 | 44 | otp |
| BC „Moldindconbank” S.A. | 2015Q1-2025Q4 | 44 | moldicombank |
| B.C. „ProCredit Bank” S.A. | 2015Q1-2025Q4 | 44 | pro_credit_bank |
| B.C. „VICTORIABANK” S.A. | 2015Q1-2025Q4 | 44 | victoria |
| BCR Chisinau S.A. | 2015Q1-2024Q4 | 40 | bcr_chisinau |
| Banca de Economii S.A. | 2015Q1-2015Q3 | 3 | banca_economii |
| BC „BANCA SOCIALA” S.A. | 2015Q1-2015Q3 | 3 | banca_sociala |
| B.C. „UNIBANK” S.A. | 2015Q1-2015Q3 | 3 | uni_bank |

14 banks + sector; 10 banks with 44 quarters, BCR 40, three failed banks 3. The file carries one name per column for all quarters, i.e. **no historical names**. Historical names (e.g. OTP Bank and Eximbank under earlier names) are not in the data: to verify against the BNM licence register before they go to `config/bnm/banks.yaml`; none is entered from memory.

### 1.4 Normalised label → unit → validity window

Window = first and last quarter with a non-zero value in any column (banks or sector). "z" = quarters with at least one zero cell inside or outside the window. Excel row in brackets. Rows used by the mapping in bold. Rows not used by H4 are summarised at the end.

| Row | Code | Normalised label | Threshold text | Unit | Window | Regime |
|---|---|---|---|---|---|---|
| 7 | 1.1 | Capitalul social | | mil. lei | 2015Q1-2025Q4 | both |
| 8 | 1.2 | **Capitalul de gradul I** | | mil. lei | 2015Q1-2018Q2 | old |
| 9 | 1.2 | **Fonduri proprii de nivel 1 de baza** | | mil. lei | 2018Q3-2025Q4 | new |
| 10 | 1.3 | **Capitalul normativ total (CNT)** | | mil. lei | 2015Q1-2018Q2 | old |
| 11 | 1.3 | Fondurile proprii de nivel 2 | | mil. lei | 2020Q3-2025Q4 | new (row zero before 2020Q3) |
| 12 | 1.4 | **Active ponderate la risc** | | mil. lei | 2015Q1-2018Q2 | old |
| 13 | 1.4 | **Fonduri proprii totale** | | mil. lei | 2018Q3-2025Q4 | new |
| 14 | 1.5 | **Suficienta capitalului ponderat la risc** | (≥ 16%) | % | 2015Q1-2018Q2 | old |
| 16 | 1.6 | **Capital de gradul I / Active ponderate la risc** | | % | 2015Q1-2018Q2 | old |
| 17 | 1.6 | **Cuantumul total al expunerii la risc** | | mil. lei | 2018Q3-2025Q4 | new |
| 18 | 1.7 | Capitalul normativ total / Total active | | % | 2015Q1-2018Q2 | old |
| 19 | 1.7 | **Rata fondurilor proprii totale** | (≥ 10%) | % | 2018Q3-2025Q4 | new |
| 20 | 1.8 | Fonduri proprii/Total active | | % | 2018Q3-2025Q4 | new |
| 21 | 1.81 | **Indicatorul efectului de levier(LRcalc)** | | % | 2025Q1-2025Q4 | new (4 quarters) |
| 36 | 2.5 | **Soldul datoriei la credite (suma de baza)** | | mil. lei | 2015Q1-2025Q4 | both (no zeros) |
| 37 | 2.6 | Soldul datoriei la credite neperformante (suma de baza) | | mil. lei | 2015Q1-2025Q4 | both |
| 42 | 2.9 | **Credite neperformante / Credite (suma de baza)** | | % | 2015Q1-2025Q4 | both (no zeros, no X) |
| 82 | 3.2 | **Rentabilitatea capitalului (ROE)** | | % | 2015Q1-2025Q4 | both |
| 81 | 3.1 | Rentabilitatea activelor (ROA) | | % | 2015Q1-2025Q4 | both |
| 97 | 4.2 | **Indicatorul de acoperire a necesarului de lichiditate (LCR)** | none | % | 2022Q1-2025Q2 | LCR old definition |
| 95 | 4.1.5¹ | **Indicatorul de acoperire a necesarului de lichiditate (LCR)** | (≥ 100%) | % | 2025Q3-2025Q4 | LCR reg. 329/2024 |
| 96 | 4.2 | Principiul II - Lichiditatea curentă | (≥ 20%) | % | 2015Q1-2021Q4 | until 2021Q4 |
| 89 | 4.1 | Principiul I - Lichiditatea pe termen lung | (≤ 1) | | 2015Q1-2025Q2 | |
| 111 | 4.2.3¹ | Indicatorul de finanțare stabilă netă (NSFR) | (≥ 100%) | % | 2025Q3-2025Q4 | |
| 56 | 2.20 | **Suma primelor zece datorii nete la credite ... / Soldul datoriei la credite net** | (≤ 30) | % | 2015Q1-2019Q2 | top ten, old definition |
| 57 | 2.20 | **Suma primelor zece expuneri din credite / Portofoliul total al creditelor ...** | (≤ 30%) | % | 2019Q2-2025Q4 | top ten, new definition (2019Q2 overlap) |
| 58 | 2.21 | **Expunerea netă maximă ... / CNT** | (≤ 15%) in the label | % | 2016Q2-2018Q2 | large exposure, old |
| 59 | 2.21 | **Expunerea netă maximă ... / Fonduri proprii** | (≤ 15%) | % | 2018Q3-2019Q2 | large exposure, own funds |
| 60 | 2.21 | **Valoarea expunerii maxime față de un client ... / Capital eligibil** | (≤15%) | % | 2019Q2-2025Q4 | large exposure, eligible capital (zeros in 314 bank-quarter cells; `X` in 27) |
| 61, 62 | 2.22 | **Expunerea totală maximă ... față de o persoană afiliată ...** | (<10%) | % | 2016Q2-2018Q2 / 2018Q3-2019Q2 | affiliated, single |
| 67 | 2.24 | **Valoarea expunerii maxime ... persoană afiliată ...** | (<10%) | % | 2019Q2-2025Q4 | affiliated, single |
| 64, 65 | 2.23 | Total expuneri față de persoanele afiliate / (capital I, own funds I) | (≤ 20), (≤ 20%) | % | 2015Q1-2018Q2 / 2018Q3-2019Q2 | affiliated, total |
| 68 | 2.25 | **Suma valorii agregate a expunerilor ... persoanele afiliate ...** | (≤ 20%) | % | 2019Q2-2025Q4 | affiliated, aggregate |
| 66 | 2.23 | Suma agregată a expunerilor băncii, altele decât cele ipotecare | (≤10%) | % | 2020Q3-2025Q4 | |

Other rows (2.x, 3.3-3.7, 4.x, 5.x, 6.x, 7.x: market, FX, deposit and branch indicators) are not used; their windows are in the extraction used for this table and can be regenerated by the conversion script. Observed pattern: every ratio defined "/ CNT" changes to "/ Fonduri proprii totale" at 2018Q3. Zeros inside the window: rows 60, 57 (2019Q1 for all), 59, 61, 62, 67, 68 have many zeros; **2.21 (row 60) has isolated zeros** as described; zeros there are kept and flagged, not converted.

## 2. Indicator mapping (config/bnm/indicators.yaml, nothing in code)

Percent values become fractions (23.64 → 0.2364). Units, windows, breaks, the `X`/`**` tokens and label → code are all config. App codes are the panel features (`app/core/panel_reader.py:18-22`).

| App code | Old regime (≤ 2018Q2) | New regime (≥ 2018Q3) | Verified on the data |
|---|---|---|---|
| `total_capital_ratio` | row 14 `Suficienta capitalului ponderat la risc` (≥ 16%) | row 19 `Rata fondurilor proprii totale` (≥ 10%) | old ratio = CNT/RWA, new ratio = own funds / RWEA, max deviation 0.005 pp (177 and 356 bank-quarters incl. sector) |
| `tier1_ratio` | row 16 `Capital de gradul I / Active ponderate la risc` | row 9 / row 17 (CET1 / total risk exposure), computed in the script | old ratio = T1/RWA within 0.005 pp |
| `cet1_ratio` | **proxy**: the same as `tier1_ratio` (the old regime has no CET1 concept) | row 9 / row 17, same as `tier1_ratio` (AT1 = 0) | see AT1 below |
| `leverage_ratio` | not available | row 21 (LRcalc), 2025Q1+ only; earlier quarters: absent, not 0 | 4 quarters |
| `npl_ratio` | row 42 (2.9): **BNM classification (Regulation 231/2011)**, not the EBA NPE definition | same row | row 42 = row 37 / row 36 within 0.005 pp (533 cells) |
| `roe_annualised` | row 82 (3.2): **BNM ROE on average equity, not RoCET1** | same row | see section 3.3 for how it can enter the engine |
| loan amount | row 36 (2.5) | same | for loan growth; no zeros |
| LCR | row 97 (4.2), 2022Q1-2025Q2, no threshold in the label | row 95 (4.1.5¹), 2025Q3-2025Q4, ≥ 100%, BNM reg. 329/2024 | **series break between 2025Q2 and 2025Q3** (in config as a break date) |
| large exposure | row 58 (/CNT) | rows 59, 60 | label `≤15%` |
| top ten | row 56 | row 57 | `≤30`/`≤30%`; overlap 2019Q2 |
| affiliated parties | rows 61, 64 | rows 62, 65, 67, 68 | `<10%`, `≤20%` |

**AT1 = 0 check** (own funds = CET1 + T2): where the T2 row is reported (2020Q3-2025Q4, 66 non-zero bank-quarters) the identity holds exactly (max |deviation| 0.0). Before 2020Q3 the T2 row is zero everywhere, so the identity cannot be tested. In that period own funds equal CET1 (to rounding) for every bank except ProCredit Bank (and therefore the sector), where own funds exceed CET1 by 98-135 mil. lei in 2018Q3-2020Q2 (8 quarters). That difference is Tier 2 *or* AT1, the file does not say. Consequence: AT1 = 0 is verified for 2020Q3+, is an assumption for the other new-regime quarters; for ProCredit 2018Q3-2020Q2 `tier1_ratio = cet1_ratio` is flagged `at1_assumed_zero` (flag in the converted data, no value change).

**Engine constraints that shape the mapping** (section 3): all three capital ratios must be present or the row is `not_evaluated` (`alert_level.py:18,80`); a leverage value of exactly 0 is treated as implausible in the importer's panel step (`panel.py:267-272`), so quarters without LRcalc are omitted, not zero.

## 3. How the rule engine consumes data today

### 3.1 Tables and columns

- Input is the table `panel_row` joined to `dataset_version` where `is_active` (`app/core/panel_reader.py:65-67`). Columns read: `bank_id`, `period_end`, `version_id`, `flags` and the 14 features `INDICATORS` (`panel_reader.py:18-22`). One row dict per (bank, period): `bank_id, period, frequency, dataset_version, flags, <14 features>, is_specialist` (`panel_reader.py:89-96`). Nothing is converted or filled (`panel_reader.py:99-109`).
- Schema: `panel_row(version_id, bank_id, cet1_ratio, tier1_ratio, total_capital_ratio, leverage_ratio, npl_ratio, stage2_share, roe_annualised, ...)` primary key (version_id, bank_id) (`migrations/core/001_baseline.sql:119-128`). `dataset_version(year, quarter, period_end, import_id, version_no, is_active)` with **one active version per (year, quarter)** (`001_baseline.sql:83-94`). Alerts go to `alert(bank_id, version_id, profile_name, profile_sha256, score, level, rule_results)` unique on (profile_sha256, version_id, bank_id) (`011_alert.sql`, `alert_repository.py:3-28`).
- `evaluate_panel(conn, profile_name)` loads the profile, `load_panel(cur).rows`, evaluates, upserts (`application/evaluate.py:21-29`). `evaluate_rows(profile, rows)` (validate + evaluate in memory, no database) is public (`public.py:6-9`, `evaluate.py:15-18`).
- The panel itself is built from the facts by `app/core/panel.py`. It reads **hard-coded EBA item codes** (`panel.py:221-225`: 2520140/2520141/2520142 = CET1/T1/total ratio, 2520905 leverage, 2520603 loans, 2520335 profit, 2520102 CET1 amount ...), copies the ratios (`panel.py:261-274`), computes NPL as the amounts of Perf_status "Non Performing" over "No breakdown" with dimension codes from `config/dimensions/<edition>.yaml` (`panel.py:95-104,282-295`), RoCET1 as annualised profit / CET1 amount (`panel.py:313-324`), and sets `frequency = semi_annual` for periods up to 2018-06-30 (`panel.py:358`).

### 3.2 R0 / R1 and the alert profile (two separate mechanisms)

- **R0/R1** (`domain/levels.py`): pure functions on a row dict with the three ratios. R0 alert = any ratio below its level (`levels.py:27-32`), R1 = below level + margin (`levels.py:35-41`). Levels come from `config/regulatory_levels.yaml: r0_levels.<profile>` (`profiles.py:90-96`); the entry for `bnm` is `null` and `regulatory_levels("bnm")` raises (`regulatory_levels.yaml:10`, `profiles.py:94-95`). The function signature takes the levels as an argument, so a script can supply levels from its own config without touching the file.
- **Alert profile** (`domain/alert_level.py`, `rule_evaluation.py`): each rule is evaluated on each row; families (capital, asset_quality, profitability, dynamics) take the highest severity; level = red on a regulatory breach (severity 3) or two families with severity ≥ 2, amber if the summed family score ≥ 2, else green (`alert_level.py:48-67`). A row without CET1, Tier 1 or total capital ratio is never rated: `not_evaluated` (`alert_level.py:18,80`).
- **Profile format** (YAML): `profile, version, frozen, description, defaults, rules, conversion` (`profile_schema.py:13`); rule keys `id, type, feature, condition, threshold, severity, weight, source, status, family, bands, percentile, periods, consecutive_periods, cutoffs, weights_from, note` (`profile_schema.py:16-18`); exactly one `composite_score` rule (`profile_schema.py:86`). Example: `config/profiles/eu_eba_v1.1.yaml` (frozen, sha256 verified at load, `profiles.py:68-71`).
- **Thresholds** are scalars `threshold: 0.08` (`eu_eba_v1.1.yaml:62`) or static `bands: {green: {above:..}, amber: {min, max}, red: {below:..}}` (`:51-53`), compared in `_condition` and `band_of` (`rule_evaluation.py:55-78`). Fractions, not percent.

### 3.3 Limits that matter for H4 (all verified in code)

1. **Closed feature set**: `FEATURES = {cet1_ratio, tier1_ratio, total_capital_ratio, leverage_ratio, npl_ratio, stage2_share, roe_annualised, nace_hhi, sovereign_hhi, loan_growth_qoq, loan_growth_yoy}`; any other feature raises "unsupported feature" (`profile_schema.py:6-11,51-52`). **LCR, large exposure, top ten, affiliated parties cannot be rules** without a code change in the engine.
2. **No dated thresholds**: a rule has one scalar threshold or one set of bands (`rule_evaluation.py:55-78`); there is no per-period value. BNM total capital (≥ 16% to 2018Q2, ≥ 10% from 2018Q3) needs two profiles.
3. **Null thresholds crash**: the schema accepts `status: to_verify` with `threshold: null` (`profile_schema.py:53-56`), but evaluation does `value < threshold` (`rule_evaluation.py:57-60`) and raises `TypeError` for a real value. The skeleton `bnm.yaml` (all thresholds null) cannot be evaluated; rules without a sourced threshold must be **left out** of the BNM profile.
4. **Rule ids drive severity**: severity 3 (regulatory) only for ids ending `_regulatory_min` or `cet1_buffer_warning`; 2 for trend/persistence and red bands; 1 otherwise (`rule_evaluation.py:178-193`). Families come from the feature (`rule_evaluation.py:162-175`). The BNM profile must follow this naming.
5. **EBA period assumption in the trend rules**: before 2018-09-01 a 4-period trend compares with the row 2 periods earlier (semi-annual data), after it with the same date one year earlier (`rule_evaluation.py:81-86`). BNM data are quarterly throughout, so for 2015Q1-2018Q2 a "year-over-year" trend would compare 2 quarters. Config-only remedy: the old-regime profile has no trend rules. Persistence compares with the value 6 months earlier (`rule_evaluation.py:89-94,120-130`), which exists in quarterly data.
6. **EBA NPL series break applied to every bank**: `npl_break()` = `config/panel.yaml: npl_series_break` = 2020-06-30 (`rule_evaluation.py:18-21,111,126`; `panel.yaml:5`). For BNM, NPL trend and persistence rules whose comparison spans 2020-06-30 are `not_evaluated` with flag `series_break`. BNM has no such break in this file. It cannot be set per jurisdiction without a code change; it will be reported as a known limitation (affects 2020Q2-2021Q1 trend and 2020Q2-Q3 persistence, NPL only).
7. **Profile location**: `CONFIG_DIR` is fixed to `app/modules/eba_rules/config` and profiles must be listed in `module.yaml` (`profiles.py:17,51-56`). `config/profiles/bnm_v1.yaml` at the repository root is therefore **not loadable by `load_profile`**; the script reads the YAML itself and calls the public `evaluate_rows(profile, rows)`, which validates it.
8. **Relative rules** use the cross-section of the same period (`rule_evaluation.py:133-146`); the sector total must not be in the bank rows.
9. **Hooks**: `build_panel(..., run_hooks=True)` runs `evaluate_active_profile` (EU profile) and queues ML scoring (`panel.py:480-498`, `hooks.py`). BNM runs must use `run_hooks=False`: the ML models are not applied to BNM.
10. **Bank identity**: the engine uses the integer `bank_id` only (`rule_evaluation.py:34-36`, `alert_level.py:86`); LEI appears only in the importer and the panel builder: `bank.lei char(20) UNIQUE NOT NULL` (`001_baseline.sql:25`), resolved by `bank_identity.py:74-91`, shape `[A-Za-z0-9]{20}` (`load_executor.py:103`). Periods: importer `YYYYMM` → (year, quarter) (`load_executor.py:326-330`); editions: `import_batch.edition_label`, order list `EDITION_ORDER` (`bank_identity.py:28-36`), unknown labels rank last, per-edition dimension file `config/dimensions/<edition>.yaml` (`panel.py:95-104`).

## 4. Paths for H4

Common to both: the BNM profile and thresholds (4.3), the bank registry (4.4), and a **separate database or schema** (4.2).

### 4.1 Path (a): strict — script outside `app/` + existing importer + existing rule engine

Flow: `scripts/bnm/convert_drsb1.py` reads the primary XLSX and writes pseudo-EBA files (`tr_oth_BNM.csv`, `tr_cre_BNM.csv`, `TR_Metadata_BNM.xlsx`) into a scratch directory outside the repo; the existing importer loads them into the separate schema with edition label `BNM`; `build_panel(run_hooks=False)` builds the panel; `scripts/bnm/run_h4.py` evaluates with the BNM profile via the public `evaluate_rows`/`r0_alert`.

**Can the existing importer take BNM data unchanged?** Yes by code reading, with these points:

| Item | What the importer needs | How the script satisfies it | Status |
|---|---|---|---|
| File names | start with `tr_oth/tr_cre/tr_mrk/tr_sov`, `.csv`/`.xlsx` (`staging_service.py:49-62`, `file_detector.py:17-32`) | `tr_oth_BNM.csv`, `tr_cre_BNM.csv` | ok |
| Columns | `lei_code, nsa, period, item, amount` required (`file_detector.py:8-14`); unknown columns refused (`load_executor.py:181-185`) | emit exactly these + the dimension columns of the table + `label` | ok; dry run for exact column set per table |
| LEI | 20 alphanumeric characters, unique | **BNM has no LEI**: the script mints a synthetic id, e.g. `BNMMD` + 15 digits from `config/bnm/banks.yaml`. Stored in `bank.lei`, so `bank.lei` is not a real LEI for BNM banks (document; never mixed with EBA banks because of the separate schema) | semantic compromise, not a blocker |
| Bank names | only from `TR_Metadata` (`load_executor.py:106-135`) | script writes `TR_Metadata_BNM.xlsx` with `lei_code, name, country=MD, finrep=No` | ok |
| Item codes | the panel builder reads EBA codes (2520140 ... 2520603) | script writes the BNM values under those codes; items without SDD mapping become `Unclassified` indicators with `std_code = item` (`load_executor.py:355-369`), no SDD file needed | works in a fresh schema; dry run |
| Edition | label `BNM`, ranks after the known editions (`bank_identity.py:32-36`) | `config/dimensions/BNM.yaml` with `Perf_status` codes "No breakdown…" and "Non Performing" so the NPL ratio is computed from amounts | config only |
| NPL | ratio computed from `fact_cre` amounts | emit row 36 (loans) as "No breakdown" and row 37 (NPL balance) as "Non Performing"; check: computed ratio = row 42 within 0.005 pp | ok |
| Periods | `YYYYMM` | `201503, 201506, 201509, 201512, ...` | ok |
| ROE | `roe_annualised` = annualised profit / CET1 amount (`panel.py:313-324`) | BNM ROE is a ratio on average equity; feeding it requires inventing a profit amount. **Not done**: ROE is left absent (flag `missing_in_source`) and the ROE rules are `not_evaluated` | limitation, reported |
| Leverage | ratio item copied; value 0 = implausible | only emit 2025Q1+ rows | ok |
| Frequency | `semi_annual` assigned to periods ≤ 2018-06-30 (`panel.py:358`) | only affects the quarter-pair logic of growth features (not used by the BNM profile) | note |
| Active versions | **one active version per (year, quarter)** and a normal load deactivates the existing active version of that quarter (`load_executor.py:333-340`) | **BNM must never be loaded into schema `eba`**: a load there would supersede the EBA versions of the same quarters. Use a separate database or schema (4.2) | **hard rule** |

**What actually blocks, if anything:** nothing found in the code that prevents the load into an empty separate schema. The one thing that would block or damage is loading into the schema that holds EBA data. Items marked "dry run" cannot be settled by reading and are Phase B step 1 (on a scratch schema, not `eba`).

Costs of (a) to be reported in the thesis: synthetic LEIs; BNM numbers stored under EBA item codes; ROE not usable.

### 4.2 Where the BNM data live

`connect(schema)` sets `search_path` (`connection.py:9-23`), `EBA_SCHEMA` selects the schema (`settings.py:32`), and the migrator takes a schema (`migrator.py:33`). Options (decision D1 for the owner): (1) new database `eba_bnm` (owner creates it, same server), or (2) schema `bnm_h4` in a new database. Not `eba`, `eba_archive_t3`, `eba_prepared`; not `eba_test` (its `db` fixture empties it after tests, and `pytest_configure` locks `DATABASE_URL` to it). `scripts/common.select_target` knows only `test` and `prod` (`scripts/common.py:12-23`); the BNM scripts set their own `DATABASE_URL` from `.env` (`BNM_DATABASE_URL`, secret not printed). Recommended: option 1.

### 4.3 Path (b): only if (a) is blocked — `app/modules/bnm_ingest/`

New module that writes `bank`, `dataset_version`, `panel_row` directly, no pseudo-EBA files: honest values (ROE and LRcalc written directly, flags like `bnm_definition`), no EBA item codes. What it needs:

- **Separate schema (same as 4.2):** only the new module under `app/modules/bnm_ingest/` plus a CLI in `scripts/bnm/`; the engine and `panel_reader` are unchanged → engine reading below.
- **Same schema as EBA:** requires a migration (app code) because `one_active_version_per_quarter` (`001_baseline.sql:94`) collides on every quarter, and a jurisdiction filter in `panel_reader.PANEL_QUERY` (otherwise ML, public analysis and EU rules read BNM banks). The panel reader is the rule engine's input → **rule engine path changes → H4 not supported.** Therefore (b) is only acceptable in a separate schema, where the "jurisdiction bnm" tag is a label (`bank.country_code='MD'`, `panel_row.flags.jurisdiction='bnm'`, no column).
- `bank.lei` NOT NULL still needs a synthetic id.
- Registration of the module in the app (module registry) is not needed when the CLI imports it; whether the architecture tests (`tests/unit/architecture/`) accept an unregistered module: to verify.

### 4.4 The BNM profile (config only)

Files: `config/profiles/bnm_v1_old.yaml` (≤ 2018Q2) and `config/profiles/bnm_v1_basel3.yaml` (≥ 2018Q3), or one file per regime under `config/profiles/`; the run applies each profile to **all** rows and keeps each row's result from the profile of its regime (so trend/persistence rules in 2018Q3+ still see old-regime history; those that compare across the regime change are `not_evaluated` where the value is absent). The skeleton `app/modules/eba_rules/config/profiles/bnm.yaml` and `regulatory_levels.yaml: bnm: null` stay untouched.

Thresholds and sources (nothing guessed):

| Rule (id follows the engine convention, 3.3 point 4) | Regime | Threshold | Source | Status |
|---|---|---|---|---|
| `total_capital_regulatory_min` | old | 0.16 | file label row 14 "(≥ 16%)" | verified (label) |
| `total_capital_regulatory_min` | Basel III | 0.10 | file label row 19 "(≥ 10%)"; **BNM Reg. 109/2018 par. 130 item 3) "a rate of total own funds instruments of 10.0%"** | verified |
| `cet1_regulatory_min` | Basel III | 0.055 | Reg. 109/2018 par. 130 item 1) "common equity Tier 1 … of 5.5%" | verified against the 2026-consolidated text; items 1-3 carry no amendment note, so in force since 2018-07-30: **confirm against the original Official Monitor text (no. 183-194/899, 2018-06-08)** |
| `tier1_regulatory_min` | Basel III | 0.075 | Reg. 109/2018 par. 130 item 2) "Tier 1 … of 7.5%" | same note |
| `leverage_regulatory_min` | — | 0.03 | par. 130 item 4), **inserted by NBM Decision 176 of 2025-07-31, in force from 2026-01-01** — after the data end (2025Q4) | not applicable to the data; rule omitted (LRcalc from 2025Q1 reported descriptively) |
| old-regime CET1 / Tier 1 minima | old | — | no label threshold, no regulation text read | **to verify**: rules omitted |
| capital buffers (Reg. 110/2018) | — | conservation buffer 2.5% mentioned in the NBM summary of the regulation; paragraph, phase-in, and how it enters a ratio comparison not read | **to verify**: no buffer rule |
| NPL ratio level, trend, persistence | both | none in the file or the regulations read | **to verify**: no absolute NPL threshold; relative rules (`npl_worst_decile`, `cet1_worst_decile`, percentile only, no regulatory threshold) are possible but are EBA-derived design choices → decision D4 |
| ROE rules | both | — | ROE absent in path (a) | rules omitted / `not_evaluated` |
| LCR ≥ 100% | from 2025Q3 | 1.00 | file label row 95 | **not expressible in the engine** (closed feature set) |
| large exposure ≤ 15% | | 0.15 | labels rows 58-60 | **not expressible** |
| top ten ≤ 30% | | 0.30 | labels rows 56-57 | **not expressible** |
| affiliated ≤ 20% (aggregate), < 10% (single) | | 0.20 / 0.10 | labels rows 61-68 | **not expressible** |

R0/R1 for BNM: R0 levels per regime from the table above in `config/bnm/regulatory_levels.yaml`, passed to `r0_alert(row, levels)`; the old regime has only the total-capital level, so CET1/Tier 1 levels would be undefined → decision D3: R0 requires three numbers (`levels.py:27-32`); for the old regime set CET1/Tier 1 levels to 0.0, marked `to_verify` and reported (never breached, so only the total ratio acts), or restrict old-regime R0 to the total ratio. Note: EBA R0 levels include the 2.5% buffer (`regulatory_levels.yaml:6-9`), BNM R0 without buffer is not like-for-like (reported). R1 margin: the grid and F2 choice need event labels; **BNM events are not defined, so R1 margin selection is out of scope; only the R0 level and an R1 at a fixed margin from config can be reported** (decision D5).

Expressing the concentration limits and LCR: reported as **descriptive threshold checks** in the run report (script, config thresholds above), clearly separated from the engine's green/amber/red. They do not enter the engine status.

### 4.5 Bank registry (`config/bnm/banks.yaml`)

14 banks by file name, synthetic id, per-bank file, first/last quarter, `status: active | ceased`, `historical_names: []` (to verify, see 1.3), `jurisdiction: bnm`; `sector_total` listed separately under `benchmark:` (never a bank row, excluded from the bank panel and from the relative-rule cross-section). Separate from EBA banks (no shared file, no crosswalk entry in `config/bank_crosswalk.yaml`, no entry in `config/specialist_institutions.yaml`).

### 4.6 Files each path changes

| File | Path (a) | Path (b) |
|---|---|---|
| `config/bnm/indicators.yaml` (labels → codes, windows, breaks, tokens, units) | config | config |
| `config/bnm/banks.yaml`, `config/bnm/sources.yaml` (sha256), `config/bnm/regulatory_levels.yaml`, `config/bnm/thresholds` | config | config |
| `config/profiles/bnm_v1_old.yaml`, `bnm_v1_basel3.yaml` (repo root) | config | config |
| `config/dimensions/BNM.yaml` (Perf_status codes) | config | not needed |
| `scripts/bnm/convert_drsb1.py` (XLSX → pseudo-EBA CSV + metadata) | script outside app | — |
| `scripts/bnm/load_bnm.py` (separate DB, importer call, `build_panel(run_hooks=False)`) | script outside app | script outside app (calls `bnm_ingest`) |
| `scripts/bnm/run_h4.py` (profiles by regime, R0/R1, run report) | script outside app | same |
| `app/modules/bnm_ingest/**` | — | **app code (new)** |
| `app/modules/eba_rules/**`, `app/core/panel_reader.py`, `app/core/panel.py`, `app/modules/eba_ingest/**` | unchanged | unchanged (only in the same-schema variant: migration + `panel_reader.py`) |
| `tests/unit/test_bnm_*.py` (converter, mapping, windows) | tests | tests |

**H4 readings:**
- (a) nothing under `app/` changes → **H4 supported**.
- (b) in a separate schema: only new ingest code under `app/`, rule engine unchanged → **H4 supported for the rule engine, with the ingest code reported**.
- (b) in the shared schema, or any path that adds a feature (LCR, concentration), a dated threshold, a per-jurisdiction NPL break, or a frequency parameter to the engine → **rule engine needs a change → H4 not supported**.

Reading of the "config only" wording: profiles under repo-root `config/` are not under `app/`. Had the profile been placed in `app/modules/eba_rules/config/` (where `load_profile` looks), `git diff -- app/` would show it (config, not code); the design avoids that.

## 5. H4 operationalisation and verification plan (fixed before any run)

1. **Statement.** H4 tests the portability of the rule engine (R0/R1 and the alert profile) to another regulatory framework. The independent variable is the regulatory profile (EU/EBA vs BNM). Preparing input from a source with another format is done by a script outside the application. BNM data are not used for ML training and no ML model is applied to them (`run_hooks=False`, no `eba_ml` call).
2. **Supported** if the run completes (all banks and quarters evaluated or explicitly `not_evaluated` with a reason) with no change to code, verified by `git diff` against the commit recorded before the work. Two separate checks:
   - application code: `git diff fd840f2f4ca44edfbd2685ae1584609a08f2b323 -- app/` must be empty;
   - rule-engine paths: `git diff fd840f2… -- app/modules/eba_rules app/core/panel_reader.py` must be empty, and reported separately together with the panel/ingest inputs `app/core/panel.py app/modules/eba_ingest`.
   Both outputs are pasted in the run report; uncommitted changes are included by diffing the working tree (`git diff <commit>` without `--cached`) and `git status --short -- app/`. New untracked files under `app/` (`git status --short app/`) count as changes.
3. **Outcome labels.** Strict (a): nothing under `app/` → supported. (b): only new ingest code → supported for the engine, ingest code reported. Engine change → not supported. A config-only change inside `app/` (a profile file or `module.yaml` entry) is *not* code but is reported as such; the design does not need one.
4. **Not-evaluable by the engine is not a failure of H4** but is reported: LCR, concentration limits (descriptive checks only), ROE (path a), leverage before 2025Q1, NPL trend/persistence across 2020-06-30, all trend rules before 2018Q3 (not in the old profile).
5. **Run report** under `data/bnm/H4_run/`: per bank and quarter the status green/amber/red (or `not_evaluated` with the reason), and for every non-green status the rule ids, indicator values and thresholds behind it (taken from `rule_results`), plus: sha256 of every source file (section 1.2) and of the profile and config files, the commit hash, both diffs, row counts per bank and regime, the descriptive concentration/LCR checks, and the list of limitations above. Scratch files outside the repo; `data/bnm/H4_run/` created at run time only.
6. **Safety.** `eba`, `eba_archive_t3`, `eba_prepared` are read-only and never opened by BNM scripts; the BNM scripts refuse to run if the resolved database name is one of them or if the schema is not the configured BNM one; tests on `eba_test`; `.env` loaded, no secrets printed; `bnm_data/` read-only.

## 6. Qualitative check: Banca de Economii, Banca Sociala, Unibank

Their series are 2015Q1-2015Q3 only. The fraud (2014) and the licence withdrawals (2015) precede or coincide with the series, so the check is **descriptive, not early warning**: the data begin after the event and no pre-fraud quarter exists. The report will give, per bank, the first non-green status under the regime profile (all three are in the old regime, only total capital and, where evaluable, relative rules apply). The numbers already visible in the file (not a result of the engine): total capital ratio 2015Q1 / Q2 / Q3 = Banca de Economii 2.66% / 2.21% / −1,662%; Banca Sociala 3.15% / 3.22% / −93.7%; Unibank 13.71% / 16.10% / −191.4%; NPL ratio (2.9) 77.2% / 79.7% / 80.1%, 36.4% / 37.6% / 81.1%, 11.0% / 79.8% / 88.4%. Under the 16% threshold the first red is therefore expected at 2015Q1 for Banca de Economii and Banca Sociala and for Unibank at 2015Q1 (13.71%) — an expectation to confirm by the run, not a finding. Note the extreme values (−1,662%) enter the ratio columns as reported; the old profile has no outlier handling in the engine (outlier flags come from the panel step, `panel.py:425`).

## 7. Decisions needed from the owner before Phase B

- **D1** Database for the BNM run: new database `eba_bnm` (recommended) or schema in a new database. The assistant cannot create it without your say-so.
- **D2** Path: (a) strict, recommended; (b) only after the dry run.
- **D3** R0 for the old regime: CET1/Tier 1 levels 0.0 flagged `to_verify`, or total-ratio-only R0.
- **D4** Relative (percentile) rules in the BNM profile: they are not BNM regulation; include as EBA-derived design or leave out.
- **D5** R1 margin: no BNM event definition exists; report R1 at a fixed margin only, or define BNM events.
- **D6** Historical names of the banks: supply or leave `historical_names` empty.
- **D7** Whether `bnm_data/` (gitignored) should get a tracked manifest (`config/bnm/sources.yaml` holds the sha256 either way).

## 8. Deviation from chapter 3 (source)

Chapter 3 names the PDF disclosures under BNM Regulation 158/2020 as the BNM source. This study uses the BNM report DRSB1 ("Informație privind activitatea economico-financiară a băncilor din RM"), exported as XLSX, instead. Reason: the data are structured (no PDF extraction), cover every bank on the same basis, and come from the same authority. Consequences recorded: indicators are BNM's own computed ratios (BNM NPL classification, ROE on average equity, own LCR/leverage definitions), not EBA definitions; 14 banks and 44 quarters, with three banks present only in 2015Q1-Q3; no LEIs.

## 9. Phase A verification record

Work done read-only: openpyxl reads of the 15 workbooks, code reading, one read of BNM Regulation 109/2018 (English consolidated PDF, saved by the fetch tool, text extracted in the scratchpad), one web search for Regulation 110/2018 (summary only). No database connection was opened, no file under `app/`, `config/`, `data/` or `bnm_data/` was modified. The only repository changes are this file and the memory notes.
