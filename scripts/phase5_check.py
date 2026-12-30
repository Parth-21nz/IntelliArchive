"""Opt-in development acceptance check. Only operates on accounts created by this run."""
import logging
import multiprocessing
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time
import traceback
import uuid

import httpx
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet

from workspace_backup import backup, restore, settings, storage, connect
from app import accounts, worker
from app.main import app

os.environ["EMBEDDING_PROVIDER"] = "none"
logging.disable(logging.CRITICAL)
NOTE = b"Photosynthesis uses sunlight to convert carbon dioxide and water into glucose and oxygen."


def check(condition, label):
    if not condition:
        raise RuntimeError(label)


def request(method, path, *, admin=False, token=None, **body):
    headers = storage.headers() if admin else {"apikey": settings.supabase_publishable_key}
    if token:
        headers["Authorization"] = "Bearer " + token
    response = httpx.request(method, settings.supabase_url + "/auth/v1/" + path,
                             headers=headers, json=body or None, timeout=25)
    check(response.is_success, f"{method} {path.split('?')[0]} returned {response.status_code}")
    return response.json() if response.content else {}


def login(email, password):
    return request("POST", "token?grant_type=password", email=email, password=password)


def run_job(owner, doc, message, interrupt, directory):
    settings.data_dir = directory
    if interrupt:
        # Crash after the claim was committed, before reading this synthetic file.
        worker.storage.read = lambda *_: os._exit(42)
    check(worker.process_one(doc, owner, message), "No job claimed")


def index(owner, doc, interrupt=False):
    with connect(owner) as db:
        row = db.execute("SELECT status,queue_message_id FROM documents WHERE owner=? AND id=?", (owner, doc)).fetchone()
        check(row["status"] == "queued" and row["queue_message_id"], "Expected a queued test job")
        message = row["queue_message_id"]
    for crash in ([True, False] if interrupt else [False]):
        child = multiprocessing.get_context("spawn").Process(target=run_job, args=(owner, doc, message, crash, settings.data_dir))
        child.start()
        child.join(100)
        if child.is_alive():
            child.terminate()
            child.join()
        check(child.exitcode == (42 if crash else 0), "Unexpected worker exit")
        with connect(owner) as db:
            status = db.execute("SELECT status FROM documents WHERE owner=? AND id=?", (owner, doc)).fetchone()[0]
            check(status == ("processing" if crash else "ready"), "Unexpected document state")
            if crash:
                db.execute("UPDATE documents SET lease_until=? WHERE owner=? AND id=?", (time.time()-1, owner, doc))
    with connect(system=True) as db:
        db.execute("SELECT finish_document_job(?,false)", (message,))
        db.execute("UPDATE documents SET queue_message_id=NULL WHERE owner=? AND id=? AND queue_message_id=?",
                   (owner, doc, message))


def main():
    check(sys.argv[1:] == ["--development"] and settings.app_env == "development"
          and settings.auth_mode == settings.storage_backend == "supabase" and settings.postgres,
          "Use --development with a development Supabase project")
    created = {}
    with tempfile.TemporaryDirectory() as temp, TestClient(app) as client:
        settings.data_dir = Path(temp)
        try:
            def create():
                email = f"ia-check-{uuid.uuid4().hex}@example.com"
                password = secrets.token_urlsafe(28) + "aA1!"
                signup = request("POST", "admin/generate_link", admin=True, type="signup",
                                 email=email, password=password)
                check(signup["email"] == email, "Unexpected signup")
                owner = uuid.UUID(signup["id"]).hex
                created[owner] = email
                session = request("POST", "verify", type="signup", token_hash=signup["hashed_token"])
                check(uuid.UUID(session["user"]["id"]).hex == owner, "Unexpected identity")
                recovery = request("POST", "admin/generate_link", admin=True, type="recovery", email=email)
                reset = request("POST", "verify", type="recovery", token_hash=recovery["hashed_token"])
                password = secrets.token_urlsafe(28) + "aA1!"
                request("PUT", "user", token=reset["access_token"], password=password)
                session = login(email, password)
                refreshed = request("POST", "token?grant_type=refresh_token", refresh_token=session["refresh_token"])
                request("POST", "logout?scope=local", token=refreshed["access_token"])
                headers = {"Authorization": "Bearer " + login(email, password)["access_token"]}
                workspace = client.get("/api/workspace", headers=headers)
                check(workspace.status_code == 200, f"Workspace {workspace.status_code}")
                return owner, headers, workspace.json()["subjects"][0]["id"], password

            a, b = create(), create()
            print("Two signups, recovery links, password changes, refresh, sign-out and new sessions passed.", flush=True)

            def upload(account):
                result = client.post("/api/documents", headers=account[1], data={"subject_id": account[2]},
                                     files={"file": ("test.txt", NOTE, "text/plain")})
                check(result.status_code == 202, f"Upload {result.status_code}")
                return result.json()["id"]

            doc = upload(a)
            check(upload(a) == doc, "Duplicate not recognized")
            index(a[0], doc, True)
            print("Isolated worker crash, expired lease and restart passed.", flush=True)
            result = client.post("/api/chat", headers=a[1], json={"question": "What does photosynthesis use?", "provider": "evidence"})
            check(result.status_code == 200 and result.json()["message"]["sources"], "Cited answer missing")
            chat = "/api/conversations/" + result.json()["conversation_id"]
            pages = f"/api/documents/{doc}/pages"
            file = f"/api/documents/{doc}/file"
            for route in (pages, file, chat):
                check(client.get(route, headers=b[1], follow_redirects=False).status_code == 404, "Isolation failed")
            original = client.get(file, headers=a[1], follow_redirects=False)
            check(original.is_redirect and httpx.get(original.headers["location"]).content == NOTE, "Signed original failed")
            check(client.delete(f"/api/documents/{doc}", headers=b[1]).status_code == 404, "Cross-account deletion")
            second = upload(b)
            check(second != doc, "Cross-account duplicate")
            index(b[0], second)
            check(client.delete(f"/api/documents/{second}", headers=b[1]).status_code == 204, "Delete failed")
            check(storage.request("POST", "object/list/" + settings.storage_bucket, json={"prefix": b[0]+"/"}).json() == [], "Original still present")
            print("Citations, originals, isolation, duplicate handling and note removal passed.", flush=True)
            before = [client.get(r, headers=a[1]).json() for r in (pages, chat)]
            path, key = Path(temp) / "sample.iabackup", Fernet.generate_key()
            backup(a[0], path, key)
            accounts.purge(a[0], remove_identity=False)
            restore(a[0], path, key)
            check(storage.read(a[0], doc) == NOTE, "Original changed")
            check(before == [client.get(r, headers=a[1]).json() for r in (pages, chat)], "Restored data differs")
            print("Encrypted backup and restore of PostgreSQL rows and private original passed.", flush=True)
            for owner, headers, _, password in (a, b):
                proof = login(created[owner], password)["access_token"]
                result = client.request("DELETE", "/api/account", headers=headers, json={"password_session": proof})
                check(result.status_code == 204, f"Account removal {result.status_code}")
                del created[owner]
                check(client.get("/api/workspace", headers=headers).status_code == 401, "Deleted session recreated workspace")
            print("Account deletion and stale-session rejection passed.")
        finally:
            for owner, email in list(created.items()):
                try:
                    identity = request("GET", "admin/users/" + str(uuid.UUID(owner)), admin=True)
                    check(identity["email"] == email, "Unexpected identity")
                    accounts.purge(owner)
                    del created[owner]
                except Exception:
                    print("Cleanup needed for synthetic account", owner)
            check(not created, "Test cleanup incomplete")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Check stopped:", type(exc).__name__, str(exc) if type(exc) is RuntimeError else "",
              [frame.lineno for frame in traceback.extract_tb(exc.__traceback__) if frame.filename == __file__])
        sys.exit(1)
