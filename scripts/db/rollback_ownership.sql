-- Undo scripts/db/transfer_ownership.sql: hand the objects of the application schemas back to the role named in :previous_owner
-- (normally postgres). Run as a SUPERUSER, connected to ONE database, with the services stopped:
--   psql -d <database> -v previous_owner=postgres -f scripts/db/rollback_ownership.sql
-- Explicit like the transfer: the database, the schemas public and staging and the objects in them; never REASSIGN OWNED BY.
-- The privileges granted to eba_app / eba_bnm_ro stay (harmless once DATABASE_URL points at the previous role again).
\set ON_ERROR_STOP on
\if :{?previous_owner}
\else
\echo 'pass -v previous_owner=<role> (the role that owned the objects before, e.g. postgres)'
\quit
\endif

SELECT format('ALTER DATABASE %I OWNER TO %I', current_database(), :'previous_owner')
 WHERE (SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database()) <> :'previous_owner' \gexec

SELECT format('ALTER SCHEMA %I OWNER TO %I', nspname, :'previous_owner') FROM pg_namespace
 WHERE nspname IN ('public', 'staging') AND pg_get_userbyid(nspowner) <> :'previous_owner' \gexec

SELECT format('ALTER %s %I.%I OWNER TO %I',
              CASE c.relkind WHEN 'r' THEN 'TABLE' WHEN 'p' THEN 'TABLE' WHEN 'v' THEN 'VIEW' WHEN 'm' THEN 'MATERIALIZED VIEW'
                             WHEN 'f' THEN 'FOREIGN TABLE' WHEN 'S' THEN 'SEQUENCE' END, n.nspname, c.relname, :'previous_owner')
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname IN ('public', 'staging') AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
   AND pg_get_userbyid(c.relowner) IN ('eba_owner', 'eba_app')
   AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e')
   AND NOT (c.relkind = 'S' AND EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype IN ('a', 'i')))
 ORDER BY c.relkind = 'S', c.relname \gexec

SELECT format('ALTER FUNCTION %s OWNER TO %I', p.oid::regprocedure, :'previous_owner')
  FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
 WHERE n.nspname = 'public' AND p.prokind IN ('f', 'p') AND pg_get_userbyid(p.proowner) = 'eba_owner'
   AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e') \gexec
