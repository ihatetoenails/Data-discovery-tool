import pytest

from src.search import SearchEngine
from src.search.hybrid_search import HybridSearch


class FakeSemanticSearch:

    def __init__(self, documents):
        self.documents = documents

    def search(self, query, top_k=10):
        results = []

        for document in self.documents[:top_k]:
            results.append({
                "source": document["source"],
                "table": document["table"],
                "columns": document["columns"],
                "score": 0.9,
                "matched_by": ["semantic"]
            })

        return results


@pytest.fixture
def engine():
    sources = [
        {
            "source_id": "test_db",
            "source_type": "sqlite",
            "tables": [
                {
                    "name": "Customer",
                    "columns": [
                        {"name": "CustomerId", "type": "INTEGER"},
                        {"name": "Email", "type": "TEXT"}
                    ]
                },
                {
                    "name": "Employee",
                    "columns": [
                        {"name": "EmployeeId", "type": "INTEGER"}
                    ]
                }
            ]
        }
    ]

    search_engine = SearchEngine(sources)

    search_engine.semantic = FakeSemanticSearch(
        search_engine.documents
    )

    search_engine.hybrid = HybridSearch(
        search_engine.bm25,
        search_engine.semantic
    )

    return search_engine


def test_bm25_search(engine):
    result = engine.search("Customer", method="bm25")

    assert "query" in result
    assert "results" in result
    assert len(result["results"]) > 0


def test_semantic_search(engine):
    result = engine.search("клиенты", method="semantic")

    assert len(result["results"]) > 0


def test_hybrid_search(engine):
    result = engine.search("Customer", method="hybrid")

    assert len(result["results"]) > 0


def test_empty_query(engine):
    with pytest.raises(ValueError):
        engine.search("")


def test_invalid_method(engine):
    with pytest.raises(ValueError):
        engine.search("Customer", method="unknown")


def test_invalid_top_k(engine):
    with pytest.raises(ValueError):
        engine.search("Customer", top_k=0)


def test_hybrid_removes_duplicates(engine):
    result = engine.search("Customer", method="hybrid")

    keys = [
        (item["source"], item["table"])
        for item in result["results"]
    ]

    assert len(keys) == len(set(keys))