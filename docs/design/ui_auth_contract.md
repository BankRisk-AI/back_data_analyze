# UI contract for authentication (React repository)

Base: every path below is under the same origin as the UI (`/api/...`). All requests use `fetch(url, {credentials: "include"})`. JSON in and out; errors are `application/problem+json` with `type` (stable code), `title`, `detail`, `request_id`.
Tokens live in HttpOnly cookies: JavaScript never sees them and nothing is stored in localStorage or sessionStorage.

## Endpoints

| call | request | success | notes |
|---|---|---|---|
| `POST /api/auth/login` | `{"username","password"}` | 200 `{"user":{"user_id","username","role"},"csrf_token","access_expires_in":900}` + 3 cookies | 401 `invalid-credentials` for every failure (unknown, wrong password, disabled, locked); after 5 wrong passwords the user is locked for 15 minutes (same answer) |
| `POST /api/auth/refresh` | none (cookie) + header `X-CSRF-Token` | 200 same body as login, new cookies | rotates the refresh token; call it once, single-flight |
| `POST /api/auth/logout` | none + header `X-CSRF-Token` | 200 `{"status":"logged_out"}`, cookies cleared | revokes the whole session; works with an expired access token |
| `GET /api/auth/me` | none | 200 `{"user_id","username","role","csrf_token"}` | use at start-up to learn whether a session exists (401 = go to login) and the role |
| `GET /api/health` | none | 200 `{"status":"ok"\|"degraded"}` | public; details at `GET /api/health/details` (login) |

API clients (scripts) use `POST /api/auth/token` (same body as login, answer has `access_token`, `expires_in`, `user`; no refresh token, no cookies; log in again after 15 minutes) with `Authorization: Bearer ...`; they need no CSRF header. The UI does not use them.

## Cookies

| name | value | Path | flags | lifetime |
|---|---|---|---|---|
| `eba_access` | access JWT | `/` | HttpOnly, SameSite=Lax, Secure (off only for local http) | 15 min |
| `eba_refresh` | refresh JWT | `/api/auth` | HttpOnly, SameSite=Lax, Secure | 8 h |
| `eba_csrf` | CSRF token | `/` | **not** HttpOnly (the UI reads it), SameSite=Lax, Secure | 8 h |

Development server on another port: same site (`localhost`), so the cookies work; the API needs `EBA_CORS_ORIGINS=http://localhost:5173` (explicit origin, credentials allowed) and the UI must use `credentials: "include"`.

## CSRF

Every POST, PUT, PATCH and DELETE (including `/api/auth/refresh` and `/api/auth/logout`) must send `X-CSRF-Token: <value of the eba_csrf cookie>` (or the `csrf_token` of the login / me answer; it is the same value for the whole session). GET is exempt. Missing or wrong: 403 `csrf-failed`. The `Origin` header, when the browser sends it, must be the UI's origin.

## Errors the UI must handle

| status | `type` | meaning | UI action |
|---|---|---|---|
| 401 | `token-expired` | access token expired (the session may still be alive) | `POST /api/auth/refresh` once, then repeat the request once; several parallel 401s share one refresh |
| 401 | `unauthorized` | no cookie / no token | go to the login page |
| 401 | `token-invalid` | bad or foreign token | go to the login page |
| 401 | `token-revoked` | user disabled, role or password changed by an admin, logged out elsewhere, or refresh token reused | clear local state, go to the login page (do not retry) |
| 401 | `invalid-credentials` | login failed | show "invalid username or password" (never say which) |
| 403 | `forbidden` | role not allowed | show "not allowed"; never retry; hide the control |
| 403 | `csrf-failed` | missing/wrong `X-CSRF-Token` | re-read the cookie / call `GET /api/auth/me`, retry once |
| 409 | `training-in-progress` | a training job is already queued or running | show the running experiment |
| 409 | `last-admin` | the last active admin cannot be demoted or disabled | show the message |
| 422 | `weak-password`, `invalid-parameter` | input refused | show `detail` |
| 409 | `user-exists` | username taken | show the message |
| 404 | `bnm-no-data` | `GET /api/bnm/status` or `/api/bnm/banks/{id}/quarters/{period}` for a quarter the run has no data for (an unknown bank stays `not-found`) | show a plain message "no data for this quarter" and offer the quarter list from `GET /api/bnm/periods`; not an error page |
| 503 | `bnm-unavailable` | the BNM database (`BNM_DATABASE_URL`) or the recorded H4 run files are not available; only `/api/bnm/*` answers this, the rest of the API is unaffected | show "Moldovan banks view not available"; do not retry automatically |

If a refresh itself returns 401, the session is over: go to the login page. A rotated refresh token must never be sent twice (reuse revokes the whole session: `token-revoked`).

## Roles and controls

The role comes from `GET /api/auth/me` (and login/refresh). Hiding is only a convenience: the server enforces everything.

| area | user | admin |
|---|---|---|
| dashboards, banks, panel, alerts, indicator series, **Moldovan banks (`/api/bnm/*`, read-only)**, model results, experiments, datasets, predictions, explanations, exports, jobs, imports (read), compare models | yes | yes |
| upload an import, load, validation, drop staging (`POST /api/imports`, `.../load`, `.../validation`, `DELETE .../staging?confirm=<id>`) | hide | show |
| ML: create dataset, start training (`POST /api/ml/datasets`, `/api/ml/experiments`), cancel, promote champion, archive (`?confirm=<id>`), delete model (body `{"model_name"}`) | hide | show |
| admin page: users (`GET/POST /api/admin/users`, `PATCH /api/admin/users/{id}` with `role` / `is_active`, `POST /api/admin/users/{id}/password` with `new_password`), audit (`GET /api/admin/audit?limit=&offset=`) | hide | show |

Password policy shown on forms: at least 12 characters, at most 128, not equal to the username, not a common password. Usernames: 3-64 characters from `A-Z a-z 0-9 _ . @ -`.

## ML scores of one bank (read-only, any logged-in user)

`bank_id` is the integer id of the other bank routes. Errors are Problem+JSON: 401 without login, 404 unknown bank or model, 422 bad `period`/`model_id`. Nothing is written.

| route | answer |
|---|---|
| `GET /api/ml/banks/{bank_id}/scores?period=YYYY-MM` | `bank_id`, `period_end`, `models`, `no_score_reason`. `period` optional: default = the latest period in which the bank has a score (else the latest scored period of any bank). `models`: the champion first, then the evaluation models (T-7 LR, RF): `{model_id, name, algorithm, status, role: champion\|evaluation model, design, test_metrics: {roc_auc, pr_auc, recall_top10, precision_top10, base_rate, ci_bank, n_events}, score, rank, n_scored, percentile, alerts, contributions}`. `rank` 1 = highest score among the banks scored by that model in the period (ties share the best rank), `percentile` = 100 x (n_scored - rank) / (n_scored - 1) (100 = highest). `alerts`: one per stored threshold setting, the model's default alert mode first: `{setting, alert, threshold, top_share, note}` (`top_10pct_per_period`: `top_share` 0.1; `operating_point_validation_f2`: `threshold` and note "chosen on validation; test recall 0.19"; evaluation models have only the default mode). `contributions`: the stored top 5 `{feature, base_indicator, is_missing_indicator, value, contribution}`; `base_indicator` is the feature without its variant suffix (`npl_ratio:rank` -> `npl_ratio`); a `:missing` column has `is_missing_indicator: true` and a null `value`. For LR `contribution` = coefficient x standardised value. A model without a score for that bank/period has `score`, `rank`, `n_scored`, `percentile` null and empty `alerts`/`contributions`. `no_score_reason` `{code, message}` is set when no model has a score: `specialist_institution`, `not_a_scoring_period` (only June/December are scored), `missing_features`, `no_panel_row`. Show the metrics with their `ci_bank` (post-hoc T-7 design, wide intervals); T3 stays the pre-specified result. |
| `GET /api/ml/banks/{bank_id}/history?model_id=` | `bank_id`, `model` `{model_id, name, algorithm, status, role}` (default: the champion), `periods` oldest first: `{period_end, score, rank, n_scored, percentile, alerts: [{setting, alert}]}` for every period the model scored the bank. |

## Units (how to format numbers)

- **BNM**: every ratio (`total_capital_ratio`, `tier1_ratio`, `cet1_ratio`, `npl_ratio`, `leverage_ratio`, `minima[].level`, `band_from`, rule `value`/`threshold`, descriptive-check `value`/`limit`) is a **fraction**: 0.2364 = 23.64%, multiply by 100 for a percent. `lcr` is a fraction too (2.5 = 250%).
- **ML**: `score`, `probability`, `operating_point`, `threshold`, `top_alert_share`, `top_share` and every model metric (`roc_auc`, `pr_auc`, `recall_top10`, `precision_top10`, `base_rate`, `brier`, `ci_*`) are **fractions** between 0 and 1 (0.19 = 19%). **Percent (0-100)** only where the field says so: `percentile` of the bank score routes and `progress` of an experiment. Feature `value`s are in the feature's own unit (ratios as fractions, `:rank` 0-1, `:rz` a z-score).

## ML registry rows (`/api/ml/models`, `/api/ml/models/{id}`, `/api/ml/experiments`, `/api/ml/experiments/{id}`)

`ModelRow` = `model_id, experiment_id, name, target, grid, algorithm, hyperparameters, artifact_sha256, model_card, status, protected, created_at`. `model_card` (T-7 champion and evaluation models): `design` ("T-7 final"), `design_full`, `role` (`evaluation model`; the champion has none, its `status` says champion), `default_alert_mode`, `top_alert_share`, `operating_point`, `operating_point_name`, `operating_point_source*`, `operating_point_validation {f2_oof, oof_rows, oof_events}`, `operating_point_test {rows, events, alerts, caught, precision, recall}` (the `operating_point*` fields are null on evaluation models), `algorithm`, `format`, `feature_set`, `features`, `label`, `label_spec`, `grid`, `hyperparameters`, `seeds`, `cv_scores {mean_pr_auc, pr_auc_by_year, all_candidates}`, `test_metrics {roc_auc, pr_auc, base_rate, brier, recall_top10, precision_top10, ci_bank, ci_country, n_rows, n_events, n_banks, n_countries}`, **`training {rows, events, start, end}`** (training period, ISO dates), `model_sha256`, `dataset_sha256`, `panel_hash`, `git_head`, `config_sha256`, `source`, `note`, `python`. Older designs (T3, stage 5c) carry a subset and other keys (`tail_quantile`, `operating_point_f2`, `r0_levels`, ...), passed through. `ExperimentRow` = `experiment_id, dataset_id, config, seed, folds, budget, status, progress (percent), metrics {cv, test, pooled, final}, artifact_refs {job_id, bundle, model_sha256, result}, created_at, updated_at, protected, created_by`.

## Moldovan banks (BNM) routes (read-only, any logged-in user)

All `GET`, all need a login (no admin-only route), all answer 503 `bnm-unavailable` when the BNM database is not configured. Periods are quarters `YYYYQn` (e.g. `2015Q1`); ratios are fractions (0.2364 = 23.64%). Every success body carries `run` (which run it shows: `kind` `h4_record` = the frozen thesis result, or `current` = an operational run, with `label`, `directory`, `run_date`, `source_sha256`; show the label whenever kind is `current`, so a current figure is never taken for the thesis record), `source` (BNM DRSB1: report, url, export settings, download date, file, sha256, baseline commit of the H4 run) and `notes` (definitional notes: BNM NPL per Regulation 231/2011 not the EBA NPE definition; ROE not available; CET1 = Tier 1 in the old regime; statuses are the recorded H4 run, not recomputed). Show the notes next to any BNM figure.

| call | answer |
|---|---|
| `GET /api/bnm/periods` | `periods`: the quarters present in the run, newest first, `{period, regime}`; use it for the quarter selector (default = first entry) |
| `GET /api/bnm/banks` | `banks`: 14 banks `{id, name, status: active\|failed\|no_longer_reported, first_quarter, last_quarter, last_reported_quarter, licence_withdrawal, historical_names}`: `failed` only where a licence withdrawal is recorded with a source (`licence_withdrawal` `{year, date, note, source_url}` (`date` = full ISO date, e.g. 2015-10-16, from `config/bnm/banks.yaml`; `note` = plain text, "licence withdrawn by the NBM Executive Board (2014 fraud)"; `source_url` = the NBM notice, show it as a link)); today Banca de Economii, Banca Sociala and Unibank, "licence withdrawn in 2015 (2014 fraud)", source "to verify: BNM decision" - show the "to verify"); `no_longer_reported` for any other bank whose series ends before the last quarter (BCR Chisinau, `last_reported_quarter` 2024Q4; do not call it failed or closed); `benchmark`: the sector total `{name, role}` (not a bank, never in a bank list) |
| `GET /api/bnm/status?profile=legal\|npl_eba&period=2018Q3` | `profile` `{key, label, regulatory, name}`, `period`, `regime` (`old` up to 2018Q2, `basel3` after), `counts`, `banks`: `{id, name, status: green\|amber\|red, reason, r0_alert, r1_alert, triggered_rules}`; default profile `legal`, default period the latest; 404 for a quarter without data, 422 for a bad profile or period |
| `GET /api/bnm/banks/{id}/series` | per quarter `minima_profile` (the profile of that quarter's regime, `bnm_old v1` up to 2018Q2, `bnm_basel3 v1` from 2018Q3) and `minima`: the regulatory levels of that profile, read from the profile file: `{rule_id, indicator, kind: minimum\|buffer_band, level, band_from, source, status}` (fractions like `indicators`; `indicator` is a key of `indicators`; `minimum` = draw a line at `level` (old: total capital 0.16; Basel III: CET1 0.055, Tier 1 0.075, total capital 0.10); `buffer_band` = the conservation buffer, CET1 between `band_from` and `level` (0.055-0.08); `source` = regulation and paragraph or the DRSB1 label, `status` verified\|to_verify: show both); the line changes at 2018Q3, so draw it per quarter, not as one constant. Also per quarter `indicators` (`total_capital_ratio`, `tier1_ratio`, `cet1_ratio`, `npl_ratio`, `leverage_ratio` where present, `lcr` and `lcr_definition` where present) and `status` for both profiles (`legal`, `npl_eba`) |
| `GET /api/bnm/banks/{id}/quarters/{period}` | `indicators`, `profiles.legal` and `profiles.npl_eba` (`status`, `reason`, `rules`: `{rule_id, family, severity, value, threshold, threshold_source, threshold_status}`), and `descriptive_checks` (LCR, large exposure, top ten, affiliated parties: `{group, indicator, source_row, value, limit, limit_kind, threshold_text, breach, counted, note, limit_source}`) |
| `GET /api/bnm/banks/{id}/ml-explore` | **EXPERIMENTAL** (BNM-ML-2a). Scores of the frozen EU T-7 model for one bank, from the write-once run `data/bnm/ml_explore/` (not the H4 run; `BNM_RUN_DIR` does not apply). `label` is always `"experimental, EU model, not validated on Moldova"`: show it next to every number. `threshold` 0.172820 (EU operating point, not calibrated for Moldova), `model`, `rows` (June/December, oldest first): `{period (YYYYQn), score (0-1, not a probability for Moldova), rank (1 = highest in the period), banks_in_period (10-14), above_threshold, band_min, band_max (lowest/highest score over the primary run and the six sensitivity variants: draw the band, not only the point), features_present (0-7), regime: {case_id, regime, start, end} or null (listed BNM regime in that period)}`; `cases`: the reference cases of the bank `{case_id, regime, regime_start, regime_end, source_url (BNM page), label: consistent\|inconsistent\|inconclusive\|not labelled\|descriptive only, label_reason, pre_start_rows, rows[]}` (a label is descriptive, never a test; `descriptive only` / `not labelled` mean no label is possible); `run`: `{model_sha256, git_head}` (provenance of the recorded run; no timestamp). Raw feature values are not exposed. 404 `not-found` unknown bank, 404 `bnm-no-data` the bank has no exploratory rows, 503 `bnm-unavailable` the run files are missing, 409 `bnm-ml-integrity` a recorded hash (model, DRSB1 export, `config/bnm/ml_cases.yaml`) or the row count differs from `run.json` (do not show the scores) |

Profile labels the UI must show next to the status: `legal` = "BNM regulatory"; `npl_eba` = "sensitivity: EBA NPL thresholds, non-regulatory" (never present it as BNM regulation). The descriptive checks are outside the rule engine and do not change the status; a check with `counted: false` is an older definition superseded in 2019Q2.

The API reads the run folder `BNM_RUN_DIR` (default `data/bnm/current/`; when that folder has no `summary.json` it falls back to the frozen `data/bnm/H4_run/`, the thesis record, tag `h4-result`). Operational runs: `python -m scripts.bnm.run_h4 --storage <dir> --out data/bnm/current` (and again with `--variant _npl_eba`); the tool refuses to write into `H4_run/`.
