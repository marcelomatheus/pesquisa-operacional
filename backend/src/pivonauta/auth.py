"""Auth0 RS256 JWT authentication for the Pivônauta API."""
from __future__ import annotations
import os
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

bearer = HTTPBearer(auto_error=False)

@dataclass(frozen=True)
class Principal:
    issuer: str
    sub: str

def settings() -> tuple[str, str]:
    domain = os.getenv("AUTH0_DOMAIN", "").strip()
    audience = os.getenv("AUTH0_AUDIENCE", "").strip()
    if not domain or not audience or "://" in domain or "/" in domain or ":" in domain:
        raise RuntimeError("AUTH0_DOMAIN (hostname) and AUTH0_AUDIENCE must be configured")
    return f"https://{domain}/", audience

@lru_cache(maxsize=8)
def keys(issuer: str) -> PyJWKClient:
    return PyJWKClient(issuer + ".well-known/jwks.json", cache_jwk_set=True, lifespan=300, timeout=3)

def verify(token: str) -> Principal:
    try:
        issuer, audience = settings()
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
            raise jwt.InvalidTokenError("Unsupported algorithm")
        signing_key = keys(issuer).get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token, signing_key, algorithms=["RS256"], issuer=issuer, audience=audience,
            options={"require": ["sub", "exp", "iat", "iss", "aud"]}, leeway=30,
        )
        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub or len(sub) > 255:
            raise jwt.InvalidTokenError("Missing subject")
        return Principal(issuer=issuer, sub=sub)
    except (jwt.PyJWTError, RuntimeError, ValueError, OSError, TimeoutError) as exc:
        raise HTTPException(401, "Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"}) from exc

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Principal:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    return verify(credentials.credentials)
