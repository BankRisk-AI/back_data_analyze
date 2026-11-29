# CW-1: evidence for the bank crosswalk before the production rebuild

Date: 2026-11-29. Read-only: `eba` (reference), `eba_prepared` and the metadata of the 12 editions; `eba_test` holds no data
since the test suite emptied it after the AUD-5 rebuild, so the continuity numbers come from `eba` (all facts correct except
the three AUD-5 LEI pairs, which were taken from the raw files: see below). `config/bank_crosswalk.yaml` was not edited.
Scratch scripts outside the repository.

## What this is for
Under the AUD-5 rule every LEI is its own bank. Continuity across an LEI change comes only from **approved** crosswalk
groups, and in the panel only through `continuity_key` (`app/core/panel.py`: growth features and deltas look up the prior
period through the group). So approving a group changes `loan_growth_yoy/qoq`, `npl_delta_qoq`, `cet1_delta_qoq` of the
newer LEI and the `group_crosswalk` flag; it does **not** change `bank_id`, which `scripts/analyses/events.py` (E1-E4)
and the ML dataset still use (see the E4 note below).

## Method
- **Candidates (33 pairs, older LEI → newer LEI):** every consecutive pair of the 22 groups in `config/bank_crosswalk.yaml`
  (15 approved, 7 proposed; 3-member groups give two pairs); the three AUD-5 pairs (also as direct pairs); HSH (banks 24 and
  185); any pair where the newer LEI starts in the period right after the older one ends, same country and a similar name
  (token/sequence similarity >= 0.6); any pair where one LEI is in the other's `previous_leis` in any edition's metadata.
- **Periods reported:** periods with a panel row of the LEI. For the three AUD-5 LEIs the periods come from the raw
  `tr_oth.csv` files (in `eba` their facts sit in the bank of the older LEI); the values at those periods are read from where
  `eba` holds them.
- **Metadata history:** editions whose `TR_Metadata` lists one LEI in the history of the other (either direction).
- **Continuity at the switch:** CET1 amount (`2520102`), total loans (`2520603`, no breakdown, as the panel takes them) and
  total risk exposure amount (`2520138`), newer LEI at its first period (first non-zero value of its first three periods when
  the first period is empty) divided by the older LEI at its last period. 0.70-1.43 counts as continuous.
- **Recommendation rule:** approve = no overlap, same country (or unknown), at most one missing period (only if declared),
  two kinds of evidence (declared in metadata, or similar name) and continuous amounts; reject = common periods, or no
  declaration with different names and amounts far apart; everything else unclear. Six pairs were set by hand
  (marked in the reason text); the rule alone gave the same answer for the others.
- **Panel effect of approving:** rows in the group; `loan_growth_yoy` (12 months) and `loan_growth_qoq` (3 months) values
  that the group makes computable (the prior period exists only in the other LEI, loans present in both, the 2020-06 loan
  series break not crossed); the E4 effect (below).
- **E4 in the sense of `events.py`:** the bank leaves the sample (last report before the end of the 12-month window) and is
  weak at its last report (E1 breach, negative ROE, or NPL in the top decile of its period). "Exit of the older LEI today" is
  what the labelling gives now, with `bank_id` as identity.

## Result
| # | Older LEI → newer LEI | Names | Country | Periods reported (rows) older / newer | Overlap | Metadata history | Crosswalk now | Recommendation |
|---|---|---|---|---|---:|---|---|---|
| 1 | `969500TJ5KRTCJQWXH05` → `FR969500TJ5KRTCJQWXH` | Crédit Agricole Group → Groupe Crédit Agricole | FR | 2014-12..2015-06 (2) / 2015-12..2025-06 (34) | 0 | 10 editions (2017–2025) | approved (credit_agricole_group) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.08, loans 1.06, rwa 1.01) |
| 2 | `9695005MSX1OYEMGDF46` → `FR9695005MSX1OYEMGDF` | Groupe BPCE → Groupe BPCE | FR | 2014-12..2015-06 (2) / 2015-12..2025-06 (34) | 0 | 10 editions (2017–2025) | approved (groupe_bpce) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.05, loans 1.00, rwa 0.99) |
| 3 | `52990082YOVOZIC8QX60` → `DZZ47B9A52ZJ6LT6VV95` | Hypo Real Estate Holding AG → Deutsche Pfandbriefbank AG | DE | 2014-12..2015-06 (2) / 2015-12..2025-06 (34) | 0 | 10 editions (2017–2025) | approved (hypo_real_estate_to_pfandbriefbank) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 0.83, loans 1.07, rwa 0.98) |
| 4 | `PQ0RAP85KK9Z75ONZW93` → `635400L14KNHZXPUZM19` | Bank of Cyprus Public Company Limited → Bank of Cyprus Holdings Public Limited Company | CY | 2014-12..2016-06 (4) / 2016-12..2025-06 (32) | 0 | 10 editions (2017–2025) | approved (bank_of_cyprus) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.00, loans 0.96, rwa 0.99) |
| 5 | `815600D79C96B9661149` → `NNVPP80YIZGEY2314M97` | ICCREA Holding → ICCREA BANCA S.P.A. | IT | 2014-12..2016-06 (4) / 2016-12..2025-06 (32) | 0 | 10 editions (2017–2025) | approved (iccrea) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 0.96, loans 0.97, rwa 0.98) |
| 6 | `3U8WV1YX2VMUHH7Z1Q21` → `635400AKJBGNS5WNQL34` | Allied Irish Banks, Plc → AIB Group plc | IE | 2014-12..2017-06 (6) / 2017-12..2025-06 (30) | 0 | 9 editions (2018–2025) | approved (allied_irish_to_aib) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.01, loans 1.01, rwa 0.97) |
| 7 | `959800DQQUAMV0K08004` → `7CUNS533WID6K7DGFI87` | Criteria Caixa S.A.U. → CaixaBank, S.A. | ES | 2014-12..2017-06 (6) / 2017-12..2025-06 (30) | 0 | 10 editions (2015–2025) | approved (criteria_to_caixabank) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.05, loans 1.00, rwa 0.86) |
| 8 | `Q2GQA2KF6XJ24W42G291` → `635400C8EK6DRI12LJ39` | The Governor and Company of the Bank of Ireland → Bank of Ireland Group plc | IE | 2014-12..2017-06 (6) / 2017-12..2025-06 (30) | 0 | 9 editions (2018–2025) | approved (bank_of_ireland) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.01, loans 1.01, rwa 0.92) |
| 9 | `969500FYSB4IT3QWYB65` → `969500STN7T9MRUMJ267` | Bpifrance S.A. (Banque Publique d’Investissement) → Bpifrance | FR | 2014-12..2020-06 (14) / 2020-09..2025-06 (20) | 0 | 6 editions (2015–2025) | approved (bpifrance) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 0.98, loans 1.02, rwa 1.01) |
| 10 | `549300AUUQG072ATL746` → `KHCL65TP05J1HUW2D560` | Precision Capital S.A. → Quintet Private Bank (Europe) S.A | LU | 2014-12..2021-06 (20) / 2021-09..2023-06 (8) | 0 | 2 editions (2022–2023) | approved (precision_to_quintet) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.00, loans 1.04, rwa 1.03) |
| 11 | `EZKODONU5TYHW4PP1R34` → `254900RNFMDM0P11YR84` | Aareal Bank AG → ATLANTIC LUX HOLDCO S.A R.L. | DE | 2014-12..2022-06 (24) / 2022-09..2025-06 (12) | 0 | 3 editions (2023–2025) | approved (aareal_to_atlantic_lux) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 0.93, loans 1.02, rwa 1.29) |
| 12 | `9598003BP0LHPHDWV834` → `54930056IRBXK0Q1FP96` | ABANCA Holding Financiero, S.A. → Abanca Corporacion Bancaria, S.A. | ES | 2015-12..2019-06 (10) / 2019-09..2025-06 (24) | 0 | 7 editions (2020A–2025) | approved (abanca_holding_to_corporacion) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 0.99, loans 1.08, rwa 1.09) |
| 13 | `5299009N55YRQC69CN08` → `213800DBQIB6VBNU5C64` | ALPHA SERVICES AND HOLDINGS S.A. → Alpha Bank S.A. | GR | 2015-12..2024-06 (30) / 2024-09..2025-06 (4) | 0 | 1 editions (2025–2025) | approved (alpha_services_to_alpha_bank) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 0.99, loans 1.05, rwa 0.96) |
| 14 | `549300K7L8YW8M215U46` → `N1FBEDJ5J41VKZLO2475` | Citibank Holdings Ireland Limited → Citibank Europe plc | IE | 2016-12..2023-06 (24) / 2023-09..2025-06 (8) | 0 | 2 editions (2024–2025) | approved (citibank_holdings_to_europe) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.02, loans 0.80, rwa 1.01) |
| 15 | `529900J3WLMSUC78RN75` → `3H0Q3U74FVFED2SHZT16` | Magyar Bankholding → MBH bankcsoport | HU | 2021-03..2021-06 (2) / 2021-09..2025-06 (16) | 0 | 4 editions (2022–2025) | approved (magyar_bankholding) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 0.95, loans 1.02, rwa 1.01) |
| 16 | `72450032NPOX5UJQTI97` → `724500VLXQUMMD5BJB61` | SNS REAAL N.V. → Volksholding B.V. | NL | 2014-12..2015-06 (2) / 2015-12..2018-06 (6) | 0 | 2 editions (2017–2018) | proposed (sns_volksholding_volksbank) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.40, loans 1.01, rwa 0.78) |
| 17 | `72450032NPOX5UJQTI97` → `724500A1FNICHSDF2I11` | SNS REAAL N.V. → de Volksbank N.V. | NL | 2014-12..2015-06 (2) / 2018-12..2025-06 (14) | 0 | 9 editions (2015–2025) | proposed (sns_volksholding_volksbank) | **approve (via chain)**: same entity as the chain SNS REAAL - Volksholding - de Volksbank; approve the 3-member group, not this direct pair (cet1_amt 1.59, loans 1.04, rwa 0.63) |
| 18 | `529900JP9C734S1LE008` → `9ZHRYM6F437SQJ6OUG95` | Raiffeisen-Landesbanken-Holding GmbH → Raiffeisen Bank International AG | AT | 2014-12..2016-06 (4) / 2016-12..2025-06 (32) | 0 | none | proposed (raiffeisen_land_to_rbi) | **unclear**: amounts continuous (cet1_amt 1.23, loans 1.22, rwa 0.98) but no declaration and unrelated names [cet1_amt at 2017-06; loans at 2017-06; rwa at 2017-06] |
| 19 | `529900USFSZYPS075O24` → `529900GJD3OQLRZCKW37` | VW Financial Services AG → Volkswagen Bank Gesellschaft mit beschränkter Haftung | DE | 2014-12..2016-06 (4) / 2017-12..2023-06 (22) | 0 | none | proposed (volkswagen_entities) | **unclear**: perimeter differs (amounts x0.57-0.77), 2 periods missing, no declaration: group parent vs its bank subsidiary (cet1_amt 0.77, loans 0.65, rwa 0.57) |
| 20 | `5299004SNO5GECIBWJ18` → `529900S9YO2JHTIIDG38` | Promontoria Sacher Holding N.V. → BAWAG Group AG | AT | 2014-12..2017-06 (6) / 2017-12..2025-06 (30) | 0 | 9 editions (2018–2025) | proposed (promontoria_to_bawag) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.14, loans 1.16, rwa 1.20) |
| 21 | `6SCPQ280AIY8EP3XFW53` → `529900ODI3047E2LIV03` | Nordea Bank - group → Nordea Bank Abp | SE/FI | 2014-12..2018-06 (8) / 2018-09..2025-06 (28) | 0 | none | proposed (nordea_group_to_abp) | **approve**: country SE->FI, no declaration, but adjacent, same name "Nordea Bank" and amounts within 3% (the group's change of domicile) (cet1_amt 1.00, loans 1.03, rwa 0.99) |
| 22 | `724500DWE10NNL1AXZ52` → `BFXS5XCH7N0Y05NIXW11` | ABN AMRO Group N.V. → ABN AMRO Bank N.V. | NL | 2014-12..2018-06 (8) / 2018-09..2025-06 (28) | 0 | 1 editions (2015–2015) | proposed (abn_amro_group_to_bank) | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.01, loans 1.01, rwa 1.00) |
| 23 | `5493009W2E2YDCXY6S81` → `222100K6QL2V4MLHWQ08` | Novo Banco, SA → LSF NANI INVESTMENTS S.A R.L. | PT | 2015-12..2018-06 (6) / 2018-09..2025-06 (28) | 0 | none | proposed (novo_banco_to_lsf_nani) | **unclear**: amounts continuous (cet1_amt 0.97, loans 1.03, rwa 0.97) but no declaration and unrelated names |
| 24 | `724500VLXQUMMD5BJB61` → `724500A1FNICHSDF2I11` | Volksholding B.V. → de Volksbank N.V. | NL | 2015-12..2018-06 (6) / 2018-12..2025-06 (14) | 0 | 8 editions (2019–2025) | proposed (sns_volksholding_volksbank) | **approve**: declared in metadata, one period missing, amounts continuous (cet1_amt 1.02, loans 0.98, rwa 0.99) |
| 25 | `529900GJD3OQLRZCKW37` → `529900SSGT49ZZSWYE62` | Volkswagen Bank Gesellschaft mit beschränkter Haftung → Volkswagen Financial Services AG | DE | 2017-12..2023-06 (22) / 2024-09..2025-06 (4) | 0 | 1 editions (2025–2025) | proposed (volkswagen_entities) | **unclear**: declared only in 2025 metadata, but amounts x2.3-3.1 and 4 periods missing: subsidiary bank vs group parent (cet1_amt 3.00, loans 2.27, rwa 3.14) |
| 26 | `95980020140005986047` → `54930056IRBXK0Q1FP96` | Abanca Holding Hispania → Abanca Corporacion Bancaria, S.A. | ES | 2014-12..2015-06 (2) / 2019-09..2025-06 (24) | 0 | 8 editions (2015–2025) | partial: ('abanca_holding_to_corporacion', 'approved') | **approve (via chain)**: covered by the chain Holding Hispania - Holding Financiero - Corporacion; approve the 3-member group (cet1_amt 1.21, loans 1.36, rwa 1.24) |
| 27 | `95980020140005986047` → `9598003BP0LHPHDWV834` | Abanca Holding Hispania → ABANCA Holding Financiero, S.A. | ES | 2014-12..2015-06 (2) / 2015-12..2019-06 (10) | 0 | 3 editions (2017–2019) | partial: ('abanca_holding_to_corporacion', 'approved') | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.04, loans 1.00, rwa 1.01) |
| 28 | `549300TJUHHEE8YXKI59` → `549300GT0XFTFHGOIS94` | BFA Tenedora De Acciones, S.A. → BFA Tenedora de Acciones, S.A.U. | ES | 2014-12..2016-06 (4) / 2016-12..2020-06 (12) | 0 | 6 editions (2015–2020S) | none | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 1.01, loans 0.96, rwa 0.99) |
| 29 | `5493006P8PDBI8LC0O96` → `815600E4E6DCD2D25E30` | Banco Popolare Società Cooperativa → BANCO BPM SOCIETA' PER AZIONI | IT | 2014-12..2016-06 (4) / 2016-12..2025-06 (32) | 0 | none | none | **unclear**: similar name and adjacent but amounts jump (cet1_amt 1.31, loans 1.43, rwa 1.76) [cet1_amt at 2017-06; loans at 2017-06; rwa at 2017-06] |
| 30 | `549300W9STRUCJ2DLU64` → `NNVPP80YIZGEY2314M97` | Veneto Banca SCpA → ICCREA BANCA S.P.A. | IT | 2014-12..2016-06 (4) / 2016-12..2025-06 (32) | 0 | none | partial: ('iccrea', 'approved') | **reject**: different entity: no declaration, amounts far apart, and Iccrea Banca already belongs to the Iccrea group (cet1_amt 0.68, loans 1.34, rwa 0.60) |
| 31 | `549300J0GSZ83GTKBZ89` → `222100ZXZ9BRGDMKXL75` | NOVA KREDITNA BANKA MARIBOR D.D. → BISER TOPCO S.A R.L. | SI | 2014-12..2016-06 (4) / 2016-12..2022-06 (18) | 0 | 3 editions (2017–2019) | none | **unclear**: declared and adjacent but amounts jump (cet1_amt 0.67, loans 1.13, rwa 1.14) |
| 32 | `TUKDD90GPC79G1KOE162` → `529900OQ416JMY9LQO42` | Hamburg Commercial Bank AG → HSH Beteiligungs Management GmbH | DE | 2014-12..2016-06, 2018-09..2025-06 (32) / 2016-12..2018-06 (4) | 0 | 7 editions (2019–2025) | none | **approve**: declared in 8 editions, the two LEIs tile the periods exactly, loans and RWA continuous at both switches (A->B loans 0.94, RWA 0.80; B->A loans 0.97, RWA 0.98); CET1 amount drops at the first switch (4485 -> 1804, CET1 ratio 13.0% -> 6.5%) and recovers: a real capital event, not a break |
| 33 | `529900D4CD6DIB3CI904` → `AT0000000000043000VB` | (no metadata) → VOLKSBANK WIEN AG VB | None | 2015-12..2016-06 (2) / 2016-12..2025-06 (32) | 0 | 10 editions (2017–2025) | none | **approve**: declared in metadata, adjacent, amounts continuous (cet1_amt 0.95, loans 0.99, rwa 0.90) |

Continuity and panel effect (same row numbers):

| # | CET1 amount new/old | Loans new/old | RWA new/old | Rows in the group | `loan_growth_yoy` newly computable | `loan_growth_qoq` newly computable | `yoy` non-null now on the newer LEI | Exit of the older LEI today (E4) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 1.08 | 1.06 | 1.01 | 36 | 2 | 0 | 28 | leaves, not weak: no E4 (2 rows in window) |
| 2 | 1.05 | 1.00 | 0.99 | 36 | 2 | 0 | 28 | leaves, not weak: no E4 (2 rows in window) |
| 3 | 0.83 | 1.07 | 0.98 | 36 | 2 | 0 | 28 | leaves, not weak: no E4 (2 rows in window) |
| 4 | 1.00 | 0.96 | 0.99 | 36 | 2 | 0 | 26 | 2 E4 rows: weak at last report (npl top decile) |
| 5 | 0.96 | 0.97 | 0.98 | 36 | 2 | 0 | 26 | leaves, not weak: no E4 (2 rows in window) |
| 6 | 1.01 | 1.01 | 0.97 | 36 | 2 | 0 | 24 | leaves, not weak: no E4 (2 rows in window) |
| 7 | 1.05 | 1.00 | 0.86 | 36 | 2 | 0 | 24 | leaves, not weak: no E4 (2 rows in window) |
| 8 | 1.01 | 1.01 | 0.92 | 36 | 2 | 0 | 24 | leaves, not weak: no E4 (2 rows in window) |
| 9 | 0.98 | 1.02 | 1.01 | 34 | 1 | 1 | 17 | 2 E4 rows: weak at last report (roe<0) |
| 10 | 1.00 | 1.04 | 1.03 | 28 | 4 | 1 | 8 | 4 E4 rows: weak at last report (roe<0) |
| 11 | 0.93 | 1.02 | 1.29 | 36 | 4 | 1 | 12 | leaves, not weak: no E4 (4 rows in window) |
| 12 | 0.99 | 1.08 | 1.09 | 34 | 3 | 1 | 2 | leaves, not weak: no E4 (4 rows in window) |
| 13 | 0.99 | 1.05 | 0.96 | 34 | 4 | 1 | 4 | 4 E4 rows: weak at last report (npl top decile) |
| 14 | 1.02 | 0.80 | 1.01 | 32 | 4 | 1 | 8 | leaves, not weak: no E4 (4 rows in window) |
| 15 | 0.95 | 1.02 | 1.01 | 18 | 2 | 1 | 14 | leaves, not weak: no E4 (2 rows in window) |
| 16 | 1.40 | 1.01 | 0.78 | 8 | 2 | 0 | 4 | 2 E4 rows: weak at last report (roe<0) |
| 17 | 1.59 | 1.04 | 0.63 | 16 | 0 | 0 | 10 | 2 E4 rows: weak at last report (roe<0) |
| 18 | 1.23 | 1.22 | 0.98 | 36 | 1 | 0 | 23 | leaves, not weak: no E4 (2 rows in window) |
| 19 | 0.77 | 0.65 | 0.57 | 26 | 0 | 0 | 14 | leaves, not weak: no E4 (2 rows in window) |
| 20 | 1.14 | 1.16 | 1.20 | 36 | 2 | 0 | 22 | leaves, not weak: no E4 (2 rows in window) |
| 21 | 1.00 | 1.03 | 0.99 | 36 | 2 | 1 | 20 | leaves, not weak: no E4 (2 rows in window) |
| 22 | 1.01 | 1.01 | 1.00 | 36 | 2 | 1 | 20 | leaves, not weak: no E4 (2 rows in window) |
| 23 | 0.97 | 1.03 | 0.97 | 34 | 2 | 1 | 20 | 2 E4 rows: weak at last report (roe<0, npl top decile) |
| 24 | 1.02 | 0.98 | 0.99 | 20 | 1 | 0 | 10 | leaves, not weak: no E4 (2 rows in window) |
| 25 | 3.00 | 2.27 | 3.14 | 26 | 0 | 0 | 0 | leaves, not weak: no E4 (4 rows in window) |
| 26 | 1.21 | 1.36 | 1.24 | 26 | 0 | 0 | 2 | leaves, not weak: no E4 (2 rows in window) |
| 27 | 1.04 | 1.00 | 1.01 | 12 | 2 | 0 | 6 | leaves, not weak: no E4 (2 rows in window) |
| 28 | 1.01 | 0.96 | 0.99 | 16 | 2 | 0 | 9 | leaves, not weak: no E4 (2 rows in window) |
| 29 | 1.31 | 1.43 | 1.76 | 36 | 1 | 0 | 23 | 2 E4 rows: weak at last report (roe<0) |
| 30 | 0.68 | 1.34 | 0.60 | 36 | 2 | 0 | 26 | 2 E4 rows: weak at last report (roe<0, npl top decile) |
| 31 | 0.67 | 1.13 | 1.14 | 22 | 2 | 0 | 10 | 2 E4 rows: weak at last report (npl top decile) |
| 32 | 0.40 | 0.94 | 0.80 | 36 | 4 | 1 | - | 2 E4 rows: weak at last report (roe<0) |
| 33 | 0.95 | 0.99 | 0.90 | 34 | 2 | 0 | 24 | leaves, not weak: no E4 (2 rows in window) |

### Reading the table
- **The 15 approved rows are all confirmed** (`approve`): no overlap, declared in metadata in every case, adjacent periods and
  amounts within 0.7-1.43 (largest: Aareal/Atlantic Lux RWA 1.29, Citibank loans 0.80, Hypo Real Estate CET1 0.83).
  (Row 12 and row 26/27 are the Abanca chain, see below.)
- **Proposed groups:** approve Nordea (row 21), ABN AMRO (22), Promontoria/BAWAG (20), SNS REAAL → Volksholding → de Volksbank
  (16, 24; the direct pair 17 is covered by the chain). Leave unclear: Raiffeisen Landesbanken-Holding → RBI (18: no
  declaration, the successor's first period is empty, amounts continuous from 2017-06), Novo Banco → LSF Nani (23: amounts
  within 3% but no declaration and unrelated names), the two Volkswagen links (19, 25: the group parent and its bank report
  different perimeters, amounts x0.57-0.77 and x2.3-3.1).
- **Not in the crosswalk yet, recommended:** BFA Tenedora (28, declared in 6 editions, same name, amounts 0.96-1.01),
  Abanca Holding Hispania → Holding Financiero (27: the missing first link of the approved Abanca group), HSH (32),
  Volksbank Wien (33: the old LEI `529900D4…` has no metadata of its own, declared in 10 editions as history of
  `AT0000000000043000VB`).
- **Reject:** Veneto Banca → Iccrea Banca (30; an automatic hit of the name rule: no declaration, amounts far apart, and
  Iccrea Banca already belongs to the Iccrea group). Unclear: Banco Popolare → Banco BPM (29: similar name, adjacent, but
  amounts jump 1.3-1.8x: a merger), Nova KBM → Biser Topco (31: declared, CET1 x0.67).

### The three AUD-5 pairs
1. **de Volksbank / SNS REAAL (row 17, and the chain 16, 24).** The three LEIs never overlap: SNS REAAL 2014-12..2015-06,
   Volksholding 2015-12..2018-06, de Volksbank 2018-12..2025-06. Declared in 2015, 2017, 2018, 2019 ... 2025 metadata. Loans
   are continuous across both switches (1.01, 0.98); CET1 x1.40 and RWA x0.78 at the first switch. Approve the three-member
   group `sns_volksholding_volksbank`. Its current evidence line ("de Volksbank has 0 panel periods") comes from the old
   mis-attachment and is obsolete: de Volksbank has 14 periods of its own.
2. **BFA Tenedora (row 28).** `549300TJ…` (2014-12..2016-06) and `549300GT…` (2016-12..2020-06): the same name, declared in
   both directions in 6 editions, amounts 1.01 / 0.96 / 0.99. Approve; without it the 16-period bank splits into 4 + 12 rows.
3. **Abanca (rows 12, 26, 27).** Chain `9598002…` Holding Hispania (2014-12..2015-06) → `9598003B…` Holding Financiero
   (2015-12..2019-06, amounts 1.04/1.00/1.01) → `54930056…` Corporacion (2019-09..2025-06, 0.99/1.08/1.09). The approved group
   has only the last two members; add the first (row 27). The direct pair (row 26) is the whole chain with a 10-period gap
   and is not needed.
4. **HSH (row 32).** Hamburg Commercial Bank AG `TUKDD90G…` reports 2014-12..2016-06 and 2018-09..2025-06; HSH Beteiligungs
   Management `529900OQ…` reports exactly 2016-12..2018-06. No overlap, no missing period. Loans 0.94 and 0.97 and RWA 0.80 and
   0.98 at the two switches; CET1 amount 4,485 → 1,804 (ratio 13.0% → 6.5%) at the first, a real capital event that reverses.
   Approve one group; this is the only candidate where the older LEI comes back.

### Effect of approving what is recommended and not yet approved
9 pairs (rows 16, 20, 21, 22, 24, 27, 28, 32, 33; the two chain duplicates 17 and 26 are not counted):
**228 panel rows** get a group `continuity_key`, **19 `loan_growth_yoy`** and **3 `loan_growth_qoq`**
values become computable (a few per pair: the switch itself only bridges the 12 or 3 months after it). Seven pairs
are exits of a not-weak bank, so there is no E4 in the first place.

**E4:** two of the nine pairs remove an exit in the weak state, SNS REAAL → Volksholding (last report 2015-06, ROE < 0) and HSH
(`529900OQ…`, last report 2018-06, ROE < 0): 2 E4 rows each. Among the approved groups already in `config/`, the older LEI is
weak at its last report for Bank of Cyprus (NPL top decile), Bpifrance, Precision/Quintet (ROE < 0) and Alpha Services (NPL top
decile) (rows 4, 9, 10, 13): 2-4 E4 rows each. **These exits are still labelled today**, because `events.py`
builds E4 from `bank_id`, not from the group. Approving does not remove them unless the label uses the group key (the
older LEI would then not leave the sample). That is a decision for the labelling, not for the crosswalk; the numbers above
say how many rows it concerns (12 rows in the 4 approved groups, 4 more in the two recommended ones).

## Limits
- Amounts are the three totals of the panel's own items. A continuous ratio is evidence of continuity, not proof of identity:
  a holding that consolidates a bank looks continuous, a subsidiary does not.
- External facts (a bank's change of domicile, a merger) are not used for the numbers; the Nordea recommendation names the
  domicile change only to explain the country mismatch.
- Name similarity is token/sequence based; pairs with the same country, adjacent periods and unrelated names (Novo Banco →
  LSF Nani) are found only through the crosswalk or the metadata. Other such pairs may exist.
- E4 weakness uses the panel of `eba`; NPL ranks are over all panel rows of the period.

## Decisions (CW-2, 2026-11-29)
Owner decisions applied in `config/bank_crosswalk.yaml` (rule in `docs/memory/DECISIONS.md` D010, row numbers as above):

| Decision | Rows | Result |
|---|---|---|
| The 15 approved groups | 1-15 | kept unchanged (Abanca only gets a first member) |
| Approved | 16/24 (3-member SNS REAAL - Volksholding - de Volksbank), 20, 21, 22 | now `approved` |
| Added to an approved group | 27 | Abanca Holding Hispania `95980020140005986047` is the first member of `abanca_holding_to_corporacion` |
| New groups | 28 BFA Tenedora, 32 HSH (banks 24 and 185), 33 Volksbank Wien, 23 Novo Banco / LSF Nani (owner decision: Lone Star's holding since 2017; amounts within 3%), 31 Nova KBM / Biser Topco (declared in 3 editions; loans 1.13, RWA 1.14; CET1 x0.67 from holding-level consolidation) | `approved`; 24 approved groups in all |
| Not approved, removed (the file has no "rejected" status) | 18 Raiffeisen Landesbanken-Holding / RBI, 19 and 25 Volkswagen entities, 29 Banco Popolare / Banco BPM, 30 Veneto Banca / Iccrea Banca | reasons in D010 |

The obsolete line "de Volksbank has 0 panel periods" is gone: the SNS group's evidence now cites rows 16/24 and the 14 periods
of de Volksbank. The panel in `eba` was not rebuilt, so its growth features still use the old crosswalk until the production
rebuild; the analyses read the new file.

**Analyses by economic bank.** `scripts/analyses` now treats the approved group (`unit`; else the bank) as "the same bank" for
E4 exits, episode starts, the bank bootstrap, train/test bank overlap and event profiles; `bank_id` stays for display. Labels
and thresholds are unchanged. Measured on `eba` (read-only, provisional: `eba` still has the AUD-5 mis-attachment, so the SNS,
BFA and Abanca LEIs are not separated yet), RECOMMENDED label (weak, E3 weak, exits, no scope), semiannual, 12 m:

| | before (bank_id) | after (economic bank) |
|---|---:|---:|
| banks in the panel | 203 | 179 |
| labelled rows / event rows | 2,213 / 104 | 2,259 / 92 |
| E4 rows | 39 | 26 (13 removed, 0 added) |
| episodes (starts) | 54 | 49 (6 gone, 1 new) |
| banks with at least one episode | 43 | 38 |

Removed E4 rows (bank, period, group): 11 Bank of Cyprus 2015-12, 2016-06 (`bank_of_cyprus`); 58 Bpifrance 2020-06;
82 Precision Capital 2020-12, 2021-06; 101 Nova KBM 2015-12, 2016-06; 115 Novo Banco 2017-12, 2018-06; 128 Alpha Services
2023-12, 2024-06; 185 HSH Beteiligungs 2017-12, 2018-06. The one new episode start is bank 24 (Hamburg Commercial) 2015-12:
its 12-month window now ends in the HSH Beteiligungs rows (CET1 13.0% to 6.5%), where it used to be unknown. 45 rows
changed from unknown to labelled and 13 E4 rows to non-event.
