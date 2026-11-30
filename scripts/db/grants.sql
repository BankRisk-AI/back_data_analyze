-- Object privileges of the application roles in ONE database (plain SQL, idempotent). Run connected to the database, as the owner role
-- (eba_owner) or a superuser, after the roles exist (roles.sql) and again after ownership was transferred or the schema was recreated.
-- It is also what the test setup runs after it recreates the schema of eba_test.
--
-- eba_app     SELECT/INSERT/UPDATE/DELETE on the application tables, USAGE on sequences; audit_log: SELECT and INSERT only;
--             schema_migrations: SELECT only; no TRUNCATE, no TRIGGER, no REFERENCES, no DDL in `public`.
--             In the `staging` schema it may create and drop its own staging tables (the importer does, at run time).
-- eba_bnm_ro  SELECT on the three tables the BNM view reads (bank, dataset_version, panel_row); nothing else (no app_user, no audit_log).
-- Default privileges: tables and sequences that eba_owner creates later (migrations) grant eba_app correctly.

-- eba_app: public --------------------------------------------------------------------------------------------------------------------
GRANT USAGE ON SCHEMA public TO eba_app;
REVOKE CREATE ON SCHEMA public FROM eba_app;        -- no DDL in public, also when the schema was recreated (the default privilege below grants CREATE on new schemas)
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO eba_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO eba_app;

ALTER DEFAULT PRIVILEGES FOR ROLE eba_owner IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO eba_app;
ALTER DEFAULT PRIVILEGES FOR ROLE eba_owner IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO eba_app;
ALTER DEFAULT PRIVILEGES FOR ROLE eba_owner GRANT USAGE, CREATE ON SCHEMAS TO eba_app;       -- a recreated `staging` schema

-- append-only audit trail and read-only migration ledger (revoke what the blanket grant gave)
DO $$
BEGIN
  IF to_regclass('public.audit_log') IS NOT NULL THEN
    REVOKE ALL ON TABLE public.audit_log FROM eba_app;
    GRANT SELECT, INSERT ON TABLE public.audit_log TO eba_app;
  END IF;
  IF to_regclass('public.schema_migrations') IS NOT NULL THEN
    REVOKE ALL ON TABLE public.schema_migrations FROM eba_app;
    GRANT SELECT ON TABLE public.schema_migrations TO eba_app;
  END IF;
END
$$;

-- eba_app: staging (the importer creates and drops its tables there) ------------------------------------------------------------------
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'staging') THEN
    GRANT USAGE, CREATE ON SCHEMA staging TO eba_app;
  END IF;
END
$$;

-- eba_bnm_ro: the BNM view -----------------------------------------------------------------------------------------------------------
GRANT USAGE ON SCHEMA public TO eba_bnm_ro;
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['bank', 'dataset_version', 'panel_row'] LOOP
    IF to_regclass('public.' || t) IS NOT NULL THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM eba_bnm_ro', t);
      EXECUTE format('GRANT SELECT ON TABLE public.%I TO eba_bnm_ro', t);
    END IF;
  END LOOP;
END
$$;
