"""Run against an ephemeral PostgreSQL container in CI."""
import os

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pivonauta.database import ModelRecord, UserRecord, engine, new_uuid

@pytest.mark.skipif(not os.getenv("PIVONAUTA_TEST_POSTGRES_URL"), reason="PostgreSQL CI service not configured")
def test_postgres_jsonb_and_user_isolation():
    url = os.environ["PIVONAUTA_TEST_POSTGRES_URL"]
    os.environ["DATABASE_URL"] = url
    engine.cache_clear()
    try:
        with Session(engine()) as db:
            alice = UserRecord(id=new_uuid(), issuer="https://ci.example/", subject="alice", name="Alice")
            bob = UserRecord(id=new_uuid(), issuer="https://ci.example/", subject="bob", name="Bob")
            db.add_all([alice, bob])
            db.flush()
            record = ModelRecord(owner_id=alice.id, name="CI", sense="max", payload={
                "schema_version": 1, "variables": [{"id": "x1"}], "objective": [1.0],
            })
            db.add(record)
            db.commit()
            assert db.scalar(select(ModelRecord).where(ModelRecord.owner_id == bob.id)) is None
            loaded = db.scalar(select(ModelRecord).where(ModelRecord.owner_id == alice.id))
            assert loaded.payload["variables"][0]["id"] == "x1"
            db.delete(loaded)
            db.delete(alice)
            db.delete(bob)
            db.commit()
    finally:
        engine.cache_clear()
