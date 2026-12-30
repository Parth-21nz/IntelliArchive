"""Apply reviewed PostgreSQL migrations explicitly; never touches local SQLite data."""
import argparse
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
import psycopg
from app.config import settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Apply pending migrations; default lists their state.")
    args = parser.parse_args()
    if not settings.migration_database_url:
        raise SystemExit("Set MIGRATION_DATABASE_URL locally to the migration administrator connection.")
    try:
        with psycopg.connect(settings.migration_database_url, prepare_threshold=None) as db:
            exists = db.execute("SELECT to_regclass('intelliarchive.intelliarchive_migrations')").fetchone()[0]
            applied = dict(db.execute("SELECT version,checksum FROM intelliarchive.intelliarchive_migrations").fetchall()) if exists else {}
            for path in sorted((ROOT / "apps/api/migrations").glob("*.sql")):
                checksum = hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
                if path.stem in applied:
                    if applied[path.stem] != checksum:
                        raise RuntimeError(f"Applied migration changed: {path.name}. Add a new migration instead.")
                    print(f"Applied: {path.name}")
                    continue
                print(f"{'Applying' if args.apply else 'Pending'}: {path.name}")
                if args.apply:
                    with db.transaction():
                        db.execute(path.read_text(encoding="utf-8"), prepare=False)
                        db.execute("INSERT INTO intelliarchive.intelliarchive_migrations(version,checksum) VALUES (%s,%s)", (path.stem, checksum))
                    db.commit()
    except psycopg.Error as error:
        hints = {
            "42704": "A required database type or object is missing. Check extension availability and the pgvector schema.",
            "42501": "The migration login lacks a required privilege. Use the project's administrator connection.",
            "42883": "A required database function or operator is missing. Check extension versions and schemas.",
            "42P07": "A table already exists outside the migration history. Review existing objects before retrying.",
        }
        state = error.sqlstate
        label = f" (SQLSTATE {state})" if state and len(state) == 5 and state.isalnum() else ""
        hint = hints.get(state, "Check project extensions, database connectivity, and migration-role privileges.")
        raise SystemExit(f"Migration failed{label}. {hint} Connection credentials were not printed.") from None


if __name__ == "__main__":
    main()
