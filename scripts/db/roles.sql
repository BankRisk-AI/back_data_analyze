-- Database roles of the application (FIX-B, BACKEND-AUDIT-1 SEC-01). Idempotent: run it as a superuser, connected to the database
-- you are setting up (once per database: eba, eba_bnm, eba_test). Roles are cluster-wide, the grants are per database.
--
--   eba_owner   LOGIN. Owns the databases, schemas and objects; runs migrations, init_db, rebuild_all, the BNM load scripts.
--   eba_app     LOGIN. The API and the worker (DATABASE_URL): DML only, audit_log SELECT/INSERT only, no TRUNCATE, no DDL in public.
--   eba_bnm_ro  LOGIN. The BNM view (BNM_DATABASE_URL): SELECT on the tables it reads in eba_bnm.
--
-- No password is stored here. Set them afterwards with  \password eba_owner  (hidden prompt, nothing in the history), or pass them as
-- psql variables for an unattended run:  psql -v owner_password=... -v app_password=... -v bnm_ro_password=... -f scripts/db/roles.sql
-- (the values then show in the shell history and, depending on log_statement, in the server log: prefer \password).
--
--   psql -d <database> -f scripts/db/roles.sql
\set ON_ERROR_STOP on

SELECT 'CREATE ROLE eba_owner LOGIN' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eba_owner') \gexec
SELECT 'CREATE ROLE eba_app LOGIN' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eba_app') \gexec
SELECT 'CREATE ROLE eba_bnm_ro LOGIN' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eba_bnm_ro') \gexec

-- attributes (no role can create roles, databases or bypass row security; none is a superuser)
ALTER ROLE eba_owner LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS;
ALTER ROLE eba_app LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS;
ALTER ROLE eba_bnm_ro LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS;
ALTER ROLE eba_bnm_ro SET default_transaction_read_only = on;

\if :{?owner_password}
ALTER ROLE eba_owner PASSWORD :'owner_password';
\endif
\if :{?app_password}
ALTER ROLE eba_app PASSWORD :'app_password';
\endif
\if :{?bnm_ro_password}
ALTER ROLE eba_bnm_ro PASSWORD :'bnm_ro_password';
\endif

-- connect rights on the current database
SELECT format('GRANT CONNECT ON DATABASE %I TO eba_owner, eba_app, eba_bnm_ro', current_database()) \gexec

\ir grants.sql
