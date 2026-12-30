"""Native PostgreSQL/PGMQ integration test. Requires a disposable intelliarchive_test database."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from urllib.parse import urlparse
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))

import jwt
import psycopg
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app import auth, search, worker
from app.config import settings
from app.db import connect
from app.main import app


def main():
    url = os.environ.get("TEST_DATABASE_URL", "")
    if urlparse(url).path != "/intelliarchive_test":
        raise SystemExit("Set TEST_DATABASE_URL to a disposable database named intelliarchive_test. Never use your application database.")
    with psycopg.connect(url, prepare_threshold=None) as db:
        if db.execute("SELECT to_regnamespace('intelliarchive')").fetchone()[0]:
            raise SystemExit("Test database is not empty. Use a fresh disposable database; this script does not delete existing data.")
        for path in sorted((ROOT / "apps/api/migrations").glob("*.sql")):
            db.execute(path.read_text(encoding="utf-8"), prepare=False)
            db.execute("INSERT INTO intelliarchive.intelliarchive_migrations(version,checksum) VALUES (%s,%s)", (path.stem, hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()))

    settings.database_url = settings.worker_database_url = url
    settings.auth_mode = "supabase"
    auth.confirm_identity = lambda *_: None
    settings.supabase_url = "https://project.example"
    settings.supabase_publishable_key = "sb_publishable_test"
    settings.storage_backend = "local"  # Storage HTTP contracts have their own mocked tests.
    settings.app_env = "development"
    os.environ["EMBEDDING_PROVIDER"] = "gemini"
    vector = [1.0] + [0.0] * 767
    worker.embed = lambda texts, **kwargs: [vector for _ in texts]
    search.embed = lambda texts, **kwargs: [vector for _ in texts]
    key = ec.generate_private_key(ec.SECP256R1())
    auth.jwks_client = lambda _: SimpleNamespace(get_signing_key_from_jwt=lambda _: SimpleNamespace(key=key.public_key()))
    def headers():
        token = jwt.encode(dict(sub=str(uuid.uuid4()), aud="authenticated", iss="https://project.example/auth/v1", iat=int(time.time()), exp=int(time.time())+600, role="authenticated"), key, algorithm="ES256")
        return {"Authorization": f"Bearer {token}"}
    with tempfile.TemporaryDirectory(prefix="intelliarchive-cloud-test-") as folder:
        settings.data_dir = Path(folder)
        with TestClient(app) as a, TestClient(app) as b:
            a.headers.update(headers()); b.headers.update(headers())
            a_scope = a.get("/api/workspace").json()["subjects"][0]["id"]
            b_scope = b.get("/api/workspace").json()["subjects"][0]["id"]
            def upload(client, subject):
                response = client.post("/api/documents", data={"subject_id": subject}, files={"file": ("notes.txt", b"Mitochondria release energy through cellular respiration.", "text/plain")})
                assert response.status_code == 202, response.text
                return response.json()
            first = upload(a, a_scope)
            assert upload(a, a_scope)["duplicate"]
            second = upload(b, b_scope)
            assert second["id"] != first["id"]
            # The document and queue item commit together; an uncommitted insert/send rolls back both.
            try:
                with connect() as db:
                    db.execute("SELECT enqueue_document(?)", (first["id"],))
            except psycopg.errors.InsufficientPrivilege:
                pass
            else:
                raise AssertionError("Enqueue without an owner should fail.")
            with connect(system=True) as db:
                delivered = db.execute("SELECT * FROM next_document_job()").fetchone()
                db.execute("SELECT touch_document_job(?,1)", (delivered["msg_id"],))
            # Simulate a worker dying after claiming a message. Another worker redelivers it.
            time.sleep(1.1)
            assert worker.cloud_message()
            assert worker.cloud_message()
            assert not worker.cloud_message()
            assert a.get("/api/workspace").json()["documents"][0]["status"] == "ready"
            for suffix in ["file", "pages"]:
                assert b.get(f"/api/documents/{first['id']}/{suffix}").status_code == 404
            answer = a.post("/api/chat", json={"question": "What do mitochondria do?", "provider": "evidence", "subject_id": a_scope})
            assert answer.status_code == 200, answer.text
            data = answer.json()
            assert data["message"]["sources"][0]["document_id"] == first["id"]
            assert b.get(f"/api/conversations/{data['conversation_id']}").status_code == 404
            assert a.post(f"/api/documents/{first['id']}/retry").status_code == 202
            assert worker.cloud_message()
            assert a.delete(f"/api/documents/{first['id']}").status_code == 204
            assert not (settings.files / first["id"]).exists()
            assert not a.get(f"/api/conversations/{data['conversation_id']}").json()["messages"][1]["sources"]
            assert len(b.get("/api/workspace").json()["documents"]) == 1
    print("Native PostgreSQL migrations, PGMQ redelivery, scoped deduplication, hybrid search, account isolation, reindexing and deletion passed.")


if __name__ == "__main__":
    main()
