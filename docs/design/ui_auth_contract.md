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

If a refresh itself returns 401, the session is over: go to the login page. A rotated refresh token must never be sent twice (reuse revokes the whole session: `token-revoked`).

## Roles and controls

The role comes from `GET /api/auth/me` (and login/refresh). Hiding is only a convenience: the server enforces everything.

| area | user | admin |
|---|---|---|
| dashboards, banks, panel, alerts, indicator series, model results, experiments, datasets, predictions, explanations, exports, jobs, imports (read), compare models | yes | yes |
| upload an import, load, validation, drop staging (`POST /api/imports`, `.../load`, `.../validation`, `DELETE .../staging?confirm=<id>`) | hide | show |
| ML: create dataset, start training (`POST /api/ml/datasets`, `/api/ml/experiments`), cancel, promote champion, archive (`?confirm=<id>`), delete model (body `{"model_name"}`) | hide | show |
| admin page: users (`GET/POST /api/admin/users`, `PATCH /api/admin/users/{id}` with `role` / `is_active`, `POST /api/admin/users/{id}/password` with `new_password`), audit (`GET /api/admin/audit?limit=&offset=`) | hide | show |

Password policy shown on forms: at least 12 characters, at most 128, not equal to the username, not a common password. Usernames: 3-64 characters from `A-Z a-z 0-9 _ . @ -`.
