import sqlite3
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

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
CREATE TABLE IF NOT EXISTS file_cleanup (
 owner TEXT NOT NULL, document_id TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
 retry_at REAL NOT NULL DEFAULT 0, PRIMARY KEY(owner, document_id)
);
CREATE TABLE IF NOT EXISTS provider_credentials (
 owner TEXT NOT NULL REFERENCES workspaces(id), provider TEXT NOT NULL,
 ciphertext TEXT NOT NULL, model TEXT NOT NULL, last_four TEXT NOT NULL,
 updated_at REAL NOT NULL, PRIMARY KEY(owner, provider)
);
CREATE TABLE IF NOT EXISTS demo_usage (
 owner TEXT NOT NULL REFERENCES workspaces(id), day TEXT NOT NULL,
 questions INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(owner, day)
);
"""

IntegrityError = (sqlite3.IntegrityError, psycopg.IntegrityError)


class Row(dict):
    """Named fields plus positional scalar access, shared with sqlite3.Row callers."""
    def __getitem__(self, key):
        return list(self.values())[key] if isinstance(key, int) else super().__getitem__(key)


class Result:
    def __init__(self, cursor):
        self.cursor = cursor

    @property
    def rowcount(self):
        return self.cursor.rowcount

    def fetchone(self):
        row = self.cursor.fetchone()
        return Row(row) if row is not None else None

    def fetchall(self):
        return [Row(row) for row in self.cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class PostgresConnection:
    def __init__(self, connection, owner_id):
        self.connection, self.owner_id = connection, owner_id

    def execute(self, sql, params=()):
        if sql == "BEGIN IMMEDIATE":
            # Serialize per-account mutations, rather than locking every tenant.
            return Result(self.connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (self.owner_id or "document-worker",)))
        return Result(self.connection.execute(sql.replace("?", "%s"), params))

    def executemany(self, sql, params):
        cursor = self.connection.cursor()
        cursor.executemany(sql.replace("?", "%s"), params)
        return Result(cursor)


@contextmanager
def connect(owner_id=None, *, system=False):
    if settings.postgres:
        url = settings.worker_database_url if system else settings.database_url
        if not url:
            raise RuntimeError("Set WORKER_DATABASE_URL for the worker or DATABASE_URL for the API.")
        with psycopg.connect(url, row_factory=dict_row, prepare_threshold=None, connect_timeout=10) as connection:
            # Even an administrator connection drops to an application role before data access.
            role = "intelliarchive_worker" if system else "intelliarchive_api"
            connection.execute(f"SET LOCAL ROLE {role}")
            connection.execute("SET LOCAL search_path = pg_catalog, intelliarchive, extensions, public")
            connection.execute("SELECT set_config('app.owner_id', %s, true)", (owner_id or "",))
            yield PostgresConnection(connection, owner_id)
        return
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


def initialize(*, system=False):
    settings.validate()
    if settings.postgres:
        try:
            with connect(system=system) as db:
                version = db.execute("SELECT version FROM intelliarchive_migrations ORDER BY version DESC LIMIT 1").fetchone()
                if not version or version["version"] != "003_provider_keys":
                    raise RuntimeError("Migrations are missing.")
        except Exception:
            raise RuntimeError("PostgreSQL is not ready. Apply the versioned migrations and configure the application database roles.") from None
        return
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
