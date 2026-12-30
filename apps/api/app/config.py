import base64
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

API_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(API_ROOT / ".env")


@dataclass
class Settings:
    data_dir: Path = Path(os.getenv("DATA_DIR", str(API_ROOT / "data"))).resolve()
    web_origin: str = os.getenv("WEB_ORIGIN", "http://127.0.0.1:3000")
    cookie_secure: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true"
    upload_limit: int = 10 * 1024 * 1024
    max_pages: int = 200
    max_chars: int = 500_000
    max_documents: int = 50
    lease_seconds: int = 600
    auth_mode: str = os.getenv("AUTH_MODE", "local")
    storage_backend: str = os.getenv("STORAGE_BACKEND", "local")
    database_url: str = field(default=os.getenv("DATABASE_URL", ""), repr=False)
    worker_database_url: str = field(default=os.getenv("WORKER_DATABASE_URL", ""), repr=False)
    migration_database_url: str = field(default=os.getenv("MIGRATION_DATABASE_URL", ""), repr=False)
    supabase_url: str = os.getenv("SUPABASE_URL", "").rstrip("/")
    supabase_publishable_key: str = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    supabase_storage_key: str = field(default=os.getenv("SUPABASE_STORAGE_KEY", ""), repr=False)
    storage_bucket: str = os.getenv("SUPABASE_STORAGE_BUCKET", "notes")
    app_env: str = os.getenv("APP_ENV", "development")
    credential_encryption_key: str = field(default=os.getenv("CREDENTIAL_ENCRYPTION_KEY", ""), repr=False)
    demo_chat_daily_limit: int = int(os.getenv("DEMO_CHAT_DAILY_LIMIT", "10"))

    @property
    def postgres(self) -> bool:
        return bool(self.database_url or self.worker_database_url)

    def validate(self):
        if self.demo_chat_daily_limit < 0:
            raise RuntimeError("DEMO_CHAT_DAILY_LIMIT must be zero or greater.")
        if self.credential_encryption_key:
            from cryptography.fernet import Fernet
            try:
                Fernet(self.credential_encryption_key)
            except (ValueError, TypeError):
                raise RuntimeError("CREDENTIAL_ENCRYPTION_KEY must be a generated Fernet key.") from None
        if self.auth_mode not in {"local", "supabase"} or self.storage_backend not in {"local", "supabase"}:
            raise RuntimeError("AUTH_MODE and STORAGE_BACKEND must be local or supabase.")
        if self.auth_mode == "supabase" or self.storage_backend == "supabase":
            url = urlparse(self.supabase_url)
            if url.scheme != "https" or not url.hostname or url.username or url.query or url.fragment or url.path:
                raise RuntimeError("SUPABASE_URL must be an HTTPS project origin without a path or credentials.")
        if self.auth_mode == "supabase" and key_kind(self.supabase_publishable_key) != "public":
            raise RuntimeError("SUPABASE_PUBLISHABLE_KEY must be a publishable or legacy anon key, never a secret/service-role key.")
        if self.storage_backend == "supabase" and key_kind(self.supabase_storage_key) != "secret":
            raise RuntimeError("SUPABASE_STORAGE_KEY must be a backend secret or legacy service-role key.")
        if not self.storage_bucket or not all(c.isalnum() or c in "-_" for c in self.storage_bucket):
            raise RuntimeError("SUPABASE_STORAGE_BUCKET must contain only letters, numbers, underscores, or hyphens.")
        for value in (self.database_url, self.worker_database_url):
            if value and not value.startswith(("postgresql://", "postgres://")):
                raise RuntimeError("Database connections must use PostgreSQL URLs.")
        if self.postgres and self.auth_mode != "supabase":
            raise RuntimeError("PostgreSQL mode requires AUTH_MODE=supabase.")
        if self.app_env == "production":
            if self.auth_mode != "supabase" or self.storage_backend != "supabase" or not self.postgres:
                raise RuntimeError("Production requires Supabase authentication, private Storage, and PostgreSQL.")
            if urlparse(self.web_origin).scheme != "https":
                raise RuntimeError("WEB_ORIGIN must use HTTPS in production.")

    @property
    def database(self) -> Path:
        return self.data_dir / "archive.db"

    @property
    def files(self) -> Path:
        return self.data_dir / "files"


def key_kind(value):
    """Classify configuration to prevent publishing a secret; this does not verify JWTs."""
    if value.startswith("sb_publishable_"):
        return "public"
    if value.startswith("sb_secret_"):
        return "secret"
    try:
        header, payload, signature = value.split(".")
        role = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["role"]
        return {"anon": "public", "service_role": "secret"}.get(role)
    except (ValueError, KeyError, TypeError, UnicodeError):
        return None


settings = Settings()
