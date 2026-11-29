"""STAGE-6: training enqueue (one at a time, authored), protected artefacts and confirmations, hook jobs without an author."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.protected import PROJECT_ROOT, ProtectedPathError, assert_deletable, is_protected
from app.main import create_app
from app.modules.eba_ml.infrastructure.artifacts import ArtifactStore


@pytest.fixture()
def client(db):
    return TestClient(create_app(schema=db.schema), raise_server_exceptions=False)


def admin_id(db):
    db.cur.execute("SELECT user_id FROM app_user WHERE username = 'admin'")
    return db.cur.fetchone()[0]


def add_model(db, name, status="validated", protected=False):
    db.cur.execute("""INSERT INTO ml_dataset(target,grid,feature_set,panel_hash,content_hash,manifest,row_count,status)
                      VALUES ('E2_or_E3','semiannual','robustness_v1',%s,%s,'{}',1,'ready') RETURNING dataset_id""", ("0" * 64, name.ljust(64, "x")))
    db.cur.execute("""INSERT INTO ml_experiment(dataset_id,config,seed,folds,budget,status) VALUES (%s,'{}',1,'[]',1,'completed') RETURNING experiment_id""",
                   (db.cur.fetchone()[0],))
    db.cur.execute("""INSERT INTO ml_model(experiment_id,name,target,grid,algorithm,hyperparameters,artifact_sha256,model_card,status,protected)
                      VALUES (%s,%s,'E2_or_E3','semiannual','LR','{}',%s,'{}',%s,%s) RETURNING model_id""",
                   (db.cur.fetchone()[0], name, "a" * 64, status, protected))
    return db.cur.fetchone()[0]


# ---- training --------------------------------------------------------------------------------------------------------
def test_training_enqueue_creates_one_authored_job_and_refuses_a_second(client, db):
    h = db.bearer("admin")
    first = client.post("/api/ml/experiments", headers=h, json={"target": "E2_or_E3", "grid": "semiannual"})
    assert first.status_code == 200, first.text
    body = first.json()
    db.cur.execute("SELECT created_by, status FROM ml_experiment WHERE experiment_id = %s", (body["experiment_id"],))
    assert db.cur.fetchone() == (admin_id(db), "queued")
    db.cur.execute("SELECT kind, created_by, source FROM job WHERE job_id = %s", (body["job_id"],))
    assert db.cur.fetchone() == ("build_ml_dataset", admin_id(db), "user")
    second = client.post("/api/ml/experiments", headers=h, json={"target": "E2_or_E3", "grid": "semiannual"})
    assert second.status_code == 409 and second.json()["type"] == "training-in-progress"
    db.cur.execute("SELECT count(*) FROM ml_experiment")
    assert db.cur.fetchone() == (1,)
    db.cur.execute("SELECT count(*) FROM ml_model WHERE status = 'champion'")
    assert db.cur.fetchone() == (0,)                                       # training never activates a model
    db.cur.execute("SELECT action, outcome, user_id FROM audit_log WHERE action = 'ml.train' ORDER BY audit_id")
    assert db.cur.fetchall() == [("ml.train", "success", admin_id(db)), ("ml.train", "error", admin_id(db))]


def test_a_cancelled_training_frees_the_slot(client, db):
    h = db.bearer("admin")
    exp = client.post("/api/ml/experiments", headers=h, json={"target": "E2_or_E3", "grid": "semiannual"}).json()["experiment_id"]
    assert client.post(f"/api/ml/experiments/{exp}/cancel", headers=h).status_code == 200
    assert client.post("/api/ml/experiments", headers=h, json={"target": "E2_or_E3", "grid": "semiannual"}).status_code == 200


def test_a_user_cannot_train(client, db):
    assert client.post("/api/ml/experiments", headers=db.bearer("user"), json={"target": "E2_or_E3", "grid": "semiannual"}).status_code == 403
    db.cur.execute("SELECT count(*) FROM ml_experiment")
    assert db.cur.fetchone() == (0,)


def test_jobs_started_by_hooks_have_no_author_and_source_system(db):
    from app.modules.eba_ml.application.hooks import queue_score_jobs
    add_model(db, "champ", "champion")
    queue_score_jobs(db.conn, None)
    db.cur.execute("SELECT kind, created_by, source FROM job")
    assert db.cur.fetchall() == [("score_panel", None, "system")]


def test_an_upload_records_the_admin_on_the_import_and_the_job(client, db):
    r = client.post("/api/imports", headers=db.bearer("admin"), files=[("files", ("tr_oth_x.csv", b"lei,country\nAAAAAAAAAAAAAAAAAAAA,DE\n", "text/csv"))])
    assert r.status_code == 201, r.text
    db.cur.execute("SELECT created_by FROM import_batch")
    assert db.cur.fetchone() == (admin_id(db),)
    db.cur.execute("SELECT created_by, source FROM job WHERE kind = 'stage'")
    assert db.cur.fetchone() == (admin_id(db), "user")
    db.cur.execute("SELECT action, outcome FROM audit_log WHERE action = 'import.upload'")
    assert db.cur.fetchall() == [("import.upload", "success")]


# ---- deletes: protection and confirmation ------------------------------------------------------------------------------
def test_protected_paths_are_never_deletable():
    for p in ("data/ml/reference", "data/ml/reference/models/anything", "data/ml/T7_final/model.joblib", "eba_data",
              "eba_data/2020/tr_oth.csv", "app/modules/eba_rules/config/profiles/eu_eba_v1.1.yaml"):
        assert is_protected(PROJECT_ROOT / p), p
        with pytest.raises(ProtectedPathError):
            assert_deletable(PROJECT_ROOT / p)
    assert not is_protected(PROJECT_ROOT / "data" / "ml" / "other_run") and not is_protected(PROJECT_ROOT / "storage_test")


def test_a_symlink_into_a_protected_folder_is_protected(tmp_path):
    link = tmp_path / "innocent"
    link.symlink_to(PROJECT_ROOT / "data" / "ml")
    assert is_protected(link / "reference")


def test_the_artifact_store_refuses_to_remove_a_protected_path(monkeypatch):
    store = ArtifactStore()
    monkeypatch.setattr(store, "_directory", lambda sha: PROJECT_ROOT / "data" / "ml" / "reference")
    with pytest.raises(ProtectedPathError):
        store.remove("a" * 64)
    assert (PROJECT_ROOT / "data" / "ml" / "reference").exists()


def test_protected_and_champion_models_cannot_be_deleted_or_archived(client, db):
    h = db.bearer("admin")
    protected, champion = add_model(db, "t3-protected", "validated", True), add_model(db, "the-champion", "champion", False)
    for model_id, name in ((protected, "t3-protected"), (champion, "the-champion")):
        r = client.request("DELETE", f"/api/ml/models/{model_id}", headers=h, json={"model_name": name})
        assert r.status_code in (403, 409), r.text
        assert client.post(f"/api/ml/models/{model_id}/archive", headers=h, params={"confirm": model_id}).status_code in (403, 409)
    db.cur.execute("SELECT count(*) FROM ml_model")
    assert db.cur.fetchone() == (2,)


def test_delete_needs_the_exact_name_and_archive_the_exact_id(client, db):
    h = db.bearer("admin")
    model = add_model(db, "scratch-model")
    assert client.request("DELETE", f"/api/ml/models/{model}", headers=h, json={"model_name": "scratch"}).status_code == 422
    assert client.post(f"/api/ml/models/{model}/archive", headers=h).status_code == 422                 # confirm missing
    assert client.post(f"/api/ml/models/{model}/archive", headers=h, params={"confirm": model + 1}).status_code == 422
    assert client.post(f"/api/ml/models/{model}/archive", headers=h, params={"confirm": model}).json()["status"] == "archived"
    db.cur.execute("SELECT action, outcome FROM audit_log WHERE action IN ('ml.archive_model','ml.delete_model') ORDER BY audit_id")
    assert db.cur.fetchall()[-1] == ("ml.archive_model", "success")


def test_drop_staging_needs_the_exact_import_id_and_is_audited(client, db):
    h = db.bearer("admin")
    db.cur.execute("INSERT INTO import_batch(status) VALUES ('uploaded') RETURNING import_id")
    imp = db.cur.fetchone()[0]
    assert client.delete(f"/api/imports/{imp}/staging", headers=h).status_code == 422
    assert client.delete(f"/api/imports/{imp}/staging", headers=h, params={"confirm": imp + 1}).status_code == 422
    r = client.delete(f"/api/imports/{imp}/staging", headers=h, params={"confirm": imp})
    assert r.status_code == 200 and r.json() == {"dropped": 0}
    db.cur.execute("SELECT entity_id, outcome FROM audit_log WHERE action = 'import.drop_staging'")
    assert db.cur.fetchall() == [(str(imp), "success")]
