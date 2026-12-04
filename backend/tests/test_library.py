"""Authorization and persistence integration tests with real SQLAlchemy transactions."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from pivonauta.auth import Principal, current_user
from pivonauta.database import Base, UserRecord, db_session
from pivonauta.main import app

MODEL = {
    "schema_version": 1, "id": "model-test", "name": "Wyndor", "sense": "max",
    "objective": [3, 5],
    "variables": [
        {"id": "x1", "domain": "continuous", "lower_bound": 0, "upper_bound": None},
        {"id": "x2", "domain": "continuous", "lower_bound": 0, "upper_bound": None},
    ],
    "constraints": [
        {"id": "r1", "operator": "le", "coefficients": [1, 0], "rhs": 4},
        {"id": "r2", "operator": "le", "coefficients": [0, 2], "rhs": 12},
    ],
}

@pytest.fixture
def env():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            UserRecord(id="alice", issuer="https://auth.example/", subject="auth0|alice",
                       name="Alice", email="alice@example.com"),
            UserRecord(id="bob", issuer="https://auth.example/", subject="auth0|bob",
                       name="Bob", email="bob@example.com"),
        ])
        db.commit()
    def override_db():
        with Session(engine) as session:
            yield session
    app.dependency_overrides[db_session] = override_db
    def switch(sub):
        app.dependency_overrides[current_user] = lambda: Principal("https://auth.example/", "auth0|" + sub)
    client = TestClient(app)
    yield client, switch
    app.dependency_overrides.clear()
    engine.dispose()

def test_owner_share_edit_revocation_and_stale_revision(env):
    client, switch = env
    switch("alice")
    created = client.post("/api/v1/library/models", json={"model": MODEL})
    assert created.status_code == 201, created.text
    id = created.json()["id"]
    assert len(client.get("/api/v1/library/models").json()["items"]) == 1

    switch("bob")
    assert client.get(f"/api/v1/library/models/{id}").status_code == 404
    assert client.get("/api/v1/library/models").json()["items"] == []

    switch("alice")
    shared = client.post(f"/api/v1/library/models/{id}/shares", json={
        "email": "Bob@Example.Com", "permission": "view"})
    assert shared.status_code == 201, shared.text

    switch("bob")
    assert client.get(f"/api/v1/library/models/{id}").json()["permission"] == "view"
    assert client.put(f"/api/v1/library/models/{id}", headers={"If-Match": '"1"'},
                      json={"model": MODEL}).status_code == 403
    assert client.delete(f"/api/v1/library/models/{id}").status_code == 403

    switch("alice")
    assert client.patch(f"/api/v1/library/models/{id}/shares/bob",
                        json={"permission": "edit"}).status_code == 200
    switch("bob")
    changed = {**MODEL, "name": "Wyndor corrigido"}
    updated = client.put(f"/api/v1/library/models/{id}", json={"model": changed},
                         headers={"If-Match": '"1"'})
    assert updated.status_code == 200, updated.text
    assert updated.json()["revision"] == 2
    assert client.put(f"/api/v1/library/models/{id}", json={"model": MODEL},
                      headers={"If-Match": '"1"'}).status_code == 412

    switch("alice")
    assert client.delete(f"/api/v1/library/models/{id}/shares/bob").status_code == 204
    switch("bob")
    assert client.get(f"/api/v1/library/models/{id}").status_code == 404

def test_import_idempotency_and_deletion(env):
    client, switch = env
    switch("alice")
    a = client.post("/api/v1/library/models", json={"model": MODEL, "source_id": "local:model-test"})
    b = client.post("/api/v1/library/models", json={"model": MODEL, "source_id": "local:model-test"})
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] == b.json()["id"]
    id = a.json()["id"]
    assert client.delete(f"/api/v1/library/models/{id}").status_code == 204
    assert client.get(f"/api/v1/library/models/{id}").status_code == 404
    assert client.post("/api/v1/library/models", json={
        "model": MODEL, "source_id": "local:model-test"}).status_code == 409

def test_reject_invalid_model(env):
    client, switch = env
    switch("alice")
    invalid = {**MODEL, "objective": [3]}
    assert client.post("/api/v1/library/models", json={"model": invalid}).status_code == 422
