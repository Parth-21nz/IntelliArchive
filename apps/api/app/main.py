import hashlib
import json
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .config import settings
from .db import connect, initialize
from .providers import ProviderError, default_provider, embed, embedding_fingerprint, generate, providers
from .retrieval import bm25, rank, tokenize

COOKIE = "intelliarchive_workspace"
ABSTENTION = "I couldn’t find enough information in your selected notes to answer that. Try a more specific question or upload a source that covers this topic."


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize()
    yield


app = FastAPI(title="IntelliArchive", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def request_guard(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin != settings.web_origin:
            return JSONResponse({"detail": "This origin is not allowed."}, status_code=403)
        length = request.headers.get("content-length")
        if length and (not length.isdigit() or int(length) > settings.upload_limit + 65536):
            return JSONResponse({"detail": "The request exceeds the 10 MB upload limit."}, status_code=413)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(ProviderError)
async def provider_error(request: Request, exc: ProviderError):
    return JSONResponse({"detail": str(exc)}, status_code=502)


def owner(request: Request) -> str:
    token = request.cookies.get(COOKIE, "")
    with connect() as db:
        workspace = db.execute("SELECT id FROM workspaces WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
    if not workspace:
        raise HTTPException(401, "Open the workspace to begin a new local session.")
    return workspace["id"]


def rate_limit(owner_id: str, action: str, limit: int = 20):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        db.execute("DELETE FROM rate_events WHERE created_at < ?", (now - 3600,))
        count = db.execute("SELECT COUNT(*) FROM rate_events WHERE owner=? AND action=? AND created_at>?", (owner_id, action, now - 60)).fetchone()[0]
        if count >= limit:
            raise HTTPException(429, "Too many requests. Wait a minute and try again.")
        db.execute("INSERT INTO rate_events VALUES (?,?,?)", (owner_id, action, now))


def require_subject(db, subject_id: str, owner_id: str):
    if not db.execute("SELECT id FROM subjects WHERE id=? AND owner=?", (subject_id, owner_id)).fetchone():
        raise HTTPException(404, "Subject not found.")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/workspace")
def workspace(request: Request, response: Response):
    try:
        owner_id = owner(request)
    except HTTPException:
        owner_id = uuid.uuid4().hex
        token = secrets.token_urlsafe(32)
        with connect() as db:
            db.execute("INSERT INTO workspaces VALUES (?,?,?)", (owner_id, hashlib.sha256(token.encode()).hexdigest(), time.time()))
            db.execute("INSERT INTO subjects VALUES (?,?,?)", (uuid.uuid4().hex, owner_id, "General"))
        response.set_cookie(COOKIE, token, max_age=60*60*24*30, httponly=True,
                            secure=settings.cookie_secure, samesite="strict", path="/api")
    with connect() as db:
        subjects = [dict(row) for row in db.execute("SELECT id,name FROM subjects WHERE owner=? ORDER BY name", (owner_id,))]
        docs = [dict(row) for row in db.execute("SELECT d.id,d.subject_id,d.name,d.file_type,d.size,d.status,d.error,d.pages,d.chunk_count,d.created_at,d.embedding_model,s.name AS subject FROM documents d JOIN subjects s ON s.id=d.subject_id WHERE d.owner=? ORDER BY d.created_at DESC", (owner_id,))]
        conversations = [dict(row) for row in db.execute("SELECT id,subject_id,title,created_at FROM conversations WHERE owner=? ORDER BY created_at DESC LIMIT 50", (owner_id,))]
    return {"subjects": subjects, "documents": docs, "conversations": conversations,
            "providers": [{"id": p.id, "name": p.name, "model": p.model, "available": p.available} for p in providers().values()],
            "default_provider": default_provider(), "embedding_model": embedding_fingerprint()}


class SubjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@app.post("/api/subjects", status_code=201)
def create_subject(body: SubjectInput, owner_id: str = Depends(owner)):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Enter a subject name.")
    subject_id = uuid.uuid4().hex
    with connect() as db:
        if db.execute("SELECT COUNT(*) FROM subjects WHERE owner=?", (owner_id,)).fetchone()[0] >= 30:
            raise HTTPException(409, "This local workspace supports up to 30 subjects.")
        try:
            db.execute("INSERT INTO subjects VALUES (?,?,?)", (subject_id, owner_id, name))
        except sqlite3.IntegrityError as exc:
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
    path = settings.files / document_id
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        require_subject(db, subject_id, owner_id)
        duplicate = db.execute("SELECT id,status FROM documents WHERE owner=? AND subject_id=? AND content_hash=?", (owner_id, subject_id, digest)).fetchone()
        if duplicate:
            return {"id": duplicate["id"], "status": duplicate["status"], "duplicate": True}
        if db.execute("SELECT COUNT(*) FROM documents WHERE owner=?", (owner_id,)).fetchone()[0] >= settings.max_documents:
            raise HTTPException(409, "This local workspace supports up to 50 documents. Delete a document first.")
        try:
            path.write_bytes(content)
            db.execute("INSERT INTO documents (id,owner,subject_id,name,file_type,content_hash,size,created_at) VALUES (?,?,?,?,?,?,?,?)", (document_id, owner_id, subject_id, name, file_type, digest, len(content), time.time()))
        except Exception:
            path.unlink(missing_ok=True)
            raise
    return {"id": document_id, "status": "queued", "duplicate": False}


@app.post("/api/documents", status_code=202)
async def upload_document(file: UploadFile = File(...), subject_id: str = Form(...), owner_id: str = Depends(owner)):
    rate_limit(owner_id, "upload")
    try:
        content = await file.read(settings.upload_limit + 1)
        return store_document(owner_id, subject_id, file.filename or "notes.txt", content)
    finally:
        await file.close()


@app.post("/api/documents/{document_id}/retry", status_code=202)
def retry_document(document_id: str, owner_id: str = Depends(owner)):
    rate_limit(owner_id, "upload")
    with connect() as db:
        result = db.execute("UPDATE documents SET status='queued', error=NULL, attempts=0, job_token=NULL, lease_until=NULL WHERE id=? AND owner=? AND status IN ('failed','ready')", (document_id, owner_id))
        if not result.rowcount:
            raise HTTPException(409, "Document not found or processing is already in progress.")
    return {"status": "queued"}


def require_document(db, document_id: str, owner_id: str):
    doc = db.execute("SELECT * FROM documents WHERE id=? AND owner=?", (document_id, owner_id)).fetchone()
    if not doc:
        raise HTTPException(404, "Document not found.")
    return doc


@app.get("/api/documents/{document_id}/pages")
def document_pages(document_id: str, owner_id: str = Depends(owner)):
    with connect() as db:
        doc = require_document(db, document_id, owner_id)
        pages = [dict(row) for row in db.execute("SELECT page,text FROM pages WHERE document_id=? ORDER BY page", (document_id,))]
    return {"name": doc["name"], "file_type": doc["file_type"], "pages": pages}


@app.get("/api/documents/{document_id}/file")
def original_file(document_id: str, owner_id: str = Depends(owner)):
    with connect() as db:
        doc = require_document(db, document_id, owner_id)
    path = settings.files / document_id
    if not path.is_file():
        raise HTTPException(404, "The original file is unavailable.")
    return FileResponse(path, filename=doc["name"], media_type="application/pdf" if doc["file_type"] == "pdf" else "text/plain")


@app.delete("/api/documents/{document_id}", status_code=204)
def delete_document(document_id: str, owner_id: str = Depends(owner)):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        require_document(db, document_id, owner_id)
        db.execute("DELETE FROM documents WHERE id=? AND owner=?", (document_id, owner_id))
        # Remove saved source excerpts as well. Previously generated answer text remains.
        rows = db.execute("SELECT m.id,m.sources FROM messages m JOIN conversations c ON c.id=m.conversation_id WHERE c.owner=? AND m.role='assistant'", (owner_id,)).fetchall()
        for row in rows:
            sources = json.loads(row["sources"])
            filtered = [source for source in sources if source["document_id"] != document_id]
            if len(filtered) != len(sources):
                db.execute("UPDATE messages SET sources=? WHERE id=?", (json.dumps(filtered), row["id"]))
    (settings.files / document_id).unlink(missing_ok=True)
    return Response(status_code=204)


@app.post("/api/sample", status_code=202)
def sample_workspace(owner_id: str = Depends(owner)):
    rate_limit(owner_id, "upload")
    root = Path(__file__).resolve().parents[3] / "examples"
    for name, filename in [("Operating Systems", "operating-systems.md"), ("Database Systems", "database-systems.md"), ("Computer Networks", "computer-networks.md")]:
        with connect() as db:
            existing = db.execute("SELECT id FROM subjects WHERE owner=? AND name=?", (owner_id, name)).fetchone()
            subject_id = existing["id"] if existing else uuid.uuid4().hex
            if not existing:
                db.execute("INSERT INTO subjects VALUES (?,?,?)", (subject_id, owner_id, name))
        store_document(owner_id, subject_id, filename, (root / filename).read_bytes())
    return {"status": "queued"}


@app.get("/api/conversations/{conversation_id}")
def conversation(conversation_id: str, owner_id: str = Depends(owner)):
    with connect() as db:
        conv = db.execute("SELECT * FROM conversations WHERE id=? AND owner=?", (conversation_id, owner_id)).fetchone()
        if not conv:
            raise HTTPException(404, "Conversation not found.")
        messages = [dict(row) for row in db.execute("SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at", (conversation_id,))]
    for message in messages:
        message["sources"] = json.loads(message["sources"])
    return {"id": conv["id"], "subject_id": conv["subject_id"], "messages": messages}


class ChatInput(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    subject_id: str | None = None
    conversation_id: str | None = None
    provider: str = "gemini"


def validate_citations(answer: dict, source_count: int) -> bool:
    ids = set(answer["source_ids"])
    markers = set(re.findall(r"\[(S\d+)\]", answer["answer"]))
    allowed = {f"S{i}" for i in range(1, source_count + 1)}
    return bool(ids) and ids <= allowed and ids == markers


@app.post("/api/chat")
def chat(body: ChatInput, owner_id: str = Depends(owner)):
    rate_limit(owner_id, "chat")
    started = time.monotonic()
    question = body.question.strip()
    if not question:
        raise HTTPException(422, "Enter a question.")
    provider = providers().get(body.provider)
    if not provider or not provider.available:
        raise HTTPException(400, "Choose a provider configured on the server.")
    with connect() as db:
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
        chunks = [dict(row) for row in db.execute("SELECT c.*,d.name,d.subject_id,d.embedding_model FROM chunks c JOIN documents d ON d.id=c.document_id WHERE d.owner=? AND d.status='ready' AND (? IS NULL OR d.subject_id=?)", (owner_id, body.subject_id, body.subject_id))]
    query = question
    if history and (len(tokenize(question)) < 3 or re.search(r"\b(it|that|those|they|again|simpler)\b", question, re.I)):
        last_user = next((message["content"] for message in reversed(history) if message["role"] == "user"), "")
        query = f"{last_user} {question}"
    fingerprint = embedding_fingerprint()
    has_vectors = fingerprint != "none" and any(chunk["embedding_model"] == fingerprint and chunk["embedding"] for chunk in chunks)
    query_vector = embed([query], query=True)[0] if has_vectors else None
    for chunk in chunks:
        chunk["vector"] = json.loads(chunk["embedding"]) if has_vectors and chunk["embedding_model"] == fingerprint and chunk["embedding"] else None
    retrieved = rank(query, chunks, query_vector)
    if chunks and re.search(r"\b(summari[sz]e|main ideas|important concepts|revision)\b", question, re.I):
        # Broad study prompts sample across documents rather than requiring an exact term.
        per_document: dict[str, list[dict]] = {}
        for chunk in chunks:
            per_document.setdefault(chunk["document_id"], []).append(chunk)
        retrieved = []
        for depth in range(6):
            for candidates in per_document.values():
                if depth < len(candidates) and len(retrieved) < 6:
                    retrieved.append(candidates[depth])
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
            answer = generate(body.provider, question, retrieved, history)
            if not validate_citations(answer, len(retrieved)):
                # An explicit unsupported response can be accepted without claims or citations.
                answer = {"answer": ABSTENTION, "source_ids": [], "insufficient": True}
    selected_ids = set(answer["source_ids"])
    sources = [{"id": f"S{i}", "chunk_id": source["id"], "document_id": source["document_id"],
                "name": source["name"], "page": source["page"], "text": source["text"]}
               for i, source in enumerate(retrieved, 1) if f"S{i}" in selected_ids]
    conversation_id = body.conversation_id or uuid.uuid4().hex
    latency = round((time.monotonic() - started) * 1000)
    now = time.time()
    message_id = uuid.uuid4().hex
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for source in sources:
            if not db.execute("SELECT c.id FROM chunks c JOIN documents d ON d.id=c.document_id WHERE c.id=? AND d.owner=? AND d.status='ready'", (source["chunk_id"], owner_id)).fetchone():
                raise HTTPException(409, "A source changed while answering. Ask the question again.")
        if not body.conversation_id:
            db.execute("INSERT INTO conversations VALUES (?,?,?,?,?)", (conversation_id, owner_id, body.subject_id, question[:70], now))
        db.execute("INSERT INTO messages (id,conversation_id,role,content,created_at) VALUES (?,?,?,?,?)", (uuid.uuid4().hex, conversation_id, "user", question, now))
        db.execute("INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?)", (message_id, conversation_id, "assistant", answer["answer"], json.dumps(sources), body.provider, provider.model, latency, now + .001))
    return {"conversation_id": conversation_id, "message": {"id": message_id, "role": "assistant", "content": answer["answer"], "sources": sources, "provider": body.provider, "model": provider.model, "latency_ms": latency}, "insufficient": answer["insufficient"]}
