import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pivonauta.auth import settings, verify
from pivonauta.main import app

def test_health_and_auth_boundary():
    client = TestClient(app)
    assert client.get("/api/v1/health/live").status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

def test_auth_requires_configuration(monkeypatch):
    monkeypatch.delenv("AUTH0_DOMAIN", raising=False)
    monkeypatch.delenv("AUTH0_AUDIENCE", raising=False)
    with pytest.raises(RuntimeError):
        settings()

def test_reject_hmac_token_before_jwks(monkeypatch):
    monkeypatch.setenv("AUTH0_DOMAIN", "tenant.example.com")
    monkeypatch.setenv("AUTH0_AUDIENCE", "https://api.example.com")
    token = jwt.encode({"sub":"auth0|alice"}, "secret", algorithm="HS256")
    with pytest.raises(HTTPException) as ex:
        verify(token)
    assert ex.value.status_code == 401
