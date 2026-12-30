"""Account removal for authenticated Supabase workspaces."""
import sqlite3
import uuid
from contextlib import closing

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, SecretStr

from . import auth, storage
from .config import key_kind, settings
from .db import connect

router = APIRouter()


class Confirmation(BaseModel):
    password_session: SecretStr


def admin(method, owner_id):
    try:
        identity = str(uuid.UUID(hex=owner_id))
        result = httpx.request(method, f"{settings.supabase_url}/auth/v1/admin/users/{identity}",
                               headers=storage.headers(), timeout=15)
        result.raise_for_status()
        if method == "GET" and result.json()["id"] != identity:
            raise ValueError()
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        message = ("Could not verify deletion access. No changes were made." if method == "GET" else
                   "Workspace data was removed. Account removal could not be confirmed. Sign in again to retry.")
        raise HTTPException(503, message) from None


def purge(owner_id, *, remove_identity=True):
    # Commit the cleanup list with the rows it replaces. If storage is down the
    # worker can still retry, and the user can repeat the final account step.
    with connect(owner_id) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""INSERT INTO file_cleanup(owner, document_id, retry_at)
                      SELECT owner,id,0 FROM documents WHERE owner=?
                      ON CONFLICT(owner,document_id) DO UPDATE SET retry_at=0""", (owner_id,))
        for table in ("conversations", "documents", "subjects", "provider_credentials", "demo_usage", "rate_events"):
            db.execute(f"DELETE FROM {table} WHERE owner=?", (owner_id,))
        ids = [r["document_id"] for r in db.execute("SELECT document_id FROM file_cleanup WHERE owner=?", (owner_id,))]
    try:
        if ids and settings.storage_backend == "supabase":
            storage.request("DELETE", f"object/{settings.storage_bucket}",
                            json={"prefixes": [storage.object_key(owner_id, doc) for doc in ids]})
        else:
            for doc in ids:
                storage.delete(owner_id, doc)
        path = settings.data_dir / "performance.db"
        if path.exists():
            with closing(sqlite3.connect(path)) as history, history:
                history.execute("DELETE FROM samples WHERE owner=?", (owner_id,))
    except (storage.StorageError, OSError, sqlite3.Error):
        raise HTTPException(503, "Workspace records removed. Cleanup is incomplete. Retry account deletion.") from None
    with connect(owner_id) as db:
        db.execute("BEGIN IMMEDIATE")
        for doc in ids:
            db.execute("DELETE FROM file_cleanup WHERE owner=? AND document_id=?", (owner_id, doc))
        db.execute("DELETE FROM workspaces WHERE id=?", (owner_id,))
        if remove_identity:
            admin("DELETE", owner_id)


@router.delete("/api/account", status_code=204)
def remove_account(request: Request, body: Confirmation):
    if settings.auth_mode != "supabase" or key_kind(settings.supabase_storage_key) != "secret":
        raise HTTPException(403, "Account deletion is unavailable in this configuration.")
    owner_id = auth.owner(request)
    proof = body.password_session.get_secret_value()
    if auth.verify_token(proof, fresh_password=True) != owner_id:
        raise HTTPException(403, "Confirm the password for the signed-in account.")
    auth.confirm_identity(owner_id, f"Bearer {proof}")
    admin("GET", owner_id)
    purge(owner_id)
    return Response(status_code=204)
