import hashlib
import json
import re
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .config import settings
from .accounts import router as account_router
from .db import IntegrityError, connect, initialize
from .auth import COOKIE, ensure_account, owner as authenticate
from .performance import Timing, current, samples, stage
from . import storage, credentials
from .search import retrieve
from .providers import ProviderError, embedding_fingerprint, generate
from .retrieval import bm25, matching_list, tokenize

ABSTENTION = "I couldn’t find enough information in your selected notes to answer that. Try a more specific question or upload a source that covers this topic."


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize()
    yield


app = FastAPI(title="IntelliArchive", version="0.1.0", lifespan=lifespan)
app.include_router(account_router)


@app.middleware("http")
async def request_guard(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin != settings.web_origin:
            return JSONResponse({"detail": "This origin is not allowed."}, status_code=403)
        length = request.headers.get("content-length")
        if length and (not length.isdigit() or int(length) > settings.upload_limit + 65536):
            return JSONResponse({"detail": "The request exceeds the 10 MB upload limit."}, status_code=413)
    timing = Timing("Request & access")
    token = current.set(timing)
    failed = True
    try:
        response = await call_next(request)
        failed = response.status_code >= 400
    finally:
        current.reset(token)
        operation = {"chat": "Chat", "upload_document": "Upload", "workspace": "Workspace"}.get(
            getattr(request.scope.get("endpoint"), "__name__", ""))
        if timing.owner and operation:
            await run_in_threadpool(timing.finish, operation, failed)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(ProviderError)
async def provider_error(request: Request, exc: ProviderError):
    return JSONResponse({"detail": str(exc)}, status_code=502)


@app.exception_handler(storage.StorageError)
async def storage_error(request: Request, exc: storage.StorageError):
    return JSONResponse({"detail": str(exc)}, status_code=502)


def rate_limit(owner_id: str, action: str, limit: int = 20):
    with connect(owner_id) as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        db.execute("DELETE FROM rate_events WHERE owner=? AND created_at < ?", (owner_id, now - 3600))
        count = db.execute("SELECT COUNT(*) FROM rate_events WHERE owner=? AND action=? AND created_at>?", (owner_id, action, now - 60)).fetchone()[0]
        if count >= limit:
            raise HTTPException(429, "Too many requests. Wait a minute and try again.")
        db.execute("INSERT INTO rate_events VALUES (?,?,?)", (owner_id, action, now))


def require_subject(db, subject_id: str, owner_id: str):
    if not db.execute("SELECT id FROM subjects WHERE id=? AND owner=?", (subject_id, owner_id)).fetchone():
        raise HTTPException(404, "Subject not found.")


def owner(request: Request):
    owner_id = authenticate(request)
    timing = current.get()
    if timing:
        timing.owner = owner_id
    return owner_id


@app.get("/api/performance")
def performance(owner_id: str = Depends(owner)):
    history = samples(owner_id)
    if history is None:
        raise HTTPException(503, "Performance history is unavailable.")
    with connect(owner_id) as db:
        pending = db.execute("SELECT status FROM documents WHERE owner=? AND status IN ('queued','processing')", (owner_id,)).fetchall()
        providers = [dict(row) for row in db.execute("""
            SELECT m.provider, COUNT(*) AS replies, AVG(m.latency_ms) AS average_ms,
                   MAX(m.latency_ms) AS slowest_ms
            FROM messages m JOIN conversations c ON c.id=m.conversation_id
            WHERE c.owner=? AND m.role='assistant' AND m.latency_ms IS NOT NULL
            GROUP BY m.provider ORDER BY average_ms DESC""", (owner_id,))]
    return {"samples": history, "providers": providers,
            "queued": sum(row["status"] == "queued" for row in pending),
            "processing": sum(row["status"] == "processing" for row in pending)}


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/config")
def public_configuration():
    return {"auth_mode": settings.auth_mode,
            "supabase_url": settings.supabase_url if settings.auth_mode == "supabase" else None,
            "supabase_publishable_key": settings.supabase_publishable_key if settings.auth_mode == "supabase" else None}


@app.get("/api/workspace")
def workspace(request: Request, response: Response):
    try:
        owner_id = owner(request)
    except HTTPException as exc:
        if settings.auth_mode != "local" or exc.status_code != 401:
            raise
        owner_id = uuid.uuid4().hex
        token = secrets.token_urlsafe(32)
        with connect(owner_id) as db:
            db.execute("INSERT INTO workspaces VALUES (?,?,?)", (owner_id, hashlib.sha256(token.encode()).hexdigest(), time.time()))
            db.execute("INSERT INTO subjects VALUES (?,?,?)", (uuid.uuid4().hex, owner_id, "General"))
        response.set_cookie(COOKIE, token, max_age=60*60*24*30, httponly=True,
                            secure=settings.cookie_secure, samesite="strict", path="/api")
    current.get().owner = owner_id
    stage("Load workspace")
    if settings.auth_mode == "supabase":
        ensure_account(owner_id, request.headers.get("authorization", ""))
    with connect(owner_id) as db:
        subjects = [dict(row) for row in db.execute("SELECT id,name FROM subjects WHERE owner=? ORDER BY name", (owner_id,))]
        docs = [dict(row) for row in db.execute("SELECT d.id,d.subject_id,d.name,d.file_type,d.size,d.status,d.error,d.pages,d.chunk_count,d.created_at,d.embedding_model,s.name AS subject FROM documents d JOIN subjects s ON s.id=d.subject_id WHERE d.owner=? ORDER BY d.created_at DESC", (owner_id,))]
        conversations = [dict(row) for row in db.execute("SELECT id,subject_id,title,created_at FROM conversations WHERE owner=? ORDER BY created_at DESC LIMIT 50", (owner_id,))]
    stage("Providers & usage")
    available, preferred, key_source = credentials.catalog(owner_id)
    return {"subjects": subjects, "documents": docs, "conversations": conversations,
            "providers": available, "default_provider": preferred, "default_key_source": key_source,
            "key_storage_enabled": bool(settings.credential_encryption_key), "demo_usage": credentials.demo_usage(owner_id),
            "embedding_model": embedding_fingerprint(),
            "auth_mode": settings.auth_mode, "database_backend": "postgresql" if settings.postgres else "sqlite",
            "storage_backend": settings.storage_backend}


@app.put("/api/provider-keys/{provider_id}", status_code=204)
async def save_provider_key(provider_id: str, request: Request, owner_id: str = Depends(owner)):
    if settings.auth_mode == "supabase":
        ensure_account(owner_id)
    rate_limit(owner_id, "keys", 10)
    # Manual parsing prevents validation errors from echoing a submitted secret.
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 8192:
            raise HTTPException(413, "The API key request is too large.")
    try:
        body = json.loads(raw)
        if not isinstance(body, dict) or set(body) - {"api_key", "model"}:
            raise ValueError()
    except (ValueError, UnicodeError):
        raise HTTPException(422, "Submit an API key and optional model ID.") from None
    credentials.save(owner_id, provider_id, body.get("api_key"), body.get("model"))
    return Response(status_code=204)


@app.delete("/api/provider-keys/{provider_id}", status_code=204)
def remove_provider_key(provider_id: str, owner_id: str = Depends(owner)):
    if settings.auth_mode == "supabase":
        ensure_account(owner_id)
    rate_limit(owner_id, "keys", 10)
    credentials.remove(owner_id, provider_id)
    return Response(status_code=204)


class SubjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@app.post("/api/subjects", status_code=201)
def create_subject(body: SubjectInput, owner_id: str = Depends(owner)):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Enter a subject name.")
    subject_id = uuid.uuid4().hex
    with connect(owner_id) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT COUNT(*) FROM subjects WHERE owner=?", (owner_id,)).fetchone()[0] >= 30:
            raise HTTPException(409, "This workspace supports up to 30 subjects.")
        try:
            db.execute("INSERT INTO subjects VALUES (?,?,?)", (subject_id, owner_id, name))
        except IntegrityError as exc:
            raise HTTPException(409, "That subject already exists.") from exc
    return {"id": subject_id, "name": name}


def store_document(owner_id: str, subject_id: str, name: str, content: bytes) -> dict:
    name = name.replace("\\", "/").split("/")[-1][:180]
    file_type = Path(name).suffix.lower().lstrip(".")
    if file_type not in {"pdf", "txt", "md"}:
        raise HTTPException(415, "Upload a PDF, TXT, or Markdown file.")
    if not content or len(content) > settings.upload_limit:
        raise HTTPException(413, "Upload a non-empty file up to 10 MB.")
    if file_type == "pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(415, "The selected file is not a valid PDF.")
    document_id = uuid.uuid4().hex
    digest = hashlib.sha256(content).hexdigest()
    # A committed intent precedes the external object write. A crash cannot leave
    # an untracked object; successful document+queue commit removes the intent.
    with connect(owner_id) as db:
        db.execute("INSERT INTO file_cleanup (owner,document_id,retry_at) VALUES (?,?,?)", (owner_id, document_id, time.time() + 3600))
    with connect(owner_id) as db:
        db.execute("BEGIN IMMEDIATE")
        require_subject(db, subject_id, owner_id)
        duplicate = db.execute("SELECT id,status FROM documents WHERE owner=? AND subject_id=? AND content_hash=?", (owner_id, subject_id, digest)).fetchone()
        if duplicate:
            db.execute("DELETE FROM file_cleanup WHERE owner=? AND document_id=?", (owner_id, document_id))
            return {"id": duplicate["id"], "status": duplicate["status"], "duplicate": True}
        if db.execute("SELECT COUNT(*) FROM documents WHERE owner=?", (owner_id,)).fetchone()[0] >= settings.max_documents:
            raise HTTPException(409, "This workspace supports up to 50 documents. Delete a document first.")
        stage("File storage")
        storage.write(owner_id, document_id, content, file_type)
        stage("Queue & commit")
        db.execute("INSERT INTO documents (id,owner,subject_id,name,file_type,content_hash,size,created_at) VALUES (?,?,?,?,?,?,?,?)", (document_id, owner_id, subject_id, name, file_type, digest, len(content), time.time()))
        if settings.postgres:
            db.execute("SELECT enqueue_document(?)", (document_id,))
        db.execute("DELETE FROM file_cleanup WHERE owner=? AND document_id=?", (owner_id, document_id))
    return {"id": document_id, "status": "queued", "duplicate": False}


@app.post("/api/documents", status_code=202)
async def upload_document(file: UploadFile = File(...), subject_id: str = Form(...), owner_id: str = Depends(owner)):
    stage("File checks")
    rate_limit(owner_id, "upload")
    try:
        content = await file.read(settings.upload_limit + 1)
        return store_document(owner_id, subject_id, file.filename or "notes.txt", content)
    finally:
        await file.close()


@app.post("/api/documents/{document_id}/retry", status_code=202)
def retry_document(document_id: str, owner_id: str = Depends(owner)):
    rate_limit(owner_id, "upload")
    with connect(owner_id) as db:
        result = db.execute("UPDATE documents SET status='queued', error=NULL, attempts=0, job_token=NULL, lease_until=NULL WHERE id=? AND owner=? AND status IN ('failed','ready')", (document_id, owner_id))
        if not result.rowcount:
            raise HTTPException(409, "Document not found or processing is already in progress.")
        if settings.postgres:
            db.execute("SELECT enqueue_document(?)", (document_id,))
    return {"status": "queued"}


def require_document(db, document_id: str, owner_id: str):
    doc = db.execute("SELECT * FROM documents WHERE id=? AND owner=?", (document_id, owner_id)).fetchone()
    if not doc:
        raise HTTPException(404, "Document not found.")
    return doc


@app.get("/api/documents/{document_id}/pages")
def document_pages(document_id: str, owner_id: str = Depends(owner)):
    with connect(owner_id) as db:
        doc = require_document(db, document_id, owner_id)
        pages = [dict(row) for row in db.execute("SELECT page,text FROM pages WHERE document_id=? ORDER BY page", (document_id,))]
    return {"name": doc["name"], "file_type": doc["file_type"], "pages": pages}


@app.get("/api/documents/{document_id}/file")
def original_file(document_id: str, owner_id: str = Depends(owner)):
    with connect(owner_id) as db:
        doc = require_document(db, document_id, owner_id)
    if settings.storage_backend == "supabase":
        return RedirectResponse(storage.signed_url(owner_id, document_id), status_code=302)
    path = settings.files / document_id
    if not path.is_file():
        raise HTTPException(404, "The original file is unavailable.")
    return FileResponse(path, filename=doc["name"], media_type="application/pdf" if doc["file_type"] == "pdf" else "text/plain")


@app.delete("/api/documents/{document_id}", status_code=204)
def delete_document(document_id: str, owner_id: str = Depends(owner)):
    with connect(owner_id) as db:
        db.execute("BEGIN IMMEDIATE")
        require_document(db, document_id, owner_id)
        db.execute("INSERT INTO file_cleanup (owner,document_id) VALUES (?,?) ON CONFLICT(owner,document_id) DO NOTHING", (owner_id, document_id))
        db.execute("DELETE FROM documents WHERE id=? AND owner=?", (document_id, owner_id))
        # Remove saved source excerpts as well. Previously generated answer text remains.
        rows = db.execute("SELECT m.id,m.sources FROM messages m JOIN conversations c ON c.id=m.conversation_id WHERE c.owner=? AND m.role='assistant'", (owner_id,)).fetchall()
        for row in rows:
            sources = json.loads(row["sources"])
            filtered = [source for source in sources if source["document_id"] != document_id]
            if len(filtered) != len(sources):
                db.execute("UPDATE messages SET sources=? WHERE id=?", (json.dumps(filtered), row["id"]))
    cleanup_file(owner_id, document_id)
    return Response(status_code=204)


def cleanup_file(owner_id, document_id):
    try:
        storage.delete(owner_id, document_id)
        with connect(owner_id) as db:
            db.execute("DELETE FROM file_cleanup WHERE owner=? AND document_id=?", (owner_id, document_id))
    except (storage.StorageError, OSError):
        # The worker retries the durable cleanup record; retrieval is already disabled.
        return False
    return True


@app.post("/api/sample", status_code=202)
def sample_workspace(owner_id: str = Depends(owner)):
    rate_limit(owner_id, "upload")
    root = Path(__file__).resolve().parents[3] / "examples"
    for name, filename in [("Operating Systems", "operating-systems.md"), ("Database Systems", "database-systems.md"), ("Computer Networks", "computer-networks.md")]:
        with connect(owner_id) as db:
            existing = db.execute("SELECT id FROM subjects WHERE owner=? AND name=?", (owner_id, name)).fetchone()
            subject_id = existing["id"] if existing else uuid.uuid4().hex
            if not existing:
                db.execute("INSERT INTO subjects VALUES (?,?,?)", (subject_id, owner_id, name))
        store_document(owner_id, subject_id, filename, (root / filename).read_bytes())
    return {"status": "queued"}


@app.get("/api/conversations/{conversation_id}")
def conversation(conversation_id: str, owner_id: str = Depends(owner)):
    with connect(owner_id) as db:
        conv = db.execute("SELECT * FROM conversations WHERE id=? AND owner=?", (conversation_id, owner_id)).fetchone()
        if not conv:
            raise HTTPException(404, "Conversation not found.")
        messages = [dict(row) for row in db.execute("SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at", (conversation_id,))]
    for message in messages:
        message["sources"] = json.loads(message["sources"])
    return {"id": conv["id"], "subject_id": conv["subject_id"], "messages": messages}


class ChatInput(BaseModel):
    key_source: Literal["auto", "personal", "demo"] = "auto"
    question: str = Field(min_length=1, max_length=2000)
    subject_id: str | None = None
    conversation_id: str | None = None
    provider: str = "gemini"


def validate_citations(answer: dict, source_count: int) -> bool:
    ids = set(answer["source_ids"])
    markers = set(re.findall(r"\[(S\d+)\]", answer["answer"]))
    allowed = {f"S{i}" for i in range(1, source_count + 1)}
    return bool(ids) and ids <= allowed and ids == markers


def grounded_answer(answer: dict, question: str, retrieved: list[dict]) -> dict:
    if validate_citations(answer, len(retrieved)):
        return answer
    # Never display an uncited model claim. A matching list can be quoted independently.
    for index, source in enumerate(retrieved, 1):
        text = source["text"]
        if matching_list(question, text) and not re.search(r"\[S\d+\]", text):
            marker = f"S{index}"
            excerpt = text.replace("•", "\n•")
            return {"answer": f"From your notes on page {source['page']} [{marker}]\n\n{excerpt}",
                    "source_ids": [marker], "insufficient": False}
    return {"answer": ABSTENTION, "source_ids": [], "insufficient": True}


@app.post("/api/chat")
def chat(body: ChatInput, owner_id: str = Depends(owner)):
    stage("Setup & history")
    rate_limit(owner_id, "chat")
    started = time.monotonic()
    question = body.question.strip()
    if not question:
        raise HTTPException(422, "Enter a question.")
    provider, key_source = credentials.resolve(owner_id, body.provider, body.key_source)
    current.get().provider = body.provider
    with connect(owner_id) as db:
        history = []
        if body.conversation_id:
            conv = db.execute("SELECT * FROM conversations WHERE id=? AND owner=?", (body.conversation_id, owner_id)).fetchone()
            if not conv:
                raise HTTPException(404, "Conversation not found.")
            if conv["subject_id"] != body.subject_id:
                raise HTTPException(409, "Start a new conversation to change the subject scope.")
            history = [dict(row) for row in db.execute("SELECT role,content FROM messages WHERE conversation_id=? ORDER BY created_at DESC LIMIT 6", (body.conversation_id,))][::-1]
        if body.subject_id:
            require_subject(db, body.subject_id, owner_id)
    query = question
    if history and (len(tokenize(question)) < 3 or re.search(r"\b(it|that|those|they|again|simpler)\b", question, re.I)):
        last_user = next((message["content"] for message in reversed(history) if message["role"] == "user"), "")
        query = f"{last_user} {question}"
    overview = bool(re.search(r"\b(summari[sz]e|main ideas|important concepts|revision)\b", question, re.I))
    stage("Search notes")
    retrieved = retrieve(owner_id, body.subject_id, query, overview=overview)
    stage("Prepare answer")
    answer = {"answer": ABSTENTION, "source_ids": [], "insufficient": True}
    if retrieved:
        if body.provider == "evidence":
            retrieved = retrieved[:1]
            passages = []
            for i, source in enumerate(retrieved, 1):
                sentences = re.split(r"(?<=[.!?])\s+", source["text"])
                scores = bm25(query, sentences)
                best = max(range(len(scores)), key=lambda index: scores[index]) if scores else 0
                excerpt = " ".join(sentences[max(0, best - 1):best + 2])
                passages.append(f"{excerpt} [S{i}]")
            answer = {"answer": "Here are the closest passages from your notes. Evidence mode quotes sources; it does not generate an explanation.\n\n" + "\n\n".join(passages),
                      "source_ids": [f"S{i}" for i in range(1, len(retrieved) + 1)], "insufficient": False}
        else:
            if key_source == "demo":
                credentials.reserve_demo(owner_id)
            stage("AI generation")
            answer = generate(body.provider, question, retrieved, history, provider) if key_source == "personal" else generate(body.provider, question, retrieved, history)
            stage("Check citations")
            answer = grounded_answer(answer, question, retrieved)
    stage("Save conversation")
    selected_ids = set(answer["source_ids"])
    sources = [{"id": f"S{i}", "chunk_id": source["id"], "document_id": source["document_id"],
                "name": source["name"], "page": source["page"], "text": source["text"]}
               for i, source in enumerate(retrieved, 1) if f"S{i}" in selected_ids]
    conversation_id = body.conversation_id or uuid.uuid4().hex
    latency = round((time.monotonic() - started) * 1000)
    now = time.time()
    message_id = uuid.uuid4().hex
    with connect(owner_id) as db:
        db.execute("BEGIN IMMEDIATE")
        for source in sources:
            if not db.execute("SELECT c.id FROM chunks c JOIN documents d ON d.id=c.document_id WHERE c.id=? AND d.owner=? AND d.status='ready'", (source["chunk_id"], owner_id)).fetchone():
                raise HTTPException(409, "A source changed while answering. Ask the question again.")
        if not body.conversation_id:
            db.execute("INSERT INTO conversations VALUES (?,?,?,?,?)", (conversation_id, owner_id, body.subject_id, question[:70], now))
        db.execute("INSERT INTO messages (id,conversation_id,role,content,created_at) VALUES (?,?,?,?,?)", (uuid.uuid4().hex, conversation_id, "user", question, now))
        db.execute("INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?)", (message_id, conversation_id, "assistant", answer["answer"], json.dumps(sources), body.provider, provider.model, latency, now + .001))
    return {"conversation_id": conversation_id, "message": {"id": message_id, "role": "assistant", "content": answer["answer"], "sources": sources, "provider": body.provider, "model": provider.model, "latency_ms": latency}, "insufficient": answer["insufficient"]}
