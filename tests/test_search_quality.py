from evaluate_search import K, average, evaluate_mode
from search_eval_queries import EVAL_QUERIES
from src.search import load_engine


def test_eval_queries_are_prepared():
    assert len(EVAL_QUERIES) >= 15

    for item in EVAL_QUERIES:
        assert item["query"]
        assert item["relevant"]


def test_three_modes_can_be_compared():
    engine = load_engine("data/catalog.json", use_semantic=True)
    scores = {}

    for mode in ("bm25", "semantic", "hybrid"):
        rows = evaluate_mode(engine, mode)
        scores[mode] = {
            "precision": average(rows, "precision"),
            "recall": average(rows, "recall")
        }

        assert len(rows) == len(EVAL_QUERIES)
        assert 0 <= scores[mode]["precision"] <= 1
        assert 0 <= scores[mode]["recall"] <= 1

    hybrid_tables = [
        item["table"]
        for item in engine.search("Найди таблицу с клиентами", top_k=K, mode="hybrid")["results"]
    ]
    bm25_tables = [
        item["table"]
        for item in engine.search("Найди таблицу с клиентами", top_k=K, mode="bm25")["results"]
    ]

    assert hybrid_tables
    assert bm25_tables
