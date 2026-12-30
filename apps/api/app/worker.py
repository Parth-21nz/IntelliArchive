"""Local persisted jobs or Supabase PGMQ, with heartbeats and fenced completion."""
import argparse
import hashlib
import json
import logging
import re
import threading
import time
import uuid

from .config import settings
from .performance import Timing
from .db import connect, initialize
from .ingestion import chunk_pages, extract_pages
from .providers import ProviderError, embed, embedding_fingerprint
from . import storage, credentials

logger = logging.getLogger(__name__)


class IngestionFailure(Exception):
    pass


class Heartbeat:
    def __init__(self, document_id, owner_id, token, queue_id):
        self.document_id, self.owner_id, self.token, self.queue_id = document_id, owner_id, token, queue_id
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        while not self.stop_event.wait(30):
            try:
                with connect(system=True) as db:
                    updated = db.execute("UPDATE documents SET lease_until=? WHERE id=? AND owner=? AND job_token=? AND status='processing'",
                        (time.time() + (120 if self.queue_id else settings.lease_seconds), self.document_id, self.owner_id, self.token))
                    if not updated.rowcount:
                        return
                    if self.queue_id:
                        db.execute("SELECT touch_document_job(?,120)", (self.queue_id,))
            except Exception:
                logger.warning("Worker heartbeat failed: document=%s", self.document_id)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop_event.set()
        self.thread.join(timeout=2)


def process_one(document_id=None, expected_owner=None, queue_id=None):
    now, token = time.time(), uuid.uuid4().hex
    with connect(system=True) as db:
        db.execute("BEGIN IMMEDIATE")
        if document_id:
            job = db.execute("SELECT * FROM documents WHERE id=? AND owner=? AND queue_message_id=? AND (status IN ('queued','failed') OR (status='processing' AND lease_until < ?))", (document_id, expected_owner, queue_id, now)).fetchone()
        else:
            db.execute("UPDATE documents SET status='failed', error='Processing stopped repeatedly. Retry this document.' WHERE status='processing' AND lease_until < ? AND attempts >= 3", (now,))
            job = db.execute("SELECT * FROM documents WHERE status='queued' OR (status='processing' AND lease_until < ? AND attempts < 3) ORDER BY created_at LIMIT 1", (now,)).fetchone()
        if not job:
            return False
        document_id, owner_id = job["id"], job["owner"]
        db.execute("UPDATE documents SET status='processing', error=NULL, attempts=attempts+1, job_token=?, lease_until=? WHERE id=? AND owner=?",
                   (token, now + (120 if queue_id else settings.lease_seconds), document_id, owner_id))
    timing = Timing("Read file")
    timing.owner = owner_id
    if not job["attempts"]:
        timing.parts["Queue wait"] = max(0, (time.time() - job["created_at"]) * 1000)
    with Heartbeat(document_id, owner_id, token, queue_id):
        try:
            content = storage.read(owner_id, document_id)
            if hashlib.sha256(content).hexdigest() != job["content_hash"]:
                raise ValueError("The stored file does not match this uploaded document version. Upload a fresh copy.")
            timing.switch("Extract text")
            pages = extract_pages(content, job["file_type"])
            timing.switch("Split text")
            chunks = chunk_pages(pages)
            timing.switch("Embeddings")
            embedding_provider = embedding_fingerprint().split(":", 1)[0]
            personal = credentials.load(owner_id, embedding_provider, system=True) if embedding_provider in {"gemini", "openai"} else None
            texts = [chunk["text"] for chunk in chunks]
            vectors = embed(texts, api_key=personal["key"]) if personal else embed(texts)
            timing.switch("Save index")
            with connect(system=True) as db:
                db.execute("BEGIN IMMEDIATE")
                current = db.execute("SELECT id FROM documents WHERE id=? AND owner=? AND job_token=? AND status='processing'", (document_id, owner_id, token)).fetchone()
                if current:
                    db.execute("DELETE FROM chunks WHERE document_id=?", (document_id,))
                    db.execute("DELETE FROM pages WHERE document_id=?", (document_id,))
                    db.executemany("INSERT INTO pages VALUES (?,?,?)", [(document_id, page, text) for page, text in pages])
                    db.executemany("INSERT INTO chunks (id,document_id,page,position,text,embedding) VALUES (?,?,?,?,?,?)", [
                        (uuid.uuid4().hex, document_id, chunk["page"], chunk["position"], chunk["text"], json.dumps(vectors[index]) if vectors else None)
                        for index, chunk in enumerate(chunks)
                    ])
                    db.execute("UPDATE documents SET status='ready', pages=?, chunk_count=?, embedding_model=?, lease_until=NULL, job_token=NULL WHERE id=? AND owner=? AND job_token=?",
                        (len(pages), len(chunks), embedding_fingerprint(), document_id, owner_id, token))
        except Exception as exc:
            timing.finish("Indexing", True)
            error = str(exc) if isinstance(exc, (ValueError, ProviderError, storage.StorageError)) else "Processing failed. Try uploading a fresh copy or retrying."
            logger.warning("Document processing failed: document=%s type=%s", document_id, type(exc).__name__)
            with connect(system=True) as db:
                db.execute("UPDATE documents SET status='failed', error=?, lease_until=NULL, job_token=NULL WHERE id=? AND owner=? AND job_token=?", (error, document_id, owner_id, token))
            if queue_id:
                raise IngestionFailure(error) from None
        else:
            if current:
                timing.finish("Indexing", False)
    return True


def cloud_message():
    with connect(system=True) as db:
        message = db.execute("SELECT * FROM next_document_job()").fetchone()
    if not message:
        return False
    queue_id = message["msg_id"]
    payload = message["message"]
    valid = isinstance(payload, dict) and all(isinstance(payload.get(key), str) and re.fullmatch(r"[0-9a-f]{32}", payload[key]) for key in ["document_id", "owner"])
    if not valid:
        with connect(system=True) as db:
            db.execute("SELECT finish_document_job(?,true)", (queue_id,))
        logger.warning("Archived invalid document queue payload: message=%s", queue_id)
        return True
    document_id, owner_id = payload["document_id"], payload["owner"]
    with connect(system=True) as db:
        current = db.execute("SELECT status,lease_until,queue_message_id FROM documents WHERE id=? AND owner=?", (document_id, owner_id)).fetchone()
        if not current or current["queue_message_id"] != queue_id or current["status"] == "ready":
            db.execute("SELECT finish_document_job(?,false)", (queue_id,))
            return True
        if current["status"] == "processing" and (current["lease_until"] or 0) > time.time():
            db.execute("SELECT touch_document_job(?,120)", (queue_id,))
            return True
    try:
        if message["read_ct"] > 3:
            raise IngestionFailure("Maximum delivery attempts exceeded.")
        process_one(document_id, owner_id, queue_id)
        with connect(system=True) as db:
            doc = db.execute("SELECT status,queue_message_id FROM documents WHERE id=? AND owner=?", (document_id, owner_id)).fetchone()
            if not doc or doc["status"] == "ready" or doc["queue_message_id"] != queue_id:
                db.execute("SELECT finish_document_job(?,false)", (queue_id,))
                db.execute("UPDATE documents SET queue_message_id=NULL WHERE id=? AND owner=? AND queue_message_id=?", (document_id, owner_id, queue_id))
            else:
                db.execute("SELECT touch_document_job(?,60)", (queue_id,))
    except IngestionFailure:
        with connect(system=True) as db:
            if message["read_ct"] >= 3:
                db.execute("SELECT finish_document_job(?,true)", (queue_id,))
                db.execute("UPDATE documents SET status='failed', queue_message_id=NULL,job_token=NULL,lease_until=NULL, error=COALESCE(error,'Processing stopped repeatedly. Retry this document.') WHERE id=? AND owner=? AND queue_message_id=? AND status <> 'ready'", (document_id, owner_id, queue_id))
            else:
                db.execute("SELECT touch_document_job(?,?)", (queue_id, 10 * 2**message["read_ct"]))
    return True


def cleanup_one():
    with connect(system=True) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM file_cleanup WHERE retry_at <= ? ORDER BY retry_at LIMIT 1" + (" FOR UPDATE SKIP LOCKED" if settings.postgres else ""), (time.time(),)).fetchone()
        if not row:
            return False
        db.execute("UPDATE file_cleanup SET retry_at=? WHERE owner=? AND document_id=?", (time.time() + 60, row["owner"], row["document_id"]))
    try:
        storage.delete(row["owner"], row["document_id"])
        with connect(system=True) as db:
            db.execute("DELETE FROM file_cleanup WHERE owner=? AND document_id=?", (row["owner"], row["document_id"]))
    except (storage.StorageError, OSError):
        with connect(system=True) as db:
            db.execute("UPDATE file_cleanup SET attempts=attempts+1,retry_at=? WHERE owner=? AND document_id=?", (time.time() + min(3600, 5*2**min(row["attempts"],9)), row["owner"], row["document_id"]))
        logger.warning("Private file cleanup deferred: document=%s", row["document_id"])
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Drain available work, then exit.")
    args = parser.parse_args()
    initialize(system=True)
    logging.basicConfig(level=logging.INFO)
    logger.info("Document worker ready: %s", "PostgreSQL PGMQ" if settings.postgres else "local SQLite")
    while True:
        cleaned = cleanup_one()
        worked = cloud_message() if settings.postgres else process_one()
        if not worked and not cleaned:
            if args.once:
                return
            time.sleep(1)


if __name__ == "__main__":
    main()
