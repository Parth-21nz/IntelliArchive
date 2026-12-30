import base64
import json
import time
import uuid
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

from app import auth, storage, worker
from app.config import Settings, key_kind, settings
from app.db import connect
from test_workflow import upload


@pytest.fixture
def signed_token(monkeypatch):
    key = ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setattr(settings, "supabase_url", "https://project.example")
    monkeypatch.setattr(auth, "jwks_client", lambda _: SimpleNamespace(get_signing_key_from_jwt=lambda _: SimpleNamespace(key=key.public_key())))
    subject = str(uuid.uuid4())
    def make(**changes):
        claims = dict(sub=subject, aud="authenticated", iss="https://project.example/auth/v1", exp=int(time.time()) + 300, iat=int(time.time()), role="authenticated")
        claims.update(changes)
        return jwt.encode(claims, key, algorithm="ES256", headers={"kid": "test-key"})
    return subject, make


def test_signed_identity(signed_token):
    subject, make = signed_token
    assert auth.verify_token(make()) == uuid.UUID(subject).hex


def test_delete_requires_fresh_password_and_matching_owner(client, monkeypatch, signed_token):
    from app import accounts
    subject, make = signed_token
    calls = []
    monkeypatch.setattr(settings, "auth_mode", "supabase")
    monkeypatch.setattr(settings, "supabase_storage_key", "sb_secret_test")
    monkeypatch.setattr(auth, "confirm_identity", lambda *_: None)
    monkeypatch.setattr(accounts, "admin", lambda method, owner: calls.append((method, owner)))
    headers = {"Authorization": "Bearer " + make()}
    assert client.get("/api/workspace", headers=headers).status_code == 200

    def remove(proof):
        return client.request("DELETE", "/api/account", headers=headers, json={"password_session": proof})

    fresh = [{"method": "password", "timestamp": int(time.time())}]
    assert remove(make()).status_code == 403
    assert remove(make(amr=[{"method": "password", "timestamp": time.time()-600}])).status_code == 403
    assert remove(make(amr=fresh, sub=str(uuid.uuid4()))).status_code == 403
    assert not calls
    assert remove(make(amr=fresh)).status_code == 204
    assert calls == [("GET", uuid.UUID(subject).hex), ("DELETE", uuid.UUID(subject).hex)]


def test_deleted_session_cannot_bootstrap(client, monkeypatch, signed_token):
    monkeypatch.setattr(settings, "auth_mode", "supabase")
    monkeypatch.setattr(auth.httpx, "get", lambda *a, **kw: httpx.Response(403))
    headers = {"Authorization": "Bearer " + signed_token[1]()}
    for _ in range(2):
        assert client.get("/api/workspace", headers=headers).status_code == 401


def test_account_removal_retries_private_cleanup(client, monkeypatch):
    from app import accounts
    from app.db import connect
    from app.main import store_document
    with connect() as db:
        subject = db.execute("SELECT * FROM subjects").fetchone()
    owner = subject["owner"]
    doc = store_document(owner, subject["id"], "example.txt", b"test")["id"]
    calls = []
    monkeypatch.setattr(accounts, "admin", lambda *args: calls.append(args))
    with monkeypatch.context() as context:
        def unavailable(*args):
            raise storage.StorageError()
        context.setattr(storage, "delete", unavailable)
        with pytest.raises(HTTPException):
            accounts.purge(owner)
    assert not calls
    with connect() as db:
        assert db.execute("SELECT document_id FROM file_cleanup").fetchone()[0] == doc
    accounts.purge(owner)
    assert calls == [("DELETE", owner)]
    assert not (settings.files / doc).exists()
    with connect() as db:
        assert not db.execute("SELECT * FROM workspaces").fetchone()


def test_jwks_unavailable_is_retryable_and_sanitized(monkeypatch):
    def unavailable(_):
        raise jwt.PyJWKClientConnectionError("internal connection details")
    monkeypatch.setattr(auth, "jwks_client", unavailable)
    with pytest.raises(HTTPException) as error:
        auth.verify_token("not-logged")
    assert error.value.status_code == 503
    assert "internal connection details" not in error.value.detail


@pytest.mark.parametrize("changes", [dict(exp=1), dict(aud="anon"), dict(iss="https://attacker.example/auth/v1"), dict(role="service_role"), dict(is_anonymous=True), dict(sub="../../other"), dict(iat=int(time.time()) + 3600)])
def test_invalid_identity_rejected(signed_token, changes):
    with pytest.raises(HTTPException) as error:
        auth.verify_token(signed_token[1](**changes))
    assert error.value.status_code == 401


def test_tampered_token_rejected(signed_token):
    token = signed_token[1]()
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["sub"] = str(uuid.uuid4())
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    with pytest.raises(HTTPException):
        auth.verify_token(f"{header}.{forged}.{signature}")


def test_account_mode_never_falls_back_to_cookie(client, monkeypatch, signed_token):
    monkeypatch.setattr(auth, "confirm_identity", lambda *_: None)
    monkeypatch.setattr(settings, "auth_mode", "supabase")
    assert client.get("/api/workspace").status_code == 401
    assert client.get("/api/documents/missing/pages").status_code == 401
    headers = {"Authorization": f"Bearer {signed_token[1]()}"}
    first = client.get("/api/workspace", headers=headers)
    assert first.status_code == 200 and "set-cookie" not in first.headers
    again = client.get("/api/workspace", headers=headers)
    assert first.json()["subjects"] == again.json()["subjects"]
    assert len(first.json()["subjects"]) == 1


@pytest.mark.parametrize("public_key", ["sb_secret_backend", jwt.encode({"role": "service_role"}, "test-configuration-only-key-32chars", algorithm="HS256"), "invalid"])
def test_secret_cannot_be_published(public_key):
    config = Settings(auth_mode="supabase", storage_backend="local", database_url="", supabase_url="https://project.example", supabase_publishable_key=public_key, app_env="development")
    with pytest.raises(RuntimeError, match="never a secret"):
        config.validate()


def test_cloud_configuration_guards():
    config = Settings(auth_mode="supabase", storage_backend="supabase", database_url="postgresql://example.invalid/db", supabase_url="https://project.example", supabase_publishable_key="sb_publishable_example", supabase_storage_key="sb_secret_example", app_env="production", web_origin="https://notes.example")
    config.validate()
    config.supabase_storage_key = "sb_publishable_example"
    with pytest.raises(RuntimeError, match="backend secret"):
        config.validate()
    assert key_kind(jwt.encode({"role": "anon"}, "test-configuration-only-key-32chars", algorithm="HS256")) == "public"
    config = Settings(auth_mode="local", storage_backend="local", database_url="", worker_database_url="", app_env="production")
    with pytest.raises(RuntimeError, match="Production requires"):
        config.validate()


def test_public_configuration_contains_no_server_credentials(client, monkeypatch):
    monkeypatch.setattr(settings, "supabase_storage_key", "sb_secret_do_not_publish")
    response = client.get("/api/config")
    assert response.json() == dict(auth_mode="local", supabase_url=None, supabase_publishable_key=None)
    assert "sb_secret" not in response.text


def test_private_storage_contract(monkeypatch):
    owner, doc = "a" * 32, "b" * 32
    monkeypatch.setattr(settings, "storage_backend", "supabase")
    monkeypatch.setattr(settings, "supabase_url", "https://project.example")
    monkeypatch.setattr(settings, "supabase_storage_key", "sb_secret_test")
    monkeypatch.setattr(settings, "storage_bucket", "notes")
    calls = []
    def handle(request):
        calls.append(request)
        if "/object/sign/" in request.url.path:
            return httpx.Response(200, json={"signedURL": f"/object/sign/notes/{owner}/{doc}?token=example"})
        return httpx.Response(200, content=b"notes")
    factory = httpx.Client
    monkeypatch.setattr(storage.httpx, "Client", lambda **kwargs: factory(transport=httpx.MockTransport(handle), **kwargs))
    storage.write(owner, doc, b"notes", "txt")
    assert storage.read(owner, doc) == b"notes"
    assert storage.signed_url(owner, doc).startswith("https://project.example/storage/v1/object/sign/")
    storage.delete(owner, doc)
    assert [call.method for call in calls] == ["POST", "GET", "POST", "DELETE"]
    assert all(call.headers["apikey"] == "sb_secret_test" and "authorization" not in call.headers for call in calls)
    assert calls[0].headers["content-type"] == "text/plain"
    assert json.loads(calls[2].content) == {"expiresIn": 60}
    assert json.loads(calls[3].content) == {"prefixes": [f"{owner}/{doc}"]}
    with pytest.raises(ValueError):
        storage.object_key("../escape", doc)


def test_storage_errors_and_redirects_are_sanitized(monkeypatch):
    monkeypatch.setattr(storage, "request", lambda *args, **kwargs: httpx.Response(200, json={"signedURL": "https://attacker.example/secret"}))
    with pytest.raises(storage.StorageError, match="invalid download"):
        storage.signed_url("a" * 32, "b" * 32)


def test_storage_error_body_is_not_exposed(monkeypatch):
    factory = httpx.Client
    monkeypatch.setattr(settings, "supabase_url", "https://project.example")
    monkeypatch.setattr(storage.httpx, "Client", lambda **kwargs: factory(transport=httpx.MockTransport(lambda _: httpx.Response(403, text="internal credentials and identifiers")), **kwargs))
    with pytest.raises(storage.StorageError) as error:
        storage.request("GET", "bucket/notes")
    assert "403" in str(error.value) and "internal credentials" not in str(error.value)


def test_delete_cleanup_survives_storage_failure(client, monkeypatch):
    doc = upload(client).json()["id"]
    original = storage.delete
    monkeypatch.setattr(storage, "delete", lambda *args: (_ for _ in ()).throw(storage.StorageError("temporary")))
    assert client.delete(f"/api/documents/{doc}").status_code == 204
    assert client.get(f"/api/documents/{doc}/pages").status_code == 404
    with connect() as db:
        assert db.execute("SELECT count(*) FROM file_cleanup").fetchone()[0] == 1
    assert worker.cleanup_one()
    with connect() as db:
        row = db.execute("SELECT * FROM file_cleanup").fetchone()
        assert row["attempts"] == 1 and row["retry_at"] > time.time()
        db.execute("UPDATE file_cleanup SET retry_at=0")
    monkeypatch.setattr(storage, "delete", original)
    assert worker.cleanup_one()
    assert not (settings.files / doc).exists()
    with connect() as db:
        assert not db.execute("SELECT * FROM file_cleanup").fetchone()


def test_changed_original_fails_integrity_check(client):
    doc = upload(client).json()["id"]
    (settings.files / doc).write_bytes(b"different content")
    assert worker.process_one()
    data = client.get("/api/workspace").json()["documents"][0]
    assert data["status"] == "failed" and "does not match" in data["error"]


def test_upload_intent_cleans_ambiguous_storage_failure(client, monkeypatch):
    original = storage.write
    def interrupted(*args):
        original(*args)
        raise storage.StorageError("The remote response timed out.")
    monkeypatch.setattr(storage, "write", interrupted)
    assert upload(client).status_code == 502
    with connect() as db:
        assert not db.execute("SELECT * FROM documents").fetchone()
        pending = db.execute("SELECT * FROM file_cleanup").fetchone()
        assert pending["retry_at"] > time.time()
    assert (settings.files / pending["document_id"]).exists()
    assert not worker.cleanup_one()  # Let an in-flight remote upload settle first.
    with connect() as db:
        db.execute("UPDATE file_cleanup SET retry_at=0")
    assert worker.cleanup_one()
    assert not (settings.files / pending["document_id"]).exists()
