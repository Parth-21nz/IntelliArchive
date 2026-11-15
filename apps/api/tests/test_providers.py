import json

import httpx
import pytest

from app import providers as module
from app.providers import ProviderError, generate

ANSWER = {"answer": "Deadlock has four conditions. [S1]", "source_ids": ["S1"], "insufficient": False}
SOURCES = [{"name": "notes.txt", "page": 2, "text": "Deadlock needs four conditions."}]


@pytest.mark.parametrize("provider_id", ["gemini", "openai", "anthropic", "mistral", "groq", "deepseek", "xai", "together", "openrouter", "cohere", "custom", "ollama"])
def test_provider_request_and_response_contract(provider_id, monkeypatch):
    monkeypatch.setenv(f"{provider_id.upper()}_API_KEY", "private-test-key")
    monkeypatch.setenv("OLLAMA_ENABLED", "true")
    monkeypatch.setenv("CUSTOM_MODEL", "my-model")
    monkeypatch.setenv("CUSTOM_BASE_URL", "https://models.example/v1")
    calls = []

    def fake_post(url, headers, payload):
        calls.append((url, headers, payload))
        raw = json.dumps(ANSWER)
        if provider_id == "gemini":
            return {"candidates": [{"content": {"parts": [{"text": raw}]}}]}
        if provider_id == "anthropic":
            return {"content": [{"type": "text", "text": raw}]}
        if provider_id == "cohere":
            return {"message": {"content": [{"type": "text", "text": raw}]}}
        if provider_id == "ollama":
            return {"message": {"content": raw}}
        return {"choices": [{"message": {"content": f"```json\n{raw}\n```"}}]}

    monkeypatch.setattr(module, "post", fake_post)
    assert generate(provider_id, "What is deadlock?", SOURCES, []) == ANSWER
    url, headers, payload = calls[0]
    assert "private-test-key" not in url
    assert "notes.txt" in json.dumps(payload)
    if provider_id == "gemini":
        assert headers["x-goog-api-key"] == "private-test-key"
        assert payload["generationConfig"]["responseJsonSchema"] == module.ANSWER_SCHEMA
    elif provider_id == "anthropic":
        assert "system" in payload and "anthropic-version" in headers


def test_provider_errors_do_not_expose_keys_or_bodies(monkeypatch):
    def fake_client_post(self, url, **kwargs):
        return httpx.Response(401, json={"error": "secret-key private note content"}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx.Client, "post", fake_client_post)
    with pytest.raises(ProviderError) as error:
        module.post("https://models.example", {}, {})
    assert "secret-key" not in str(error.value) and "private note" not in str(error.value)


@pytest.mark.parametrize("provider_id", ["gemini", "openai", "ollama"])
def test_embedding_contract(provider_id, monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", provider_id)
    monkeypatch.setenv(f"{provider_id.upper()}_API_KEY", "test-key")
    monkeypatch.setenv("OLLAMA_ENABLED", "true")
    vector = [0.1] * 768
    def fake_post(url, headers, payload):
        if provider_id == "gemini":
            assert payload["requests"][0]["taskType"] == "RETRIEVAL_QUERY"
            return {"embeddings": [{"values": vector}]}
        if provider_id == "openai":
            return {"data": [{"index": 0, "embedding": vector}]}
        return {"embeddings": [vector]}
    monkeypatch.setattr(module, "post", fake_post)
    assert module.embed(["a query"], query=True) == [vector]


def test_nonfinite_embedding_rejected(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    monkeypatch.setattr(module, "post", lambda *args: {"embeddings": [{"values": [float("nan")] * 768}]})
    with pytest.raises(ProviderError, match="invalid vectors"):
        module.embed(["query"])


def test_temporary_failure_retries_same_request(monkeypatch):
    calls, delays = [], []
    def fake_post(self, url, **kwargs):
        calls.append((url, kwargs))
        return httpx.Response(503 if len(calls) < 3 else 200, json={"ok": True})
    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setattr(module.time, "sleep", delays.append)
    assert module.post("https://models.example", {"Authorization": "Bearer private-test-key"}, {"question": "public"}) == {"ok": True}
    assert len(calls) == 3 and calls[0] == calls[1] == calls[2]
    assert delays == [1, 2]


def test_overload_retries_are_bounded_and_explained(monkeypatch):
    calls = []
    def fake_post(self, url, **kwargs):
        calls.append(url)
        return httpx.Response(503, json={"error": "secret-key private note content"})
    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    with pytest.raises(ProviderError, match="overloaded after retries") as error:
        module.post("https://models.example", {}, {})
    assert len(calls) == 3
    assert "secret-key" not in str(error.value)


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429])
def test_permanent_or_quota_failure_is_not_retried(status, monkeypatch):
    calls = []
    def fake_post(self, url, **kwargs):
        calls.append(url)
        return httpx.Response(status, json={})
    monkeypatch.setattr(httpx.Client, "post", fake_post)
    with pytest.raises(ProviderError):
        module.post("https://models.example", {}, {})
    assert len(calls) == 1


def test_network_timeout_is_not_retried(monkeypatch):
    calls = []
    def fake_post(self, url, **kwargs):
        calls.append(url)
        raise httpx.ReadTimeout("secret-key must not escape")
    monkeypatch.setattr(httpx.Client, "post", fake_post)
    with pytest.raises(ProviderError, match="timed out") as error:
        module.post("https://models.example", {}, {})
    assert len(calls) == 1 and "secret-key" not in str(error.value)


@pytest.mark.parametrize("model,override,expected", [
    ("gemini-3.8-flash", None, {"thinkingLevel": "low"}),
    ("gemini-2.5-flash", None, None),
    ("gemini-3.8-flash", "high", {"thinkingLevel": "high"}),
    ("gemini-3.8-flash", "", None),
])
def test_gemini_thinking_configuration_is_model_aware(model, override, expected, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", model)
    if override is None:
        monkeypatch.delenv("GEMINI_THINKING_LEVEL", raising=False)
    else:
        monkeypatch.setenv("GEMINI_THINKING_LEVEL", override)
    def fake_post(url, headers, payload):
        assert payload["generationConfig"].get("thinkingConfig") == expected
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(ANSWER)}]}}]}
    monkeypatch.setattr(module, "post", fake_post)
    assert generate("gemini", "What is deadlock?", SOURCES, []) == ANSWER
