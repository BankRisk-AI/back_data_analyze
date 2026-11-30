-- FIX-B (BACKEND-AUDIT-1 SEC-02): audit_log is append-only for TRUNCATE too.
-- The row trigger audit_log_no_update_delete (011/016) does not fire on TRUNCATE. This statement trigger refuses it unless the
-- session says so explicitly: SET eba.allow_audit_truncate = 'on' (test cleanup and reset tooling, from an owner connection only).
-- The first barrier is the privilege: the application role has no TRUNCATE on audit_log (scripts/db/grants.sql).
CREATE OR REPLACE FUNCTION audit_log_no_truncate() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF coalesce(current_setting('eba.allow_audit_truncate', true), '') <> 'on' THEN
    RAISE EXCEPTION 'audit_log is append-only: TRUNCATE is refused (set eba.allow_audit_truncate = on in an owner session to allow it)'
      USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS audit_log_no_truncate ON audit_log;
CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log
  FOR EACH STATEMENT EXECUTE FUNCTION audit_log_no_truncate();
