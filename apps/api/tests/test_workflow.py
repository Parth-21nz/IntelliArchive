import io
import json
import time

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.config import settings
from app.db import connect
from app.ingestion import chunk_pages, extract_pages
from app.main import app
from app.worker import process_one


def upload(client, text="Deadlock requires mutual exclusion, hold and wait, no preemption, and circular wait.", name="notes.txt", subject=None):
    subject = subject or client.get("/api/workspace").json()["subjects"][0]["id"]
    return client.post("/api/documents", data={"subject_id": subject}, files={"file": (name, text.encode(), "text/plain")})


def ask(client, question="What conditions are required for deadlock?", **extra):
    return client.post("/api/chat", json={"question": question, "provider": "evidence", **extra})


def test_workspace_performance(client):
    assert upload(client).status_code == 202
    assert client.get("/api/performance").json()["queued"] == 1
    assert process_one()
    assert ask(client).status_code == 200
    assert ask(client, "   ").status_code == 422
    response = client.get("/api/performance")
    assert "deadlock" not in response.text.lower()
    assert "notes.txt" not in response.text
    report = response.json()
    assert report["providers"][0]["provider"] == "evidence"
    assert report["providers"][0]["replies"] == 1
    assert report["queued"] == report["processing"] == 0
    failed, chat, indexing, upload_run, workspace = report["samples"][:5]
    assert failed["failed"] and not chat["failed"]
    assert chat["provider"] == "evidence"
    assert "AI generation" not in chat["parts"]
    assert {"Search notes", "Save conversation"} <= chat["parts"].keys()
    assert {"Queue wait", "Extract text", "Save index"} <= indexing["parts"].keys()
    assert "File storage" in upload_run["parts"]
    assert workspace["operation"] == "Workspace"
    with TestClient(app) as other:
        assert other.get("/api/performance").status_code == 401
        other.get("/api/workspace")
        separate = other.get("/api/performance").json()
        assert separate["providers"] == []
        assert [s["operation"] for s in separate["samples"]] == ["Workspace"]


def test_full_upload_chat_citation_history_delete(client):
    response = upload(client)
    assert response.status_code == 202
    doc_id = response.json()["id"]
    assert process_one()
    data = client.get("/api/workspace").json()
    assert data["documents"][0]["status"] == "ready"
    answer = ask(client)
    assert answer.status_code == 200
    result = answer.json()
    assert "circular wait" in result["message"]["content"]
    source = result["message"]["sources"][0]
    assert source["document_id"] == doc_id and source["page"] == 1
    assert client.get(f"/api/documents/{doc_id}/pages").json()["pages"][0]["page"] == 1
    assert client.get(f"/api/documents/{doc_id}/file").status_code == 200
    history = client.get(f"/api/conversations/{result['conversation_id']}").json()
    assert [m["role"] for m in history["messages"]] == ["user", "assistant"]
    assert client.delete(f"/api/documents/{doc_id}").status_code == 204
    assert not (settings.files / doc_id).exists()
    assert ask(client).json()["insufficient"] is True
    history = client.get(f"/api/conversations/{result['conversation_id']}").json()
    assert history["messages"][1]["sources"] == []


def test_cross_workspace_access_blocked(client):
    doc_id = upload(client).json()["id"]
    process_one()
    conv_id = ask(client).json()["conversation_id"]
    subject_id = client.get("/api/workspace").json()["subjects"][0]["id"]
    with TestClient(app) as other:
        other.get("/api/workspace")
        for suffix in ["pages", "file"]:
            assert other.get(f"/api/documents/{doc_id}/{suffix}").status_code == 404
        assert other.delete(f"/api/documents/{doc_id}").status_code == 404
        assert other.get(f"/api/conversations/{conv_id}").status_code == 404
        assert upload(other, subject=subject_id).status_code == 404
        assert ask(other).json()["message"]["sources"] == []
        assert ask(other, conversation_id=conv_id).status_code == 404
    with TestClient(app) as fresh:
        cookie = fresh.get("/api/workspace").headers["set-cookie"]
        assert "HttpOnly" in cookie and "SameSite=strict" in cookie


def test_subject_scope_and_conversation_scope(client):
    first = client.get("/api/workspace").json()["subjects"][0]["id"]
    second = client.post("/api/subjects", json={"name": "Networking"}).json()["id"]
    upload(client)
    upload(client, "TCP uses sequence numbers, acknowledgments and retransmission for reliable delivery.", subject=second)
    while process_one():
        pass
    assert ask(client, "What is deadlock?", subject_id=second).json()["insufficient"]
    result = ask(client, subject_id=first).json()
    assert result["message"]["sources"]
    assert ask(client, subject_id=second, conversation_id=result["conversation_id"]).status_code == 409


def test_duplicates_and_idempotent_retry(client):
    first = upload(client).json()
    duplicate = upload(client).json()
    assert duplicate["duplicate"] and duplicate["id"] == first["id"]
    process_one()
    assert client.post(f"/api/documents/{first['id']}/retry").status_code == 202
    process_one()
    with connect() as db:
        assert db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 1
    assert not process_one()


def test_worker_recovers_expired_lease(client):
    document_id = upload(client).json()["id"]
    with connect() as db:
        db.execute("UPDATE documents SET status='processing',lease_until=?,job_token='old',attempts=1 WHERE id=?", (time.time() - 10, document_id))
    assert process_one()
    assert client.get("/api/workspace").json()["documents"][0]["status"] == "ready"


def test_processing_failure_and_retry(client):
    doc_id = upload(client, "tiny").json()["id"]
    process_one()
    doc = client.get("/api/workspace").json()["documents"][0]
    assert doc["status"] == "failed" and "readable text" in doc["error"]
    assert client.post(f"/api/documents/{doc_id}/retry").status_code == 202


def test_upload_validation_and_csrf(client, monkeypatch):
    assert upload(client, name="notes.exe").status_code == 415
    assert upload(client, name="fake.pdf").status_code == 415
    assert upload(client, text="").status_code == 413
    assert client.post("/api/subjects", json={"name": "bad"}, headers={"origin": "https://untrusted.example"}).status_code == 403
    monkeypatch.setattr(settings, "upload_limit", 30)
    assert upload(client).status_code == 413


def test_unconfigured_provider_and_missing_session(client):
    assert client.post("/api/chat", json={"question": "hello", "provider": "gemini"}).status_code == 400
    with TestClient(app) as other:
        assert other.post("/api/chat", json={"question": "hello"}).status_code == 401


def test_rate_limit(client):
    for _ in range(20):
        assert ask(client).status_code == 200
    assert ask(client).status_code == 429


def test_no_context_abstains_and_followup_retrieves(client):
    assert ask(client).json()["insufficient"]
    upload(client)
    process_one()
    first = ask(client).json()
    followup = ask(client, "Explain that in simpler terms", conversation_id=first["conversation_id"]).json()
    assert followup["message"]["sources"]
    assert ask(client, "What is photosynthesis?").json()["insufficient"]


def test_pages_and_chunks_preserve_provenance():
    pages = [(1, " ".join(["one"] * 800)), (2, " ".join(["two"] * 20))]
    chunks = chunk_pages(pages)
    assert len(chunks) == 4
    assert all("two" not in c["text"] for c in chunks if c["page"] == 1)
    assert chunks[-1]["page"] == 2
    assert extract_pages(b"\xef\xbb\xbfThese are readable UTF-8 notes about databases.", "txt")[0][0] == 1


def test_scanned_pdf_and_encrypted_pdf_rejected():
    import pytest
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    stream = io.BytesIO()
    writer.write(stream)
    with pytest.raises(ValueError, match="No readable text"):
        extract_pages(stream.getvalue(), "pdf")
    writer.encrypt("secret")
    stream = io.BytesIO()
    writer.write(stream)
    with pytest.raises(ValueError, match="Password-protected"):
        extract_pages(stream.getvalue(), "pdf")


def test_invalid_model_citations_abstain(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    upload(client)
    process_one()
    monkeypatch.setattr("app.main.generate", lambda *args: {"answer": "Invented [S99]", "source_ids": ["S99"], "insufficient": False})
    result = client.post("/api/chat", json={"question": "What is deadlock?", "provider": "gemini"}).json()
    assert result["insufficient"] and result["message"]["sources"] == []


def test_sample_notes_are_real_and_idempotent(client):
    assert client.post("/api/sample").status_code == 202
    assert client.post("/api/sample").status_code == 202
    while process_one():
        pass
    assert len(client.get("/api/workspace").json()["documents"]) == 3
    assert "Banker" in ask(client, "How does deadlock avoidance work?").json()["message"]["content"]


def test_actual_two_page_pdf_has_page_two_citation(client):
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
    for text in ["CPU scheduling assigns processor time to ready processes.", "Deadlock requires mutual exclusion, hold and wait, no preemption, and circular wait."]:
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 40 700 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    subject = client.get("/api/workspace").json()["subjects"][0]["id"]
    response = client.post("/api/documents", data={"subject_id": subject}, files={"file": ("two-pages.pdf", output.getvalue(), "application/pdf")})
    assert response.status_code == 202
    assert process_one()
    assert ask(client).json()["message"]["sources"][0]["page"] == 2


def test_deleted_document_cannot_be_republished_by_worker(client, monkeypatch):
    document_id = upload(client).json()["id"]
    def delete_while_processing(texts):
        assert client.delete(f"/api/documents/{document_id}").status_code == 204
        return []
    monkeypatch.setattr("app.worker.embed", delete_while_processing)
    assert process_one()
    with connect() as db:
        assert db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0


def test_overview_prompt_uses_real_passages(client):
    upload(client)
    process_one()
    result = ask(client, "Summarize the main ideas in these notes").json()
    assert result["message"]["sources"] and not result["insufficient"]


def test_renamed_identical_upload_reuses_file_in_same_scope(client):
    first = upload(client, name="original.txt").json()
    renamed = upload(client, name="renamed.txt").json()
    assert renamed["id"] == first["id"] and renamed["duplicate"]
    assert len(list(settings.files.iterdir())) == 1


def test_same_bytes_in_different_subject_or_workspace_are_separate(client):
    first = upload(client).json()
    subject = client.post("/api/subjects", json={"name": "Second subject"}).json()["id"]
    second = upload(client, subject=subject).json()
    with TestClient(app) as other:
        other.get("/api/workspace")
        third = upload(other).json()
    assert len({first["id"], second["id"], third["id"]}) == 3
    assert not any(result["duplicate"] for result in [first, second, third])
    assert len(list(settings.files.iterdir())) == 3


def test_chat_uses_semantic_query_with_compatible_index(client, monkeypatch):
    vector = [1.0] + [0.0] * 767
    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    monkeypatch.setattr("app.worker.embed", lambda texts: [vector for _ in texts])
    upload(client)
    process_one()
    queries = []
    def query_embeddings(texts, query=False):
        queries.append((texts, query))
        return [vector]
    monkeypatch.setattr("app.search.embed", query_embeddings)
    answer = ask(client, "Describe resource stalemate").json()
    assert answer["message"]["sources"]
    assert queries == [(["Describe resource stalemate"], True)]


def test_chat_keeps_keyword_search_for_old_index(client, monkeypatch):
    upload(client)
    process_one()
    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    def unexpected_embedding(*args, **kwargs):
        raise AssertionError("An old keyword-only index must not trigger a semantic query.")
    monkeypatch.setattr("app.search.embed", unexpected_embedding)
    assert ask(client).json()["message"]["sources"]

def test_slide_examples_survive_missing_or_invalid_model_citations(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    question = "What are some examples of Generic nlp systems?"
    upload(client, "GENERIC NLP SYSTEMS Lecture number 31", "title.txt")
    upload(client, "Generic NLP System • ELIZA • SysTran • TAUM METEO • SHRDLU • LUNAR", "list.txt")
    upload(client, "Generic NLP System • ELIZA • " + "A detailed explanation of this particular program. " * 6, "detail.txt")
    assert process_one() and process_one() and process_one()
    assert "ELIZA" in ask(client, question).json()["message"]["content"]

    def unsupported(*args):
        assert args[2][0]["name"] == "list.txt"
        return {"answer": "Invented [S99]", "source_ids": ["S99"], "insufficient": False}

    monkeypatch.setattr("app.main.generate", unsupported)
    result = ask(client, question, provider="gemini").json()
    assert not result["insufficient"]
    message = result["message"]
    assert "Invented" not in message["content"]
    assert "SHRDLU" in message["content"] and "[S1]" in message["content"]
    assert message["sources"][0]["name"] == "list.txt"


def test_list_fallback_requires_matching_heading_and_preserves_valid_answers():
    from app.main import grounded_answer
    sources = [{"page": 32, "text": "Database engines • SQLite • PostgreSQL"}]
    missing = {"answer": "", "source_ids": [], "insufficient": True}
    assert grounded_answer(missing, "Examples of database failures?", sources)["insufficient"]
    assert grounded_answer(missing, "What are databases?", sources)["insufficient"]
    valid = {"answer": "SQLite [S1]", "source_ids": ["S1"], "insufficient": False}
    assert grounded_answer(valid, "Examples of database engines?", sources) == valid
