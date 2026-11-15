import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import initialize
from app.main import app


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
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
