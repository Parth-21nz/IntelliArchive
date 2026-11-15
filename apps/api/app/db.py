import sqlite3
from contextlib import contextmanager

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (
 id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS subjects (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES workspaces(id), name TEXT NOT NULL,
 UNIQUE(owner, name)
);
CREATE TABLE IF NOT EXISTS documents (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES workspaces(id),
 subject_id TEXT NOT NULL REFERENCES subjects(id), name TEXT NOT NULL,
 file_type TEXT NOT NULL, content_hash TEXT NOT NULL, size INTEGER NOT NULL,
 status TEXT NOT NULL DEFAULT 'queued', error TEXT,
 pages INTEGER NOT NULL DEFAULT 0, chunk_count INTEGER NOT NULL DEFAULT 0,
 created_at REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
 lease_until REAL, job_token TEXT, embedding_model TEXT,
 UNIQUE(owner, subject_id, content_hash)
);
CREATE TABLE IF NOT EXISTS pages (
 document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 page INTEGER NOT NULL, text TEXT NOT NULL, PRIMARY KEY(document_id, page)
);
CREATE TABLE IF NOT EXISTS chunks (
 id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 page INTEGER NOT NULL, position INTEGER NOT NULL, text TEXT NOT NULL, embedding TEXT
);
CREATE INDEX IF NOT EXISTS documents_owner ON documents(owner, subject_id, status);
CREATE INDEX IF NOT EXISTS chunks_document ON chunks(document_id);
CREATE TABLE IF NOT EXISTS conversations (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES workspaces(id),
 subject_id TEXT REFERENCES subjects(id), title TEXT NOT NULL, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
 id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 role TEXT NOT NULL, content TEXT NOT NULL, sources TEXT NOT NULL DEFAULT '[]',
 provider TEXT, model TEXT, latency_ms INTEGER, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS rate_events (
 owner TEXT NOT NULL, action TEXT NOT NULL, created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS rate_lookup ON rate_events(owner, action, created_at);
"""


@contextmanager
def connect():
    settings.files.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(settings.database, timeout=20)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize():
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
