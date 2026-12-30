import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.config import settings
from app.db import initialize
from app.main import app


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "worker_database_url", "")
    monkeypatch.setattr(settings, "auth_mode", "local")
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(settings, "supabase_url", "https://project.example")
    monkeypatch.setattr(settings, "supabase_publishable_key", "")
    monkeypatch.setattr(settings, "supabase_storage_key", "")
    monkeypatch.setattr(settings, "storage_bucket", "notes")
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "credential_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "demo_chat_daily_limit", 10)
    monkeypatch.setenv("EMBEDDING_PROVIDER", "none")
    for provider in ["GEMINI", "OPENAI", "ANTHROPIC", "MISTRAL", "GROQ", "DEEPSEEK", "XAI", "TOGETHER", "OPENROUTER", "COHERE", "CUSTOM"]:
        monkeypatch.delenv(f"{provider}_API_KEY", raising=False)
    monkeypatch.setenv("OLLAMA_ENABLED", "false")
    initialize()


@pytest.fixture
def client():
    with TestClient(app) as client:
        client.get("/api/workspace")
        yield client
