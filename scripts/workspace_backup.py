"""Encrypted, single-workspace application backups. Auth identities stay in Supabase."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import uuid
from zipfile import ZipFile

from cryptography.fernet import Fernet

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/api"))
from app import accounts, credentials, storage
from app.config import settings
from app.db import connect, initialize


TABLES = ("workspaces", "subjects", "documents", "pages", "chunks", "conversations",
          "messages", "provider_credentials", "demo_usage")


def records(db, owner):
    data = {}
    for name in TABLES:
        condition = "owner=?"
        if name == "workspaces":
            condition = "id=?"
        elif name in ("pages", "chunks"):
            condition = "document_id IN (SELECT id FROM documents WHERE owner=?)"
        elif name == "messages":
            condition = "conversation_id IN (SELECT id FROM conversations WHERE owner=?)"
        columns = "id,document_id,page,position,text,embedding" if name == "chunks" else "*"
        data[name] = [dict(r) for r in db.execute(f"SELECT {columns} FROM {name} WHERE {condition}", (owner,))]
    if len(data["workspaces"]) != 1 or any(d["status"] not in ("ready", "failed") for d in data["documents"]):
        raise ValueError("Workspace missing or still indexing")
    return data


def backup(owner, path, key):
    cipher = Fernet(key)
    with connect(owner) as db:
        db.execute("BEGIN IMMEDIATE")
        if settings.postgres:
            db.execute("SELECT id FROM workspaces WHERE id=? FOR UPDATE", (owner,))
        data = records(db, owner)
        with ZipFile(path, "x") as archive:
            for i, doc in enumerate(data["documents"]):
                content = storage.read(owner, doc["id"])
                if hashlib.sha256(content).hexdigest() != doc["content_hash"]:
                    raise ValueError("File integrity check failed")
                archive.writestr(str(i), cipher.encrypt(content))
            archive.writestr("v1", cipher.encrypt(json.dumps(data).encode()))


def restore(owner, path, key):
    cipher = Fernet(key)
    with ZipFile(path) as archive, connect(owner) as db:
        data = json.loads(cipher.decrypt(archive.read("v1")))
        if [w["id"] for w in data["workspaces"]] != [owner]:
            raise ValueError("Wrong account")
        for record in data["provider_credentials"]:
            payload = json.loads(credentials.cipher().decrypt(record["ciphertext"].encode()))
            if payload["owner"] != owner or payload["provider"] != record["provider"]:
                raise ValueError("Invalid provider credential")
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT id FROM workspaces WHERE id=?", (owner,)).fetchone():
            raise ValueError("Refusing to overwrite an existing workspace")
        for name in TABLES:
            for row in data[name]:
                if row.get("owner", owner) != owner or any(not k.isidentifier() for k in row):
                    raise ValueError("Invalid backup")
                if name == "documents":
                    row.pop("queue_message_id", None)
                    row.update(job_token=None, lease_until=None)
                columns = ",".join(f'"{k}"' for k in row)
                marks = ",".join("?" for _ in row)
                db.execute(f"INSERT INTO {name} ({columns}) VALUES ({marks})", tuple(row.values()))
        for i, doc in enumerate(data["documents"]):
            content = cipher.decrypt(archive.read(str(i)))
            if hashlib.sha256(content).hexdigest() != doc["content_hash"]:
                raise ValueError("Corrupt file")
        for i, doc in enumerate(data["documents"]):
            content = cipher.decrypt(archive.read(str(i)))
            # A retry can reuse a matching original left by an interrupted restore.
            try:
                previous = storage.read(owner, doc["id"])
            except (storage.StorageError, FileNotFoundError):
                storage.write(owner, doc["id"], content, doc["file_type"])
            else:
                if previous != content:
                    raise ValueError("Refusing to overwrite a different original")
            if storage.read(owner, doc["id"]) != content:
                raise ValueError("Restored file differs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "restore"))
    parser.add_argument("account", type=uuid.UUID)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        initialize()
        if not settings.postgres or settings.storage_backend != "supabase":
            raise ValueError()
        if args.action == "restore":
            accounts.admin("GET", args.account.hex)
        action = backup if args.action == "backup" else restore
        action(args.account.hex, args.archive, os.environ["IA_BACKUP_KEY"])
    except Exception as exc:
        sys.exit(f"Operation failed ({type(exc).__name__}). Check account, key, target, storage and archive.")
    print("Workspace operation complete.")
