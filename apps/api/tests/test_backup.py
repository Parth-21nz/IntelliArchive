from pathlib import Path
import uuid

import pytest
from cryptography.fernet import Fernet, InvalidToken

from app import accounts, storage, worker
from app.db import connect
from test_workflow import ask, upload


def test_encrypted_workspace_roundtrip(client, monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "scripts"))
    from workspace_backup import backup, restore

    with connect() as db:
        owner = db.execute("SELECT id FROM workspaces").fetchone()[0]
    doc = upload(client).json()["id"]
    assert worker.process_one()
    original = storage.read(owner, doc)
    chat = "/api/conversations/" + ask(client).json()["conversation_id"]
    messages = client.get(chat).json()["messages"]
    assert messages[-1]["sources"]
    path, key = tmp_path / "archive.iabackup", Fernet.generate_key()
    backup(owner, path, key)
    assert original not in path.read_bytes()
    with pytest.raises(FileExistsError):
        backup(owner, path, key)
    with pytest.raises(InvalidToken):
        restore(owner, path, Fernet.generate_key())
    with pytest.raises(ValueError, match="Wrong account"):
        restore(uuid.uuid4().hex, path, key)
    with pytest.raises(ValueError, match="overwrite"):
        restore(owner, path, key)
    accounts.purge(owner, remove_identity=False)
    restore(owner, path, key)
    assert storage.read(owner, doc) == original
    assert client.get(chat).json()["messages"] == messages
