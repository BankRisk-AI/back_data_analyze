-- STAGE-6 (AUTH): users, refresh tokens, append-only audit log, authors of jobs and experiments.
-- No user is created here: the first admin is made by `python -m app create-admin --username X`.

-- app_user: roles 'user' and 'admin' (the primary key stays user_id: import_batch.created_by and audit_log reference it)
ALTER TABLE app_user DROP CONSTRAINT IF EXISTS app_user_role_check;
UPDATE app_user SET role = CASE role WHEN 'analyst' THEN 'user' WHEN 'administrator' THEN 'admin' ELSE role END;
ALTER TABLE app_user
  ADD CONSTRAINT app_user_role_check CHECK (role IN ('user', 'admin')),
  ADD COLUMN is_active     boolean     NOT NULL DEFAULT true,
  ADD COLUMN token_version integer     NOT NULL DEFAULT 0,
  ADD COLUMN last_login_at timestamptz,
  ADD COLUMN failed_logins integer     NOT NULL DEFAULT 0,
  ADD COLUMN locked_until  timestamptz;
CREATE UNIQUE INDEX app_user_username_lower ON app_user (lower(username));

-- refresh tokens: only the SHA-256 of the token is stored; family_id links a rotation chain
CREATE TABLE refresh_token (
  jti         uuid PRIMARY KEY,
  user_id     integer     NOT NULL REFERENCES app_user (user_id) ON DELETE CASCADE,
  family_id   uuid        NOT NULL,
  token_hash  char(64)    NOT NULL UNIQUE,
  issued_at   timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  revoked_at  timestamptz,
  replaced_by uuid);
CREATE INDEX refresh_token_family ON refresh_token (family_id);
CREATE INDEX refresh_token_user ON refresh_token (user_id);

-- audit_log: who (user_id), which request, what, on what, with which outcome; append-only
ALTER TABLE audit_log
  ADD COLUMN request_id text,
  ADD COLUMN outcome    text NOT NULL DEFAULT 'success' CHECK (outcome IN ('success', 'denied', 'error'));

CREATE FUNCTION audit_log_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_log is append-only (% refused)', TG_OP USING ERRCODE = 'insufficient_privilege';
END $$;
CREATE TRIGGER audit_log_no_update_delete BEFORE UPDATE OR DELETE ON audit_log
  FOR EACH ROW EXECUTE FUNCTION audit_log_append_only();

-- authors: jobs started by a route record the admin, jobs started by hooks stay NULL with source 'system'
ALTER TABLE job
  ADD COLUMN created_by integer REFERENCES app_user (user_id),
  ADD COLUMN source     text NOT NULL DEFAULT 'system' CHECK (source IN ('system', 'user'));
ALTER TABLE ml_experiment ADD COLUMN created_by integer REFERENCES app_user (user_id);
