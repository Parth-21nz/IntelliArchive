"""Create the account-key encryption secret once without displaying it."""
from pathlib import Path
from cryptography.fernet import Fernet
from dotenv import dotenv_values, set_key


def main():
    path = Path(__file__).resolve().parents[1] / "apps/api/.env"
    if not path.exists():
        raise SystemExit("Create apps/api/.env from the example first.")
    existing = dotenv_values(path).get("CREDENTIAL_ENCRYPTION_KEY")
    if existing:
        try:
            Fernet(existing)
        except (ValueError, TypeError):
            raise SystemExit("The configured encryption secret is invalid. It was not replaced; restore the correct secret before accessing saved keys.") from None
        print("An encryption secret is already configured; it was not changed.")
        return
    set_key(path, "CREDENTIAL_ENCRYPTION_KEY", Fernet.generate_key().decode(), quote_mode="always")
    print("Configured the account-key encryption secret in the ignored backend .env. Back it up privately; use the same secret for API and worker services.")


if __name__ == "__main__":
    main()
