"""Verify Supabase identities; local cookies are never accepted in account mode."""
import hashlib
import time
import uuid
from functools import lru_cache

import jwt
from fastapi import HTTPException, Request

from .config import settings
from .db import connect

COOKIE = "intelliarchive_workspace"


@lru_cache(maxsize=4)
def jwks_client(project_url):
    return jwt.PyJWKClient(f"{project_url}/auth/v1/.well-known/jwks.json", cache_jwk_set=True, lifespan=600, timeout=10)


def verify_token(token):
    try:
        key = jwks_client(settings.supabase_url).get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["ES256", "RS256"],
                            audience="authenticated", issuer=f"{settings.supabase_url}/auth/v1",
                            options={"require": ["sub", "exp", "iat", "aud", "iss"]})
        if claims.get("role") != "authenticated" or claims.get("is_anonymous") is True:
            raise ValueError("A signed-in account is required.")
        return uuid.UUID(claims["sub"]).hex
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "The sign-in verification service is unavailable. Try again shortly.") from None
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise HTTPException(401, "Your session is invalid or expired. Sign in again.", headers={"WWW-Authenticate": "Bearer"}) from None


def owner(request: Request) -> str:
    if settings.auth_mode == "supabase":
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(401, "Sign in to open your workspace.", headers={"WWW-Authenticate": "Bearer"})
        return verify_token(token.strip())
    token = request.cookies.get(COOKIE, "")
    with connect() as db:
        workspace = db.execute("SELECT id FROM workspaces WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
    if not workspace:
        raise HTTPException(401, "Open the workspace to begin a new local session.")
    return workspace["id"]


def ensure_account(owner_id):
    with connect(owner_id) as db:
        # The verified UUID supplies the stable workspace identity across devices.
        inserted = db.execute("INSERT INTO workspaces (id,token_hash,created_at) VALUES (?,?,?) ON CONFLICT(id) DO NOTHING",
                              (owner_id, f"account:{owner_id}", time.time()))
        if inserted.rowcount:
            db.execute("INSERT INTO subjects VALUES (?,?,?)", (uuid.uuid4().hex, owner_id, "General"))
