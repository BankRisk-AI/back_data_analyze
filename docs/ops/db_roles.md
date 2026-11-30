# Database roles on production (FIX-B: BACKEND-AUDIT-1 SEC-01, SEC-02)

Today the application connects as the superuser `postgres`, which also owns every table. This procedure moves to three least-privilege roles.
Everything below is for **you** to run on production; it was rehearsed on a scratch database and applied to `eba_test` only. Passwords are
never written in the repository: you choose them and type them at a hidden prompt.

## The result

| role | login | owns | what it may do | used by |
|---|---|---|---|---|
| `eba_owner` | yes | the databases `eba`, `eba_bnm`, their schemas `public` and `staging` and every object in `public` | everything on its own objects: migrations, DDL, TRUNCATE | `MIGRATION_DATABASE_URL`: migrator, `init_db`, `reset_data`, `rebuild_all`, the BNM load scripts |
| `eba_app` | yes | only the tables the importer creates in `staging` | SELECT/INSERT/UPDATE/DELETE on the application tables; `audit_log`: SELECT and INSERT only; `schema_migrations`: SELECT; USAGE on sequences; create and drop staging tables; temporary tables; **no** TRUNCATE, TRIGGER, REFERENCES, no DDL in `public`, no `GRANT` | `DATABASE_URL`: API and worker |
| `eba_bnm_ro` | yes | nothing | SELECT on `bank`, `dataset_version`, `panel_row` of `eba_bnm` only; `default_transaction_read_only = on`; no `app_user`, no `audit_log` | `BNM_DATABASE_URL`: the BNM view |

None of the three is a superuser, can create roles or databases, or bypasses row security. Tables that `eba_owner` creates later (new migrations)
grant `eba_app` correctly through default privileges. `audit_log` is also protected by the statement trigger of migration 017: a `TRUNCATE` is refused
unless the **owner** session sets `eba.allow_audit_truncate = on` (the application role cannot TRUNCATE at all).

At start-up the API and the worker check their own role: with `EBA_ENV=production` (the default) they refuse to start as a superuser, as a role that can
create roles or databases, or as the owner of the tables of the application schema; in development they log a warning.

Roles are cluster-wide in PostgreSQL. Creating them does not give them access to `eba_archive_t3` or `eba_prepared` (no grants), but until you revoke
it PostgreSQL lets any role connect to any database; step 8 closes that for `eba` and `eba_bnm`. The archive databases are not touched by this procedure.

## Before you start

- Run the commands from the project directory, as an operating-system user that can run `psql -U postgres` (adapt `-h/-p` to your server).
- Stop the API and the worker (step 3 changes ownership; running processes would hold locks).
- Choose three strong passwords. Use URL-safe characters (letters, digits, `-`, `_`) so they can be put in a URL unchanged, for example the output of
  `python -c "import secrets; print(secrets.token_urlsafe(24))"` (generate each one separately; do not paste them into chat or files that are tracked).

## Steps, in order

### 1. Back up

```bash
mkdir -p ~/backups/db_roles_$(date +%Y%m%d)   # outside the repository, mode 700
chmod 700 ~/backups/db_roles_$(date +%Y%m%d)
for db in eba eba_bnm; do pg_dump -U postgres -Fc "$db" -f ~/backups/db_roles_$(date +%Y%m%d)/$db.dump; done
pg_dumpall -U postgres --globals-only -f ~/backups/db_roles_$(date +%Y%m%d)/globals.sql     # roles as they are now
for f in ~/backups/db_roles_$(date +%Y%m%d)/*.dump; do pg_restore --list "$f" > /dev/null && echo "readable: $f"; done
chmod 600 ~/backups/db_roles_$(date +%Y%m%d)/*
cp .env ~/backups/db_roles_$(date +%Y%m%d)/env.before && chmod 600 ~/backups/db_roles_$(date +%Y%m%d)/env.before
```

### 2. Create the roles and their grants (no password in the command)

`roles.sql` creates the roles if missing, fixes their attributes, grants CONNECT on the current database and runs `grants.sql`. It is idempotent: run it once
per database.

```bash
psql -U postgres -d eba     -f scripts/db/roles.sql
psql -U postgres -d eba_bnm -f scripts/db/roles.sql
```

Set the passwords with the hidden prompt (once, roles are cluster-wide):

```bash
psql -U postgres -d postgres
\password eba_owner
\password eba_app
\password eba_bnm_ro
\q
```

### 3. Transfer ownership (services stopped)

Explicit `ALTER ... OWNER TO` over the database, the schemas `public` and `staging` and the objects in them; staging tables go to `eba_app` (it drops them).
It never uses `REASSIGN OWNED BY postgres`.

```bash
psql -U postgres -d eba     -f scripts/db/transfer_ownership.sql
psql -U postgres -d eba_bnm -f scripts/db/transfer_ownership.sql
```

### 4. Grants again, now as the owner

Ownership changed, so repeat the grants as `eba_owner` (this also makes the default privileges belong to the new owner):

```bash
psql -h localhost -U eba_owner -d eba     -f scripts/db/grants.sql
psql -h localhost -U eba_owner -d eba_bnm -f scripts/db/grants.sql
```

### 5. Update `.env`

Edit `.env` (mode 600) so that it contains, with your passwords (shown here as `<...>`; no other file needs them):

```
DATABASE_URL=postgresql://eba_app:<app password>@localhost:5432/eba
MIGRATION_DATABASE_URL=postgresql://eba_owner:<owner password>@localhost:5432/eba
BNM_DATABASE_URL=postgresql://eba_bnm_ro:<bnm_ro password>@localhost:5432/eba_bnm
EBA_ENV=production
```

`TEST_DATABASE_URL`, `TEST_MIGRATION_DATABASE_URL` and `TEST_BNM_RO_DATABASE_URL` stay on `eba_test` (they were set up with the same roles).
The scripts of `scripts/bnm` derive the owner URL of `eba_bnm` from `MIGRATION_DATABASE_URL` (same role, database name of `BNM_DATABASE_URL`).

### 6. Apply migration 017 (the TRUNCATE trigger) as the owner

`init_db` uses the owner URL for `--target prod`:

```bash
python -m scripts.data.init_db --target prod
```

For `eba_bnm` point the owner URL at that database for this one command (the password is read without echo):

```bash
read -rsp 'eba_owner password: ' OWNERPW; echo
export DATABASE_URL="postgresql://eba_owner:${OWNERPW}@localhost:5432/eba_bnm" MIGRATION_DATABASE_URL="postgresql://eba_owner:${OWNERPW}@localhost:5432/eba_bnm"
python -m scripts.data.init_db --target prod
unset DATABASE_URL MIGRATION_DATABASE_URL OWNERPW
```

### 7. Start the API and the worker, then verify

Both must start without the message `refusing to start`. If one refuses, `DATABASE_URL` still points at a powerful role.
Verification queries (run each as the role written in front; the expected result follows):

```sql
-- as postgres, in eba and in eba_bnm: who owns what (expected: only eba_owner in public, eba_app for staging tables)
SELECT n.nspname, pg_get_userbyid(c.relowner) AS owner, c.relkind, count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname IN ('public','staging') AND c.relkind IN ('r','S','v') GROUP BY 1,2,3 ORDER BY 1,2,3;
SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname IN ('eba','eba_bnm');          -- eba_owner, eba_owner

-- as postgres: the roles (expected: all f / f / f, eba_bnm_ro with default_transaction_read_only=on)
SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolconfig FROM pg_roles WHERE rolname LIKE 'eba\_%' ESCAPE '\' ORDER BY 1;

-- as eba_app (psql -h localhost -U eba_app -d eba): expected t, t, f, f, f for audit_log
SELECT has_table_privilege('audit_log','SELECT'), has_table_privilege('audit_log','INSERT'), has_table_privilege('audit_log','UPDATE'),
       has_table_privilege('audit_log','DELETE'), has_table_privilege('audit_log','TRUNCATE');
SELECT has_table_privilege('panel_row','TRUNCATE'), has_table_privilege('panel_row','DELETE');       -- f, t
TRUNCATE audit_log;                      -- ERROR: permission denied for table audit_log
CREATE TABLE public.probe (x int);       -- ERROR: permission denied for schema public

-- as eba_owner (psql -h localhost -U eba_owner -d eba)
TRUNCATE audit_log;                      -- ERROR: audit_log is append-only: TRUNCATE is refused ...  (do NOT set eba.allow_audit_truncate)
SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1;                                -- core/017_audit_log_no_truncate

-- as eba_bnm_ro (psql -h localhost -U eba_bnm_ro -d eba_bnm)
SELECT count(*) FROM panel_row;          -- 489
SELECT count(*) FROM app_user;           -- ERROR: permission denied for table app_user
DELETE FROM panel_row;                   -- ERROR: cannot execute DELETE in a read-only transaction
```

Then in the application: log in, open the alert list and `GET /api/bnm/banks` (200, not 503); run one small import/validation job if you want to see the worker
create and drop a staging table as `eba_app`.

### 8. Optional hardening: who may connect

```sql
-- as postgres
REVOKE CONNECT ON DATABASE eba FROM PUBLIC;
GRANT  CONNECT ON DATABASE eba TO eba_owner, eba_app;
REVOKE CONNECT ON DATABASE eba_bnm FROM PUBLIC;
GRANT  CONNECT ON DATABASE eba_bnm TO eba_owner, eba_bnm_ro, eba_app;
```

(The superuser is not affected. Do it last, so a mistake does not lock you out of step 7.)

### 9. Maintenance afterwards

- New migrations: run as before (`python -m scripts.data.init_db --target prod`): they run as `eba_owner`, default privileges grant `eba_app` DML on the new tables.
  If a migration creates a table that should be append-only or read-only for the application, add it to `scripts/db/grants.sql` and re-run that file as the owner.
- `reset_data` and `rebuild_all` use the owner role (`select_target(..., owner=True)`); they never truncate `audit_log` or `app_user`.
- The only way to empty `audit_log` is an owner session with `SET eba.allow_audit_truncate = 'on'` (test cleanup does this on `eba_test`; never do it on production).

## Rollback

Choose the smallest step that fixes the problem; the services stay stopped while you do it.

1. **Only the application cannot start / a permission is missing.** Put the previous `DATABASE_URL` (the old role) back in `.env` (`~/backups/db_roles_<date>/env.before` has
   it) and restart. Nothing else needs undoing: the new roles only add access paths.
2. **Return the objects to the old owner** (after step 3), for each database, as a superuser:
   ```bash
   psql -U postgres -d eba     -v previous_owner=postgres -f scripts/db/rollback_ownership.sql
   psql -U postgres -d eba_bnm -v previous_owner=postgres -f scripts/db/rollback_ownership.sql
   ```
3. **Remove migration 017** (additive; only needed if you want the database exactly as before), as `postgres`, in `eba` and `eba_bnm`:
   ```sql
   DROP TRIGGER IF EXISTS audit_log_no_truncate ON audit_log;
   DROP FUNCTION IF EXISTS audit_log_no_truncate();
   DELETE FROM schema_migrations WHERE version = 'core/017_audit_log_no_truncate';
   ```
   (Do not do this and keep running `init_db` from this code version: it would apply 017 again.)
4. **Drop the roles** once nothing uses them (in each database first `DROP OWNED BY eba_app, eba_bnm_ro, eba_owner;`, which only removes their privileges and default privileges
   because they own nothing after step 2; then, once: `DROP ROLE eba_app, eba_bnm_ro, eba_owner;`). Skip this if you plan to try again: the roles are harmless without grants.
5. **Last resort:** restore the dumps of step 1 (`dropdb eba && createdb eba && pg_restore -d eba <dump>`; for roles `globals.sql`) and put `env.before` back.
