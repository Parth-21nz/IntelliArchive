"""Bounded local worker with persisted leases and fenced, idempotent completion."""
import argparse
import json
import logging
import time
import uuid

from .config import settings
from .db import connect, initialize
from .ingestion import chunk_pages, extract_pages
from .providers import ProviderError, embed, embedding_fingerprint

logger = logging.getLogger(__name__)


def process_one() -> bool:
    now = time.time()
    token = uuid.uuid4().hex
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("UPDATE documents SET status='failed', error='Processing stopped repeatedly. Retry this document.' WHERE status='processing' AND lease_until < ? AND attempts >= 3", (now,))
        job = db.execute("SELECT * FROM documents WHERE status='queued' OR (status='processing' AND lease_until < ? AND attempts < 3) ORDER BY created_at LIMIT 1", (now,)).fetchone()
        if not job:
            return False
        db.execute("UPDATE documents SET status='processing', error=NULL, attempts=attempts+1, job_token=?, lease_until=? WHERE id=?", (token, now + settings.lease_seconds, job["id"]))
    document_id = job["id"]
    try:
        content = (settings.files / document_id).read_bytes()
        pages = extract_pages(content, job["file_type"])
        chunks = chunk_pages(pages)
        vectors = embed([chunk["text"] for chunk in chunks])
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT id FROM documents WHERE id=? AND job_token=? AND status='processing'", (document_id, token)).fetchone()
            if current:
                db.execute("DELETE FROM chunks WHERE document_id=?", (document_id,))
                db.execute("DELETE FROM pages WHERE document_id=?", (document_id,))
                db.executemany("INSERT INTO pages VALUES (?,?,?)", [(document_id, page, text) for page, text in pages])
                db.executemany("INSERT INTO chunks VALUES (?,?,?,?,?,?)", [
                    (uuid.uuid4().hex, document_id, chunk["page"], chunk["position"], chunk["text"], json.dumps(vectors[index]) if vectors else None)
                    for index, chunk in enumerate(chunks)
                ])
                db.execute("UPDATE documents SET status='ready', pages=?, chunk_count=?, embedding_model=?, lease_until=NULL, job_token=NULL WHERE id=?", (len(pages), len(chunks), embedding_fingerprint(), document_id))
    except Exception as exc:
        error = str(exc) if isinstance(exc, (ValueError, ProviderError)) else "Processing failed. Try uploading a fresh copy or retrying."
        logger.warning("Document processing failed: document=%s type=%s", document_id, type(exc).__name__)
        with connect() as db:
            db.execute("UPDATE documents SET status='failed', error=?, lease_until=NULL, job_token=NULL WHERE id=? AND job_token=?", (error, document_id, token))
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Drain queued work, then exit.")
    args = parser.parse_args()
    initialize()
    logging.basicConfig(level=logging.INFO)
    logger.info("Document worker ready")
    while True:
        worked = process_one()
        if not worked:
            if args.once:
                return
            time.sleep(1)


if __name__ == "__main__":
    main()
