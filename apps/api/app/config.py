import os
from dataclasses import dataclass
from pathlib import Path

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

    @property
    def database(self) -> Path:
        return self.data_dir / "archive.db"

    @property
    def files(self) -> Path:
        return self.data_dir / "files"


settings = Settings()
