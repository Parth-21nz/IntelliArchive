"""Read-only cloud readiness check; never prints credentials or modifies cloud data."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))

import httpx
import psycopg
from app import storage
from app.config import settings
from app.db import connect, initialize


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Validate local configuration without network requests.")
    args = parser.parse_args()
    try:
        settings.validate()
        if settings.auth_mode != "supabase" or settings.storage_backend != "supabase" or not settings.postgres:
            print("Cloud mode is not fully enabled. Existing local mode is unchanged. See apps/api/.env.cloud.example for settings.")
            return
        if args.offline:
            print("Cloud configuration has the required shape. No network requests made; credentials have not been verified.")
            return
        initialize()
        initialize(system=True)
        print("API and worker roles can read the migration version.")
        with connect() as db:
            for table in ("documents", "provider_credentials", "demo_usage"):
                if db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] != 0:
                    raise RuntimeError("The API can see account records without an owner. Review the database role and RLS policies.")
        print("Personal-key encryption secret configured." if settings.credential_encryption_key else "Personal key saving is disabled. Run scripts/configure_key_store.py and restart the services to enable it.")
        response = httpx.get(f"{settings.supabase_url}/auth/v1/.well-known/jwks.json", timeout=15)
        response.raise_for_status()
        if not any(key.get("kty") in {"EC", "RSA"} for key in response.json().get("keys", [])):
            raise RuntimeError("No asymmetric JWT signing key was found. Configure ES256 or RS256 signing in Supabase Auth.")
        bucket = storage.request("GET", f"bucket/{settings.storage_bucket}").json()
        if bucket.get("public") is not False:
            raise RuntimeError("The notes bucket must be private.")
        print("Ownerless access is blocked, an asymmetric signing key is available, and the notes bucket is private.")
        print("Verify that two accounts can only see their own notes and that processing resumes after a worker restart.")
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (httpx.HTTPError, psycopg.Error, storage.StorageError, ValueError, KeyError, TypeError):
        raise SystemExit("Cloud readiness check failed. Check local credentials, migration privileges, project connectivity, and the private bucket. No credentials were printed.") from None


if __name__ == "__main__":
    main()
