"""SQLite's inspectable baseline and PostgreSQL's permission-filtered native search."""
import json

from .config import settings
from .performance import stage
from .db import connect
from .providers import embed, embedding_fingerprint
from .retrieval import example_topic, matching_list, rank
from . import credentials

SCOPE = "d.owner=? AND d.status='ready' AND (CAST(? AS text) IS NULL OR d.subject_id=?)"
FIELDS = "c.id,c.document_id,c.page,c.position,c.text,d.name,d.subject_id"


def retrieve(owner_id, subject_id, query, *, overview=False):
    keywords = " ".join(example_topic(query)) or query
    fingerprint = embedding_fingerprint()
    scope = (owner_id, subject_id, subject_id)
    with connect(owner_id) as db:
        if overview and settings.postgres:
            return [dict(row) for row in db.execute(f"""
                SELECT * FROM (SELECT {FIELDS}, row_number() OVER (PARTITION BY d.id ORDER BY c.page,c.position) AS depth,
                    d.created_at FROM chunks c JOIN documents d ON d.id=c.document_id WHERE {SCOPE}) sampled
                ORDER BY depth,created_at,page,position LIMIT 6""", scope)]
        if not settings.postgres:
            chunks = [dict(row) for row in db.execute(f"SELECT c.*,d.name,d.subject_id,d.embedding_model FROM chunks c JOIN documents d ON d.id=c.document_id WHERE {SCOPE} ORDER BY d.created_at,c.page,c.position", scope)]
            if overview:
                groups = {}
                for chunk in chunks:
                    groups.setdefault(chunk["document_id"], []).append(chunk)
                return [group[depth] for depth in range(6) for group in groups.values() if depth < len(group)][:6]
            compatible = fingerprint != "none" and any(chunk["embedding_model"] == fingerprint and chunk["embedding"] for chunk in chunks)
        else:
            compatible = fingerprint != "none" and bool(db.execute(f"SELECT 1 FROM chunks c JOIN documents d ON d.id=c.document_id WHERE {SCOPE} AND d.embedding_model=? AND c.embedding_vector IS NOT NULL LIMIT 1", (*scope, fingerprint)).fetchone())
    if compatible:
        embedding_provider = fingerprint.split(":", 1)[0]
        personal = credentials.load(owner_id, embedding_provider) if embedding_provider in {"gemini", "openai"} else None
        stage("Query embedding")
        query_vector = (embed([query], query=True, api_key=personal["key"]) if personal else embed([query], query=True))[0]
        stage("Search notes")
    else:
        query_vector = None
    if not settings.postgres:
        for chunk in chunks:
            chunk["vector"] = json.loads(chunk["embedding"]) if compatible and chunk["embedding_model"] == fingerprint and chunk["embedding"] else None
        matches = rank(keywords, chunks, query_vector, limit=40)
        return sorted(matches, key=lambda row: not matching_list(query, row["text"]))[:6]
    with connect(owner_id) as db:
        # Filtering occurs in both candidate lists, not after cross-user retrieval.
        keyword_sql = f"""SELECT c.id,ts_rank_cd(c.search_vector,websearch_to_tsquery('english',?)) AS score
            FROM chunks c JOIN documents d ON d.id=c.document_id WHERE {SCOPE}
            AND c.search_vector @@ websearch_to_tsquery('english',?) ORDER BY score DESC,c.id LIMIT 40"""
        keyword = db.execute(keyword_sql, (keywords, *scope, keywords)).fetchall()
        scores = {row["id"]: 1/(60+position) for position,row in enumerate(keyword,1)}
        if query_vector:
            db.execute("SET LOCAL hnsw.iterative_scan = 'strict_order'")
            semantic = db.execute(f"""SELECT c.id,c.embedding_vector <=> CAST(? AS vector) AS distance
                FROM chunks c JOIN documents d ON d.id=c.document_id WHERE {SCOPE}
                AND d.embedding_model=? AND c.embedding_vector IS NOT NULL
                ORDER BY c.embedding_vector <=> CAST(? AS vector) LIMIT 40""",
                (json.dumps(query_vector), *scope, fingerprint, json.dumps(query_vector))).fetchall()
            for position, row in enumerate(semantic, 1):
                if row["distance"] < 1:
                    scores[row["id"]] = scores.get(row["id"],0) + 1/(60+position)
        ids = sorted(scores, key=scores.get, reverse=True)[:6]
        if not ids:
            return []
        rows = db.execute(f"SELECT {FIELDS} FROM chunks c JOIN documents d ON d.id=c.document_id WHERE {SCOPE} AND c.id = ANY(?)", (*scope, ids)).fetchall()
        indexed = {row["id"]: dict(row) for row in rows}
        matches = [indexed[id] for id in ids if id in indexed]
        return sorted(matches, key=lambda row: not matching_list(query, row["text"]))
