# Architectural and Workflow Decisions

Decisions shared across all AI coding agents.

## D001 — Shared cross-agent memory
- Status: Accepted
- Decision: Use portable Markdown files stored in Git.
- Reason: Claude Code, Codex, Gemini CLI and other agents must share project context.
- Location: `docs/memory/`

## D002 — Single source of shared instructions
- Status: Accepted
- Decision: `AGENTS.md` contains common agent rules.
- Agent-specific files remain short and reference shared instructions.
- Reason: Avoid duplicated rules and inconsistent behavior.

## D003 — Token efficiency
- Status: Accepted
- Decision: Load only the memory and source files relevant to the current task.
- Keep summaries concise and avoid repeating historical context.
- Reason: Reduce context consumption and unnecessary analysis.

## D004 — Automatic session memory updates
- Status: Accepted
- Decision: At the end of each work session, agents update `CURRENT.md`
  and append a concise session summary.
- Update `PROJECT.md` and `DECISIONS.md` only when durable facts or decisions change.
- Reason: Preserve continuity between agents and sessions.

## D005 — Local memory validation
- Status: Accepted
- Decision: Provide a Python standard-library script to validate memory files.
- Validation must not modify project files automatically.
- Reason: Detect missing sections and malformed memory structure safely.

## D006 — Single task prompt
- Status: Accepted
- Decision: Keep `.github/prompts/prompt.txt` as the only task prompt file.
- Do not create duplicate task prompts.
- Reason: Maintain one place for the user's active task instructions.

## D007 — Database test safety
- Status: Accepted
- Decision: `TEST_DATABASE_URL` must point exclusively to a disposable test database.
- Never run destructive test setup against production or important data.
- Reason: `tests/conftest.py` drops and recreates `public` and `staging`.

## D008 — Git safety
- Status: Accepted
- Decision: Agents must not commit or push unless explicitly requested.
- Reason: Keep version-control operations under user control.

## D009 — Bank identity at ingest (AUD-5)
- Status: Accepted
- Decision: which bank a source LEI belongs to is decided from the edition's own files: current LEI of its metadata (or not mentioned) = the bank with that LEI; listed in the history of exactly one bank of the same metadata = that bank; several = refuse and log. The history already in the database never decides. Bank metadata come from the newest edition (`bank.metadata_edition`); `previous_leis` only grow; no merge at ingest.
- Reason: a lookup in the database depends on the import order (edition 2016 has no metadata) and attached 106,196 fact rows of `eba` to the bank of an older LEI. Joining LEIs is the owner's crosswalk. Details: `docs/audit/AUD-5_bank_identity.md`.

## D010 — Bank crosswalk approval rule (CW-2)
- Status: Accepted
- Decision: a crosswalk group is approved when the succession is declared in the TR_Metadata of at least one edition, or backed by documented external ownership evidence (owner decision), AND loans and RWA are continuous at the switch (new/old 0.70-1.43). A CET1 amount outside that range needs an explanation in the evidence line. Different perimeters (parent vs subsidiary) stay separate. A group is approved or not in the file: there is no "rejected" status, a rejected candidate is removed and recorded here.
- Applied 2026-11-29 (rows of `docs/audit/CW-1_crosswalk_evidence.md`): approved sns_volksholding_volksbank (3 members, rows 16/24), promontoria_to_bawag (20), nordea_group_to_abp (21), abn_amro_group_to_bank (22), novo_banco_to_lsf_nani (23, owner decision), nova_kbm_to_biser_topco (31), bfa_tenedora (28), hsh_hamburg_commercial_bank (32), volksbank_wien (33); Abanca Holding Hispania added as first member of abanca_holding_to_corporacion (27).
- Not approved and removed: raiffeisen_land_to_rbi (18: no declaration, successor's first period empty), volkswagen_entities (19, 25: group parent and bank subsidiary report different perimeters, amounts x0.57-0.77 and x2.3-3.1), Banco Popolare -> Banco BPM (29: merger, amounts x1.3-1.8), Veneto Banca -> Iccrea Banca (30: different entity, amounts far apart, Iccrea Banca already in the Iccrea group).

## D011 — Economic bank in scripts/analyses (CW-2)
- Status: Accepted
- Decision: where "the same bank" matters (E4 exits, episode starts, bank bootstrap, bank overlap train/test, event profiles) the analyses use the continuity key of the approved crosswalk (`unit`: group id, else bank_id); a bank leaves the sample only when its group does. `bank_id` stays for display and per-bank pages. The panel's own semantics and LabelSpec/thresholds are unchanged.

## D012 — Authentication and roles (STAGE-6)

- Decision: JWT (HS256, PyJWT) access 15 min + rotated refresh 8 h, argon2id passwords, roles `user` (read and analyse) and `admin` (imports, training, model lifecycle, users); the role is read from the database on every request, never from the token; deny by default in a pure-ASGI middleware, authorisation by `require_user` / `require_admin` on every route; browser sessions use HttpOnly cookies with a session-bound CSRF token, scripts use Bearer. `audit_log` is append-only; `data/ml/reference`, `data/ml/T7_final`, the frozen v1.1 profile, raw files and audit rows are never deletable through the app.
- Reason: the application had no users; admin actions (train, delete) must be attributable and restricted. Details: `docs/design/auth.md`.

