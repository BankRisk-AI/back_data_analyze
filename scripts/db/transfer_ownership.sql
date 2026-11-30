-- Hand the objects of the application schemas to eba_owner (FIX-B). Run as a SUPERUSER, connected to ONE database, after roles.sql.
-- Explicit and limited: the database, the schemas `public` and `staging`, and the objects in them. It never uses REASSIGN OWNED BY (that
-- would also move objects of other schemas, extensions and system objects). Extension members are skipped.
--   * `public` relations, functions: eba_owner
--   * tables in `staging`: eba_app (the importer creates and drops them at run time; only the owner can drop a table)
-- Idempotent: objects that already have the right owner are not touched. Afterwards run scripts/db/grants.sql again.
--
--   psql -d <database> -f scripts/db/transfer_ownership.sql
\set ON_ERROR_STOP on

SELECT format('ALTER DATABASE %I OWNER TO eba_owner', current_database())
 WHERE (SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database()) <> 'eba_owner' \gexec

SELECT format('ALTER SCHEMA %I OWNER TO eba_owner', nspname) FROM pg_namespace
 WHERE nspname IN ('public', 'staging') AND pg_get_userbyid(nspowner) <> 'eba_owner' \gexec

-- relations of `public`: tables, partitioned tables, views, materialized views, foreign tables and sequences that stand alone
-- (a sequence owned by a column follows its table)
SELECT format('ALTER %s %I.%I OWNER TO eba_owner',
              CASE c.relkind WHEN 'r' THEN 'TABLE' WHEN 'p' THEN 'TABLE' WHEN 'v' THEN 'VIEW' WHEN 'm' THEN 'MATERIALIZED VIEW'
                             WHEN 'f' THEN 'FOREIGN TABLE' WHEN 'S' THEN 'SEQUENCE' END, n.nspname, c.relname)
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
   AND pg_get_userbyid(c.relowner) <> 'eba_owner'
   AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e')
   AND NOT (c.relkind = 'S' AND EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype IN ('a', 'i')))
 ORDER BY c.relkind = 'S', c.relname \gexec

-- functions of `public` (the audit trigger functions)
SELECT format('ALTER FUNCTION %s OWNER TO eba_owner', p.oid::regprocedure)
  FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
 WHERE n.nspname = 'public' AND p.prokind IN ('f', 'p') AND pg_get_userbyid(p.proowner) <> 'eba_owner'
   AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e') \gexec

-- staging tables belong to the application role
SELECT format('ALTER TABLE %I.%I OWNER TO eba_app', n.nspname, c.relname)
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'staging' AND c.relkind IN ('r', 'p') AND pg_get_userbyid(c.relowner) <> 'eba_app' \gexec
