"""STAGE-6 on eba_test: login, JWT validation by the middleware, refresh rotation, CSRF, roles, user management, audit."""
import json
import logging
from datetime import datetime, timedelta, timezone

import jwt
import psycopg2
import pytest
from app.main import create_app
from app.modules.auth.application import passwords, sessions, tokens
from app.modules.auth.application.config import jwt_secret
from fastapi.testclient import TestClient

TEST_PASSWORD = "correct-horse-battery-1"            # the password of the users db.login_as / db.bearer create

ADMIN = ("admin", "admin")
SID = "5c1f1d0e-3b6a-4a8e-9a53-0f5f2d3c9a11"


@pytest.fixture()
def client(db):
    return TestClient(create_app(schema=db.schema), raise_server_exceptions=False)


def make_user(db, username, role="user", active=True, password=TEST_PASSWORD):
    db.cur.execute("INSERT INTO app_user(username, password_hash, role, is_active) VALUES (%s, %s, %s, %s) RETURNING user_id",
                   (username, passwords.hash_password(password), role, active))
    return db.cur.fetchone()[0]


def bearer_of(session):
    return {"Authorization": f"Bearer {session.access.token}"}


def problem_type(response):
    return response.json()["type"]


def audit_rows(db, **where):
    sql = "SELECT user_id, request_id, action, entity, entity_id, detail, outcome FROM audit_log"
    if where:
        sql += " WHERE " + " AND ".join(f"{k} = %s" for k in where)
    db.cur.execute(sql + " ORDER BY audit_id", tuple(where.values()))
    return db.cur.fetchall()


# ---- login, cookies --------------------------------------------------------------------------------------------------
def test_cookie_login_sets_httponly_cookies_and_me_returns_the_db_role(client, db):
    db.login_as("admin")
    r = client.post("/api/auth/login", json={"username": "admin", "password": TEST_PASSWORD})
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin" and r.json()["csrf_token"]
    set_cookie = [v for k, v in r.headers.multi_items() if k == "set-cookie"]
    by_name = {c.split("=")[0]: c.lower() for c in set_cookie}
    assert set(by_name) == {"eba_access", "eba_refresh", "eba_csrf"}
    assert "httponly" in by_name["eba_access"] and "samesite=lax" in by_name["eba_access"] and "path=/api" not in by_name["eba_access"]
    assert "httponly" in by_name["eba_refresh"] and "path=/api/auth" in by_name["eba_refresh"]
    assert "httponly" not in by_name["eba_csrf"]                      # the SPA reads it and copies it into X-CSRF-Token
    assert r.headers["cache-control"] == "no-store"
    me = client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["username"] == "admin" and me.json()["role"] == "admin"
    assert "password" not in me.text and "argon2" not in me.text


def test_every_login_failure_gives_the_same_generic_answer(client, db):
    make_user(db, "wrongpw")
    make_user(db, "gone", active=False)
    make_user(db, "locked")
    db.cur.execute("UPDATE app_user SET locked_until = now() + interval '10 minutes' WHERE username = 'locked'")
    answers = set()
    for name, password in (("nobody", TEST_PASSWORD), ("wrongpw", "not-the-password-1"), ("gone", TEST_PASSWORD), ("locked", TEST_PASSWORD)):
        r = client.post("/api/auth/login", json={"username": name, "password": password})
        assert r.status_code == 401
        answers.add((r.json()["type"], r.json()["title"], r.json()["detail"]))
    assert answers == {("invalid-credentials", "Invalid username or password", None)}
    reasons = {row[5]["reason"] for row in audit_rows(db, action="login")}
    assert reasons == {"unknown_user", "bad_password", "disabled", "locked"}


def test_five_failures_lock_the_account_for_fifteen_minutes(client, db):
    make_user(db, "bob")
    for _ in range(5):
        assert client.post("/api/auth/login", json={"username": "bob", "password": "wrong-password-1"}).status_code == 401
    db.cur.execute("SELECT locked_until > now() + interval '14 minutes', failed_logins FROM app_user WHERE username = 'bob'")
    assert db.cur.fetchone() == (True, 0)
    assert client.post("/api/auth/login", json={"username": "bob", "password": TEST_PASSWORD}).status_code == 401      # locked: even the right password
    db.cur.execute("UPDATE app_user SET locked_until = now() - interval '1 second' WHERE username = 'bob'")
    assert client.post("/api/auth/login", json={"username": "bob", "password": TEST_PASSWORD}).status_code == 200


# ---- JWT through the middleware -------------------------------------------------------------------------------------
def claims_for(user_id, ver=0, role="user", **over):
    now = datetime.now(timezone.utc)
    base = {"sub": str(user_id), "role": role, "ver": ver, "jti": "x", "iat": now, "exp": now + timedelta(minutes=5), "iss": "eba-analyst",
            "aud": "eba-analyst-api", "typ": "access", "sid": SID}
    return {**base, **over}


@pytest.mark.parametrize("name,make", [
    ("bad signature", lambda c: jwt.encode(c, b"another-secret-of-at-least-32-bytes-long!!", algorithm="HS256")),
    ("alg HS384", lambda c: jwt.encode(c, jwt_secret(), algorithm="HS384")),
    ("wrong issuer", lambda c: jwt.encode({**c, "iss": "evil"}, jwt_secret(), algorithm="HS256")),
    ("wrong audience", lambda c: jwt.encode({**c, "aud": "other"}, jwt_secret(), algorithm="HS256")),
    ("refresh as access", lambda c: jwt.encode({**c, "typ": "refresh"}, jwt_secret(), algorithm="HS256")),
    ("garbage", lambda c: "not.a.jwt"),
])
def test_invalid_tokens_are_401_token_invalid(client, db, name, make):
    uid = make_user(db, "carol")
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {make(claims_for(uid))}"})
    assert r.status_code == 401 and problem_type(r) == "token-invalid" and r.headers["www-authenticate"] == "Bearer"


def test_alg_none_is_rejected(client, db):
    import base64
    uid = make_user(db, "carol")
    def enc(d):
        return base64.urlsafe_b64encode(json.dumps(d, default=lambda o: int(o.timestamp())).encode()).rstrip(b"=").decode()
    token = f"{enc({'alg': 'none', 'typ': 'JWT'})}.{enc(claims_for(uid))}."
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_an_expired_access_token_has_its_own_code(client, db):
    uid = make_user(db, "carol")
    expired = jwt.encode(claims_for(uid, exp=datetime.now(timezone.utc) - timedelta(seconds=5)), jwt_secret(), algorithm="HS256")
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and problem_type(r) == "token-expired"


def test_no_token_is_401_unauthorized_on_every_path_including_unknown_ones(client):
    for path in ("/api/public/banks", "/api/ml/models", "/api/does-not-exist", "/api/meta", "/api/health/details"):
        r = client.get(path)
        assert r.status_code == 401 and problem_type(r) == "unauthorized", path


def test_token_version_bump_invalidates_old_tokens(client, db):
    db.login_as("user")
    s = sessions.login(db.schema, "analyst", TEST_PASSWORD)
    assert client.get("/api/auth/me", headers=bearer_of(s)).status_code == 200
    db.cur.execute("UPDATE app_user SET token_version = token_version + 1 WHERE username = 'analyst'")
    r = client.get("/api/auth/me", headers=bearer_of(s))
    assert r.status_code == 401 and problem_type(r) == "token-revoked"


def test_a_disabled_user_is_rejected_even_with_a_valid_token(client, db):
    db.login_as("user")
    s = sessions.login(db.schema, "analyst", TEST_PASSWORD)
    db.cur.execute("UPDATE app_user SET is_active = false WHERE username = 'analyst'")
    r = client.get("/api/public/banks", headers=bearer_of(s))
    assert r.status_code == 401 and problem_type(r) == "token-revoked"


def test_the_role_comes_from_the_database_not_from_the_token(client, db):
    s = db.login_as("admin")
    assert jwt.decode(s.access.token, options={"verify_signature": False})["role"] == "admin"
    assert client.get("/api/admin/users", headers=bearer_of(s)).status_code == 200
    db.cur.execute("UPDATE app_user SET role = 'user' WHERE username = 'admin'")          # demoted; token_version untouched
    assert client.get("/api/admin/users", headers=bearer_of(s)).status_code == 403
    assert client.get("/api/auth/me", headers=bearer_of(s)).json()["role"] == "user"


# ---- refresh and logout --------------------------------------------------------------------------------------------
def api_login(client, username="analyst"):
    return client.post("/api/auth/token", json={"username": username, "password": TEST_PASSWORD}).json()


def refresh_cookie(client):
    values = [c.value for c in client.cookies.jar if c.name == "eba_refresh"]
    assert len(values) == 1
    return values[0]


def cookie_login(client, username):
    """Browser login; returns (csrf token, the raw refresh cookie)."""
    r = client.post("/api/auth/login", json={"username": username, "password": TEST_PASSWORD})
    assert r.status_code == 200
    return r.json()["csrf_token"], refresh_cookie(client)


def use_refresh_cookie(client, raw, csrf):
    for c in [c for c in client.cookies.jar if c.name == "eba_refresh"]:
        client.cookies.jar.clear(c.domain, c.path, c.name)
    client.cookies.set("eba_refresh", raw, domain="testserver.local", path="/api/auth")
    return client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf})


def test_token_answer_has_the_access_token_only(client, db):
    make_user(db, "dave")
    r = client.post("/api/auth/token", json={"username": "dave", "password": TEST_PASSWORD})
    body = r.json()
    assert r.status_code == 200 and body["token_type"] == "Bearer" and body["access_token"] and body["user"]["role"] == "user"
    assert "refresh_token" not in body and "eba_refresh" not in r.headers.get("set-cookie", "") and not r.cookies
    assert client.post("/api/auth/token/refresh", json={"refresh_token": "x"}).status_code in (401, 404)   # no such route now
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})      # Bearer: no CSRF needed
    assert me.status_code == 200
    assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {body['access_token']}"}).status_code == 200


def test_refresh_rotates_and_reuse_revokes_the_whole_chain(client, db):
    make_user(db, "dave")
    csrf, first = cookie_login(client, "dave")
    assert use_refresh_cookie(client, first, csrf).status_code == 200
    second = refresh_cookie(client)
    assert second != first
    assert client.get("/api/auth/me").status_code == 200
    reuse = use_refresh_cookie(client, first, csrf)                                  # the first refresh token again: reuse
    assert reuse.status_code == 401 and problem_type(reuse) == "token-revoked"
    assert use_refresh_cookie(client, second, csrf).status_code == 401              # the chain is dead ...
    assert client.get("/api/auth/me").status_code == 401                            # ... and so is the live access token
    db.cur.execute("SELECT count(*) FROM refresh_token WHERE revoked_at IS NULL")
    assert db.cur.fetchone() == (0,)
    assert any(r[2] == "refresh_reuse" and r[6] == "denied" for r in audit_rows(db))


def test_only_the_hash_of_a_refresh_token_is_stored(client, db):
    make_user(db, "dave")
    _, raw = cookie_login(client, "dave")
    db.cur.execute("SELECT token_hash FROM refresh_token")
    stored = [r[0] for r in db.cur.fetchall()]
    assert stored == [tokens.hash_token(raw)] and raw not in stored


def test_logout_revokes_the_session_at_once(client, db):
    make_user(db, "dave")
    pair = api_login(client, "dave")
    headers = {"Authorization": f"Bearer {pair['access_token']}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401           # the access token still has time left, the session is gone


def test_cookie_refresh_and_logout_need_the_csrf_token(client, db):
    db.login_as("admin")
    csrf = client.post("/api/auth/login", json={"username": "admin", "password": TEST_PASSWORD}).json()["csrf_token"]
    assert client.post("/api/auth/refresh").status_code == 403
    r = client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200 and r.json()["csrf_token"] == csrf
    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert client.get("/api/auth/me").status_code == 401


# ---- middleware: public paths, health, docs --------------------------------------------------------------------------
def test_health_is_public_with_status_only_and_details_need_a_login(client, db):
    r = client.get("/api/health")
    assert r.status_code == 200 and set(r.json()) == {"status"}
    assert client.get("/api/health/details").status_code == 401
    assert "database" in client.get("/api/health/details", headers=db.bearer("admin")).json()


def test_the_built_ui_is_public(db, tmp_path):
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<html>app</html>")
    c = TestClient(create_app(schema=db.schema, ui_dir=str(ui)))
    assert c.get("/").status_code == 200 and c.get("/some/client/route").status_code == 200
    assert c.get("/api/public/banks").status_code == 401


def test_docs_are_off_by_default_and_need_a_user_when_enabled(db, monkeypatch):
    monkeypatch.delenv("EBA_ENV", raising=False)
    monkeypatch.delenv("EBA_ENABLE_DOCS", raising=False)
    c = TestClient(create_app(schema=db.schema))
    assert c.get("/openapi.json").status_code == 401 and c.get("/docs").status_code == 401
    assert c.get("/openapi.json", headers=db.bearer("user")).status_code == 404          # switched off
    monkeypatch.setenv("EBA_ENABLE_DOCS", "1")
    c = TestClient(create_app(schema=db.schema))
    assert c.get("/openapi.json").status_code == 401 and c.get("/docs").status_code == 401
    assert c.get("/openapi.json", headers=db.bearer("user")).status_code == 200


@pytest.mark.parametrize("enable,env", [("1", "production"), ("1", "staging"), ("1", ""), ("", "development"), ("0", "development")])
def test_docs_stay_behind_a_login_outside_development(db, monkeypatch, enable, env):
    monkeypatch.setenv("EBA_ENABLE_DOCS", enable)
    monkeypatch.setenv("EBA_ENV", env)
    c = TestClient(create_app(schema=db.schema))
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 401


def test_docs_pages_need_no_login_in_development_but_the_api_does(db, monkeypatch):
    monkeypatch.setenv("EBA_ENABLE_DOCS", "1")
    monkeypatch.setenv("EBA_ENV", "development")
    c = TestClient(create_app(schema=db.schema))
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 200
    assert c.get("/api/public/banks").status_code == 401 and c.get("/api/meta").status_code == 401   # the calls still need the token


def test_openapi_declares_the_bearer_scheme_on_every_non_public_operation(db, monkeypatch):
    from app.modules.auth.presentation.middleware import PUBLIC

    monkeypatch.setenv("EBA_ENABLE_DOCS", "1")
    schema = TestClient(create_app(schema=db.schema), headers=db.bearer("user")).get("/openapi.json").json()
    assert schema["components"]["securitySchemes"]["HTTPBearer"] == {
        "type": "http", "scheme": "bearer", "bearerFormat": "JWT", "description": schema["components"]["securitySchemes"]["HTTPBearer"]["description"]}
    checked = 0
    for path, methods in schema["paths"].items():
        for method, op in methods.items():
            public = (method.upper(), path) in PUBLIC
            assert (op.get("security") is None) is public, (method, path)
            assert public or op["security"] == [{"HTTPBearer": []}]
            checked += 1
    assert checked > 40


# ---- CSRF ------------------------------------------------------------------------------------------------------------
def test_cookie_requests_that_change_state_need_the_csrf_token(client, db):
    db.login_as("admin")
    csrf = client.post("/api/auth/login", json={"username": "admin", "password": TEST_PASSWORD}).json()["csrf_token"]
    body = {"username": "erin.example", "password": "a-long-enough-pass", "role": "user"}
    assert client.get("/api/admin/users").status_code == 200                                 # safe methods are exempt
    r = client.post("/api/admin/users", json=body)
    assert r.status_code == 403 and problem_type(r) == "csrf-failed"
    assert client.post("/api/admin/users", json=body, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.post("/api/admin/users", json=body, headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/admin/users", json=body, headers={"X-CSRF-Token": csrf}).status_code == 201


def test_bearer_requests_do_not_need_csrf(client, db):
    r = client.post("/api/admin/users", json={"username": "frank.example", "password": "a-long-enough-pass"}, headers=db.bearer("admin"))
    assert r.status_code == 201


# ---- role matrix -----------------------------------------------------------------------------------------------------
ADMIN_REQUESTS = [
    ("POST", "/api/ml/datasets", {"json": {"target": "E2_or_E3", "grid": "nope"}}),
    ("POST", "/api/ml/experiments", {"json": {"target": "E2_or_E3", "grid": "nope"}}),
    ("POST", "/api/ml/experiments/999/cancel", {}),
    ("POST", "/api/ml/models/999/champion", {}),
    ("POST", "/api/ml/models/999/archive", {"params": {"confirm": 999}}),
    ("DELETE", "/api/ml/models/999", {"json": {"model_name": "x"}}),
    ("POST", "/api/imports/999/load", {}),
    ("POST", "/api/imports/999/validation", {}),
    ("DELETE", "/api/imports/999/staging", {"params": {"confirm": 999}}),
    ("POST", "/api/imports", {"files": [("files", ("a.csv", b"x", "text/csv"))]}),
    ("GET", "/api/admin/users", {}),
    ("POST", "/api/admin/users", {"json": {"username": "zed.example", "password": "a-long-enough-pass"}}),
    ("PATCH", "/api/admin/users/999", {"json": {"role": "user"}}),
    ("POST", "/api/admin/users/999/password", {"json": {"new_password": "a-long-enough-pass"}}),
    ("GET", "/api/admin/audit", {}),
]


@pytest.mark.parametrize("method,path,kw", ADMIN_REQUESTS, ids=[f"{m} {p}" for m, p, _ in ADMIN_REQUESTS])
def test_a_user_gets_403_on_every_admin_route_and_an_admin_passes(client, db, method, path, kw):
    user, admin = db.bearer("user"), db.bearer("admin")
    r = client.request(method, path, headers=user, **kw)
    assert r.status_code == 403 and problem_type(r) == "forbidden"
    assert any(row[2] == "access" and row[6] == "denied" and row[0] is not None for row in audit_rows(db))
    r = client.request(method, path, headers=admin, **kw)
    assert r.status_code not in (401, 403), (r.status_code, r.text[:200])


def test_any_logged_in_user_can_read_and_compare(client, db):
    h = db.bearer("user")
    for path in ("/api/public/banks", "/api/ml/models", "/api/ml/options", "/api/imports", "/api/meta", "/api/auth/me"):
        assert client.get(path, headers=h).status_code == 200, path
    assert client.post("/api/ml/models/compare", json={"model_ids": [1]}, headers=h).status_code == 422       # allowed, the input is invalid


# ---- user management -------------------------------------------------------------------------------------------------
def test_user_management_flow_and_no_hash_in_any_answer(client, db):
    h = db.bearer("admin")
    created = client.post("/api/admin/users", headers=h, json={"username": "Grace.H", "password": "a-long-enough-pass", "role": "user"})
    assert created.status_code == 201 and created.json()["role"] == "user" and "password" not in created.text and "argon2" not in created.text
    uid = created.json()["user_id"]
    assert client.post("/api/admin/users", headers=h, json={"username": "grace.h", "password": "a-long-enough-pass"}).status_code == 409
    weak = client.post("/api/admin/users", headers=h, json={"username": "henry.x", "password": "short"})
    assert weak.status_code == 422 and problem_type(weak) == "weak-password"
    assert client.post("/api/admin/users", headers=h, json={"username": "ab", "password": "a-long-enough-pass"}).status_code == 422
    assert client.post("/api/admin/users", headers=h, json={"username": "ivy.x", "password": "a-long-enough-pass", "role": "root"}).status_code == 422
    # her session dies when her role changes, and when her password is reset
    pair = client.post("/api/auth/token", json={"username": "Grace.H", "password": "a-long-enough-pass"}).json()
    gh = {"Authorization": f"Bearer {pair['access_token']}"}
    assert client.get("/api/auth/me", headers=gh).status_code == 200
    assert client.patch(f"/api/admin/users/{uid}", headers=h, json={"role": "admin"}).json()["role"] == "admin"
    assert client.get("/api/auth/me", headers=gh).status_code == 401
    pair = client.post("/api/auth/token", json={"username": "Grace.H", "password": "a-long-enough-pass"}).json()
    assert client.post(f"/api/admin/users/{uid}/password", headers=h, json={"new_password": "another-long-pass-9"}).status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {pair['access_token']}"}).status_code == 401
    assert client.post("/api/auth/token", json={"username": "Grace.H", "password": "a-long-enough-pass"}).status_code == 401
    assert client.post("/api/auth/token", json={"username": "Grace.H", "password": "another-long-pass-9"}).status_code == 200
    assert "password_hash" not in client.get("/api/admin/users", headers=h).text


def test_the_last_active_admin_cannot_be_demoted_or_disabled(client, db):
    h = db.bearer("admin")
    db.cur.execute("SELECT user_id FROM app_user WHERE username = 'admin'")
    me = db.cur.fetchone()[0]
    for change in ({"role": "user"}, {"is_active": False}):
        r = client.patch(f"/api/admin/users/{me}", headers=h, json=change)
        assert r.status_code == 409 and problem_type(r) == "last-admin"
    db.cur.execute("SELECT role, is_active FROM app_user WHERE user_id = %s", (me,))
    assert db.cur.fetchone() == ("admin", True)
    assert any(r[2] == "user.update" and r[6] == "denied" and r[5] == {"refused": "last_admin"} for r in audit_rows(db))
    second = client.post("/api/admin/users", headers=h, json={"username": "second.admin", "password": "a-long-enough-pass", "role": "admin"}).json()["user_id"]
    assert client.patch(f"/api/admin/users/{me}", headers=h, json={"role": "user"}).status_code == 200      # now there is another admin
    h2 = {"Authorization": f"Bearer {client.post('/api/auth/token', json={'username': 'second.admin', 'password': 'a-long-enough-pass'}).json()['access_token']}"}
    assert client.patch(f"/api/admin/users/{second}", headers=h2, json={"is_active": False}).status_code == 409


# ---- audit -----------------------------------------------------------------------------------------------------------
def test_admin_actions_are_audited_with_user_request_and_outcome(client, db):
    h = db.bearer("admin")
    db.cur.execute("SELECT user_id FROM app_user WHERE username = 'admin'")
    admin_id = db.cur.fetchone()[0]
    r = client.request("DELETE", "/api/ml/models/999", headers=h, json={"model_name": "x"})
    rid = r.headers["x-request-id"]
    rows = [x for x in audit_rows(db, action="ml.delete_model")]
    assert rows == [(admin_id, rid, "ml.delete_model", "ml_model", "999", {"error": "not-found"}, "error")]
    r = client.post("/api/ml/models/999/champion", headers=h)
    assert audit_rows(db, action="ml.promote_model")[0][:2] == (admin_id, r.headers["x-request-id"])


def test_audit_log_is_append_only(db):
    """Three layers (SEC-02): the application role has no UPDATE/DELETE/TRUNCATE privilege; for the owner the row triggers refuse UPDATE and
    DELETE; the statement trigger of migration 017 refuses TRUNCATE unless the owner session sets eba.allow_audit_truncate."""
    db.cur.execute("INSERT INTO audit_log(action) VALUES ('probe')")
    for statement in ("UPDATE audit_log SET action = 'changed'", "DELETE FROM audit_log", "TRUNCATE audit_log"):
        with pytest.raises(psycopg2.Error, match="permission denied|append-only"):          # privilege (role mode) or trigger (single-role mode)
            db.cur.execute(statement)
    db.admin.execute("RESET eba.allow_audit_truncate")                                   # an owner session without the switch
    for statement in ("UPDATE audit_log SET action = 'changed'", "DELETE FROM audit_log", "TRUNCATE audit_log"):
        with pytest.raises(psycopg2.Error, match="append-only"):
            db.admin.execute(statement)
    db.admin.execute("SET eba.allow_audit_truncate = 'on'")
    db.admin.execute("TRUNCATE audit_log")                                               # the one explicit way (test cleanup)
    db.admin.execute("INSERT INTO app_user(username, password_hash, role) VALUES ('admin', 'x', 'admin') ON CONFLICT DO NOTHING")


# ---- request id and log context --------------------------------------------------------------------------------------
def test_request_id_header_and_user_id_in_the_log_line(client, db):
    from app.core.logging import LOG_FORMAT, ContextFilter
    h = db.bearer("user")
    lines = []

    class Capture(logging.Handler):
        def emit(self, record):
            lines.append(self.format(record))

    handler = Capture()
    handler.addFilter(ContextFilter())
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        r = client.get("/api/auth/me", headers={**h, "X-Request-ID": "abc-123"})
        anonymous = client.get("/api/public/banks")
    finally:
        root.removeHandler(handler)
    assert r.headers["x-request-id"] == "abc-123" and anonymous.headers["x-request-id"] != "abc-123"
    db.cur.execute("SELECT user_id FROM app_user WHERE username = 'analyst'")
    uid = db.cur.fetchone()[0]
    assert any(f"user_id={uid} request started GET /api/auth/me request_id=abc-123" in l or "request started GET /api/auth/me request_id=abc-123" in l for l in lines)  # noqa: E741
    assert any(f"user_id={uid} request completed GET /api/auth/me status=200" in l and "request_id=abc-123" in l for l in lines)  # noqa: E741
    assert any("request completed GET /api/public/banks status=401" in l and "user_id=-" in l for l in lines)  # noqa: E741


# ---- bootstrap -------------------------------------------------------------------------------------------------------
def test_create_admin_bootstrap_audited_without_user(db, monkeypatch, capsys):
    import app.__main__ as cli
    answers = iter(["a-very-long-admin-pass", "a-very-long-admin-pass"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert cli.create_admin("first.admin") == 0
    out = capsys.readouterr()
    assert "first.admin" in out.out and "a-very-long-admin-pass" not in out.out + out.err
    db.cur.execute("SELECT role, is_active, token_version FROM app_user WHERE username = 'first.admin'")
    assert db.cur.fetchone() == ("admin", True, 0)
    row = audit_rows(db, action="user.create")[0]
    assert row[0] is None and row[5]["bootstrap"] is True and row[6] == "success"
    assert sessions.login(db.schema, "first.admin", "a-very-long-admin-pass").user["role"] == "admin"


def test_create_admin_refuses_a_weak_or_mismatching_password(db, monkeypatch, capsys):
    import app.__main__ as cli
    answers = iter(["short", "short"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert cli.create_admin("weak.admin") == 1
    answers = iter(["a-very-long-admin-pass", "different-long-password"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert cli.create_admin("weak.admin") == 1
    db.cur.execute("SELECT count(*) FROM app_user WHERE username = 'weak.admin'")
    assert db.cur.fetchone() == (0,)


def test_no_user_exists_after_the_migration(db):
    """016 creates no default user: only the 'admin' row that the db fixture inserts for the tests exists."""
    db.cur.execute("SELECT username FROM app_user")
    assert [r[0] for r in db.cur.fetchall()] == ["admin"]
