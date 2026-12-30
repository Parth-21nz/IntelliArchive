import math
import re
from collections import Counter

STOP_WORDS = set("a an the is are was were be been being of in on at for to and or with from by as it its this that these those what which who how why when where do does did can could would should will please tell me about explain summarize notes note my your again simpler simple terms".split())


def tokenize(text: str) -> list[str]:
    # Unicode letters/digits; this baseline still favors whitespace-delimited languages.
    return [word for word in re.findall(r"\w+", text.lower()) if word not in STOP_WORDS and len(word) > 1]


def example_topic(query: str) -> list[str]:
    """Remove question framing only for explicit requests for examples."""
    match = re.search(r"\bexamples?\s+of\s+(.+)", query, re.I)
    if not match:
        return []
    topic = re.split(r"\s+from\s+(?:this|the|my)\s+(?:pdf|notes|document)\b", match[1], flags=re.I)[0]
    return tokenize(topic)


def matching_list(query: str, text: str) -> bool:
    """Prefer a list headed by the requested topic over a title-only slide."""
    topic = example_topic(query)
    if not topic or "•" not in text:
        return False
    title, *items = text.split("•")
    # A definition slide can repeat the same title but contain long paragraphs.
    if len(items) < 2 or sum(0 < len(item.split()) <= 12 for item in items) <= len(items) / 2:
        return False
    heading = tokenize(title)
    if not heading or heading[:-1] != topic[:-1]:
        return False
    return heading[-1] in {topic[-1], topic[-1] + "s"} or heading[-1] + "s" == topic[-1]


def bm25(query: str, texts: list[str]) -> list[float]:
    tokens = [tokenize(text) for text in texts]
    if not tokens:
        return []
    frequencies = Counter(word for words in tokens for word in set(words))
    average = sum(map(len, tokens)) / len(tokens) or 1
    scores = []
    for words in tokens:
        counts = Counter(words)
        score = 0.0
        for term in set(tokenize(query)):
            tf = counts[term]
            df = frequencies[term]
            idf = math.log(1 + (len(tokens) - df + 0.5) / (df + 0.5))
            score += idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * len(words) / average))
        scores.append(score)
    return scores


def cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    denominator = math.sqrt(sum(x*x for x in left) * sum(x*x for x in right))
    return sum(a*b for a, b in zip(left, right)) / denominator if denominator else 0.0


def rank(query: str, chunks: list[dict], query_vector: list[float] | None = None, limit: int = 6) -> list[dict]:
    lexical = bm25(query, [chunk["text"] for chunk in chunks])
    lexical_order = sorted((i for i in range(len(chunks)) if lexical[i] > 0), key=lambda i: lexical[i], reverse=True)
    scores = {i: 1 / (60 + position) for position, i in enumerate(lexical_order, 1)}
    if query_vector:
        semantic = [(i, cosine(query_vector, chunk.get("vector") or [])) for i, chunk in enumerate(chunks)]
        semantic_order = sorted(((i, score) for i, score in semantic if score > 0), key=lambda item: item[1], reverse=True)[:20]
        for position, (index, _) in enumerate(semantic_order, 1):
            scores[index] = scores.get(index, 0) + 1 / (60 + position)
    ordered = sorted(scores, key=lambda i: scores[i], reverse=True)
    return [{**chunks[i], "retrieval_score": round(scores[i], 6)} for i in ordered[:limit]]
