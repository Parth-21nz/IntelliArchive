"""Owner-bound encrypted credentials, never cached or substituted into process env."""
import json
import os
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from .config import settings
from .db import connect
from .providers import ProviderError, providers

KEY_PROVIDERS = frozenset({"gemini", "openai", "anthropic", "mistral", "groq", "deepseek", "xai", "together", "openrouter", "cohere", "custom"})


def cipher():
    if not settings.credential_encryption_key:
        raise ProviderError("Personal key storage is not configured. The administrator must configure its encryption secret.")
    try:
        return Fernet(settings.credential_encryption_key)
    except (ValueError, TypeError):
        raise ProviderError("Personal key storage is unavailable. Ask the administrator to check its encryption secret.") from None


def save(owner_id, provider_id, key, model):
    provider = providers().get(provider_id)
    if provider_id not in KEY_PROVIDERS or not provider or not provider.base_url:
        raise HTTPException(400, "Personal keys are not supported for this endpoint.")
    if not isinstance(key, str) or not 8 <= len(key) <= 4096 or any(ord(c) < 33 or ord(c) > 126 for c in key):
        raise HTTPException(422, "Enter an API key between 8 and 4096 characters, without spaces or line breaks.")
    model = model or provider.model
    if not isinstance(model, str) or not model.strip() or len(model) > 200 or any(ord(c) < 32 for c in model):
        raise HTTPException(422, "Enter a valid model ID up to 200 characters.")
    payload = json.dumps({"owner": owner_id, "provider": provider_id, "key": key}).encode()
    encrypted = cipher().encrypt(payload).decode("ascii")
    with connect(owner_id) as db:
        db.execute("INSERT INTO provider_credentials (owner,provider,ciphertext,model,last_four,updated_at) VALUES (?,?,?,?,?,?) ON CONFLICT(owner,provider) DO UPDATE SET ciphertext=excluded.ciphertext,model=excluded.model,last_four=excluded.last_four,updated_at=excluded.updated_at",
                   (owner_id, provider_id, encrypted, model.strip(), key[-4:], time.time()))


def load(owner_id, provider_id, *, system=False):
    with connect(owner_id, system=system) as db:
        row = db.execute("SELECT ciphertext,model FROM provider_credentials WHERE owner=? AND provider=?", (owner_id, provider_id)).fetchone()
    if not row:
        return None
    try:
        payload = json.loads(cipher().decrypt(row["ciphertext"].encode("ascii")))
        if payload["owner"] != owner_id or payload["provider"] != provider_id or not isinstance(payload["key"], str):
            raise ValueError()
        return {"key": payload["key"], "model": row["model"]}
    except (InvalidToken, ValueError, TypeError, KeyError, UnicodeError):
        raise ProviderError("Your saved API key could not be opened. Remove it and save it again, or ask the administrator to restore the encryption secret.") from None


def remove(owner_id, provider_id):
    with connect(owner_id) as db:
        db.execute("DELETE FROM provider_credentials WHERE owner=? AND provider=?", (owner_id, provider_id))


def catalog(owner_id):
    with connect(owner_id) as db:
        saved = {row["provider"]: dict(row) for row in db.execute("SELECT provider,model,last_four,updated_at FROM provider_credentials WHERE owner=?", (owner_id,))}
    result = []
    for p in providers().values():
        personal = saved.get(p.id)
        local = p.kind in {"evidence", "ollama"}
        demo = not local and p.available and settings.demo_chat_daily_limit > 0
        result.append({"id": p.id, "name": p.name, "model": personal["model"] if personal else p.model,
                       "demo_model": p.model, "available": bool(personal or demo or (local and p.available)),
                       "personal_key": bool(personal), "demo_available": demo, "local_available": local and p.available,
                       "key_supported": p.id in KEY_PROVIDERS and bool(p.base_url),
                       "key_last_four": personal["last_four"] if personal else None})
    preferred = os.getenv("AI_PROVIDER", "gemini")
    selected = next((p for p in result if p["id"] == preferred and p["personal_key"]), None)
    if not selected:
        selected = next((p for p in result if p["personal_key"]), None)
    if not selected:
        selected = next((p for p in result if p["id"] == preferred and p["available"]), next(p for p in result if p["id"] == "evidence"))
    return result, selected["id"], "personal" if selected["personal_key"] else "demo" if selected["demo_available"] else "auto"


def resolve(owner_id, provider_id, source):
    p = providers().get(provider_id)
    if not p:
        raise HTTPException(400, "Choose an available provider.")
    if p.kind in {"evidence", "ollama"}:
        if not p.available or source == "personal":
            raise HTTPException(400, "This local provider is unavailable.")
        return p, "local"
    if source != "demo":
        saved = load(owner_id, provider_id)
        if saved:
            return replace(p, model=saved["model"], api_key_override=saved["key"]), "personal"
        if source == "personal":
            raise HTTPException(400, "Save your API key in Models & API keys first.")
    if not p.available or settings.demo_chat_daily_limit == 0:
        raise HTTPException(400, "Demo access is unavailable. Add your own API key in Models & API keys.")
    return p, "demo"


def demo_usage(owner_id):
    today = datetime.now(timezone.utc).date()
    with connect(owner_id) as db:
        row = db.execute("SELECT questions FROM demo_usage WHERE owner=? AND day=?", (owner_id, today.isoformat())).fetchone()
    used = row["questions"] if row else 0
    return {"limit": settings.demo_chat_daily_limit, "used": used, "remaining": max(0, settings.demo_chat_daily_limit-used),
            "resets_at": datetime.combine(today+timedelta(days=1), datetime.min.time(), timezone.utc).timestamp()}


def reserve_demo(owner_id):
    day = datetime.now(timezone.utc).date().isoformat()
    with connect(owner_id) as db:
        db.execute("BEGIN IMMEDIATE")
        result = db.execute("INSERT INTO demo_usage (owner,day,questions) VALUES (?,?,1) ON CONFLICT(owner,day) DO UPDATE SET questions=demo_usage.questions+1 WHERE demo_usage.questions < ? RETURNING questions",
                            (owner_id, day, settings.demo_chat_daily_limit)).fetchone()
        if not result:
            raise HTTPException(429, "Daily demo limit reached. Use your own API key or try again after 00:00 UTC.")
