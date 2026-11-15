"""Check a configured provider with public sample text; never read private documents."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
# Load the backend .env before inspecting provider configuration.
from app import config  # noqa: E402,F401
from app.providers import ProviderError, generate, providers  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", default="gemini", choices=[name for name in providers() if name != "evidence"])
    parser.add_argument("--model", help="Test this model for this invocation only; does not edit .env.")
    parser.add_argument("--sample-notes", action="store_true", help="Use the included public study notes to test a full retrieval prompt.")
    args = parser.parse_args()
    if args.model:
        os.environ[f"{args.provider.upper()}_MODEL"] = args.model
    provider = providers()[args.provider]
    print(json.dumps({"provider": provider.name, "model": provider.model, "configured": provider.available}), flush=True)
    if not provider.available:
        print("Configure this provider in apps/api/.env first.")
        return 1
    started = time.monotonic()
    try:
        question = "What are the four conditions for deadlock?"
        sources = [{
            "name": "public-diagnostic.txt", "page": 1,
            "text": "Deadlock requires mutual exclusion, hold and wait, no preemption, and circular wait.",
        }]
        if args.sample_notes:
            from app.ingestion import chunk_pages, extract_pages
            from app.retrieval import rank
            chunks = []
            for path in sorted((ROOT / "examples").glob("*.md")):
                chunks.extend({**chunk, "name": path.name} for chunk in chunk_pages(extract_pages(path.read_bytes(), "md")))
            sources = rank(question, chunks)
        answer = generate(args.provider, question, sources, [])
        ids = set(answer["source_ids"])
        valid = bool(ids) and ids <= {f"S{i}" for i in range(1, len(sources) + 1)} and all(f"[{sid}]" in answer["answer"] for sid in ids) and not answer["insufficient"]
        print(json.dumps({"status": "ok" if valid else "invalid_citation", "seconds": round(time.monotonic() - started, 2),
                          "valid_citation": valid, "private_documents_sent": False}), flush=True)
        return 0 if valid else 1
    except ProviderError as exc:
        print(json.dumps({"status": "failed", "detail": str(exc), "private_documents_sent": False}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
