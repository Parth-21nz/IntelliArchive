import json
import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import credentials, providers as adapters, worker
from app.config import settings
from app.db import connect
from app.main import app
from test_workflow import ask, upload


def save_key(client, key="personal-key-example-1234", provider="gemini", model="gemini-test"):
    return client.put(f"/api/provider-keys/{provider}", json={"api_key": key, "model": model})


def fake_response(url, headers, payload):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps({"answer": "Deadlock needs circular wait. [S1]", "source_ids": ["S1"], "insufficient": False})}]}}]}


def test_encrypted_crud_and_owner_isolation(client):
    key = "personal-key-example-1234"
    assert save_key(client, key).status_code == 204
    workspace = client.get("/api/workspace")
    assert key not in workspace.text
    provider = next(p for p in workspace.json()["providers"] if p["id"] == "gemini")
    assert provider["personal_key"] and provider["key_last_four"] == "1234"
    with connect() as db:
        first = dict(db.execute("SELECT * FROM provider_credentials").fetchone())
    assert key not in first["ciphertext"]
    assert credentials.load(first["owner"], "gemini")["key"] == key
    assert save_key(client, key).status_code == 204
    with connect() as db:
        assert db.execute("SELECT ciphertext FROM provider_credentials").fetchone()[0] != first["ciphertext"]
    with TestClient(app) as other:
        other.get("/api/workspace")
        assert not next(p for p in other.get("/api/workspace").json()["providers"] if p["id"] == "gemini")["personal_key"]
        assert other.delete("/api/provider-keys/gemini").status_code == 204
        assert credentials.load(first["owner"], "gemini")["key"] == key
    assert client.delete("/api/provider-keys/gemini").status_code == 204
    assert credentials.load(first["owner"], "gemini") is None


def test_key_bound_to_owner_and_provider(client):
    save_key(client)
    with connect() as db:
        row = dict(db.execute("SELECT * FROM provider_credentials").fetchone())
        db.execute("INSERT INTO provider_credentials VALUES (?,?,?,?,?,?)", (row["owner"], "openai", row["ciphertext"], "test", "1234", 1))
    with pytest.raises(adapters.ProviderError, match="could not be opened"):
        credentials.load(row["owner"], "openai")
    with TestClient(app) as other:
        other.get("/api/workspace")
        save_key(other, "another-example-key-5678")
        with connect() as db:
            other_owner = db.execute("SELECT owner FROM provider_credentials WHERE owner <> ?", (row["owner"],)).fetchone()[0]
            db.execute("UPDATE provider_credentials SET ciphertext=? WHERE owner=?", (row["ciphertext"], other_owner))
        with pytest.raises(adapters.ProviderError, match="could not be opened"):
            credentials.load(other_owner, "gemini")


@pytest.mark.parametrize("body", [{"api_key": "short"}, {"api_key": "secret\nline-break"}, {"api_key": "example-key", "owner": "other"}, {"api_key": "example-key", "base_url": "http://untrusted.invalid"}, {"api_key": "x"*4097}])
def test_invalid_key_requests_never_echo_secrets(client, body):
    response = client.put("/api/provider-keys/gemini", json=body)
    assert response.status_code == 422
    assert body["api_key"] not in response.text
    with connect() as db:
        assert not db.execute("SELECT * FROM provider_credentials").fetchone()


def test_malformed_and_oversize_key_body(client):
    assert client.put("/api/provider-keys/gemini", content=b'{"api_key":"example-secret",').status_code == 422
    assert client.put("/api/provider-keys/gemini", content=b'x'*8193).status_code == 413
    assert save_key(client, provider="ollama").status_code == 400
    assert save_key(client, provider="custom").status_code == 400


def test_missing_encryption_secret_fails_closed(client, monkeypatch):
    monkeypatch.setattr(settings, "credential_encryption_key", "")
    response = save_key(client)
    assert response.status_code == 502 and "encryption" in response.text
    with connect() as db:
        assert not db.execute("SELECT * FROM provider_credentials").fetchone()


def test_saved_personal_provider_preferred_over_shared_demo(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "application-demo-key")
    assert save_key(client, provider="openai", model="gpt-test").status_code == 204
    workspace = client.get("/api/workspace").json()
    assert workspace["default_provider"] == "openai" and workspace["default_key_source"] == "personal"


def test_personal_and_demo_routing_preserves_process_environment(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "application-demo-key")
    assert save_key(client).status_code == 204
    upload(client); worker.process_one()
    calls = []
    def post(url, headers, payload):
        calls.append((headers["x-goog-api-key"], url))
        return fake_response(url, headers, payload)
    monkeypatch.setattr(adapters, "post", post)
    assert ask(client, provider="gemini", key_source="personal").status_code == 200
    assert calls[-1][0] == "personal-key-example-1234" and "gemini-test" in calls[-1][1]
    assert client.get("/api/workspace").json()["demo_usage"]["used"] == 0
    assert ask(client, provider="gemini", key_source="demo").status_code == 200
    assert calls[-1][0] == "application-demo-key"
    assert client.get("/api/workspace").json()["demo_usage"]["used"] == 1
    assert os.environ["GEMINI_API_KEY"] == "application-demo-key"
    assert "personal-key-example" not in repr(credentials.resolve(iter_owners()[0], "gemini", "personal")[0])


def iter_owners():
    with connect() as db:
        return [row[0] for row in db.execute("SELECT owner FROM provider_credentials")]


def test_bad_ciphertext_never_falls_back_to_demo(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "application-demo-key")
    save_key(client)
    monkeypatch.setattr(settings, "credential_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(adapters, "post", lambda *args: pytest.fail("Invalid stored keys must not silently use demo billing"))
    response = ask(client, provider="gemini")
    assert response.status_code == 502 and "saved API key" in response.text


def test_daily_demo_budget_is_atomic_and_personal_bypasses_it(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "application-demo-key")
    monkeypatch.setattr(settings, "demo_chat_daily_limit", 1)
    monkeypatch.setattr(adapters, "post", fake_response)
    upload(client); worker.process_one()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ask(client, provider="gemini", key_source="demo").status_code, range(2)))
    assert sorted(results) == [200, 429]
    assert client.get("/api/workspace").json()["demo_usage"]["remaining"] == 0
    save_key(client)
    assert ask(client, provider="gemini", key_source="personal").status_code == 200
    with TestClient(app) as other:
        other.get("/api/workspace"); upload(other); worker.process_one()
        assert ask(other, provider="gemini", key_source="demo").status_code == 200


def test_personal_embedding_key_used_by_worker_and_query(client, monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    save_key(client)
    vector = [1.0]+[0.0]*767
    indexing, queries = [], []
    def index(texts, **kwargs):
        indexing.append(kwargs.get("api_key"))
        return [vector for _ in texts]
    def query(texts, **kwargs):
        queries.append(kwargs.get("api_key"))
        return [vector]
    monkeypatch.setattr(worker, "embed", index)
    monkeypatch.setattr("app.search.embed", query)
    upload(client); worker.process_one()
    assert ask(client).status_code == 200
    assert indexing == queries == ["personal-key-example-1234"]
