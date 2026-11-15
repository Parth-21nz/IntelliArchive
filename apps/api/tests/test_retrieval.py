from app.retrieval import cosine, rank


def test_semantic_retrieval_recovers_paraphrase_without_keyword_overlap():
    chunks = [{"text": "deadlock", "vector": [1, 0]}, {"text": "transaction", "vector": [0, 1]}]
    assert rank("circular dependency", chunks) == []
    assert rank("circular dependency", chunks, query_vector=[1, 0])[0]["text"] == "deadlock"


def test_vectors_of_different_dimensions_are_not_compared():
    assert cosine([1, 0], [1, 0, 0]) == 0
    assert cosine([0, 0], [0, 0]) == 0
