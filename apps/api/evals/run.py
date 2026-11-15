"""A small, reproducible retrieval smoke evaluation; no model calls or private DB access."""
import argparse
import json
from pathlib import Path
import sys
import time

API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))
from app.ingestion import chunk_pages, extract_pages
from app.retrieval import rank


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=Path, default=Path(__file__).with_name("questions.json"))
    parser.add_argument("--notes", type=Path, default=API_ROOT.parents[1] / "examples")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    chunks = []
    for path in sorted(args.notes.glob("*.md")):
        for index, chunk in enumerate(chunk_pages(extract_pages(path.read_bytes(), "md"))):
            chunks.append({**chunk, "id": f"{path.name}:{index}", "name": path.name})
    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    results = []
    for row in questions:
        started = time.perf_counter()
        retrieved = rank(row["question"], chunks, limit=3)
        found = any(source["name"] == row["document"] and row.get("evidence", "").lower() in source["text"].lower() for source in retrieved)
        results.append({"question": row["question"], "expected_document": row["document"],
                        "passage_hit_at_3": found if row["document"] else None,
                        "empty_retrieval": not retrieved,
                        "retrieved": [source["id"] for source in retrieved],
                        "retrieval_ms": round((time.perf_counter() - started) * 1000, 3)})
    answerable = [row for row in results if row["expected_document"]]
    absent = [row for row in results if not row["expected_document"]]
    report = {"label": "synthetic smoke set, keyword retrieval only; not held-out or a generation-quality benchmark",
              "questions": len(results), "answerable": len(answerable),
              "passage_hit_at_3": sum(row["passage_hit_at_3"] for row in answerable) / len(answerable),
              "empty_retrieval_on_absent": sum(row["empty_retrieval"] for row in absent) / len(absent),
              "results": results}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "results"}, indent=2))


if __name__ == "__main__":
    main()
