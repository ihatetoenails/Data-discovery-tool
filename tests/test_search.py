import pytest

from src.datacatalog import DataCatalog
from src.search import SearchEngine, collect_documents, search, load_engine


@pytest.fixture
def catalog():

    data = DataCatalog()

    source = {
        "source_id": "test_db",
        "source_type": "sqlite",
        "tables": [
            {
                "name": "Customer",
                "columns": [
                    {"name": "CustomerId", "type": "INTEGER"},
                    {"name": "Email", "type": "TEXT", "tags": ["email"]}
                ],
                "row_count": 10,
                "examples": []
            },
            {
                "name": "Employee",
                "columns": [
                    {"name": "EmployeeId", "type": "INTEGER"},
                    {"name": "Phone", "type": "TEXT", "tags": ["phone"]}
                ],
                "row_count": 5,
                "examples": []
            }
        ]
    }

    data.add_source(source)

    return data


def test_add_source(catalog):

    assert len(catalog.get_sources()) == 1


def test_get_schema(catalog):

    result = catalog.get_schema("Customer")

    assert result is not None
    assert result["name"] == "Customer"


def test_search_tables(catalog):

    catalog.build_indexes()

    result = catalog.search_tables("Customer")

    assert len(result) == 1


def test_search_columns(catalog):

    catalog.build_indexes()

    result = catalog.search_columns("Email")

    assert len(result) == 1


def test_missing_table(catalog):

    result = catalog.get_schema("Unknown")

    assert result is None


def test_collect_documents_keeps_source_and_columns(catalog):
    documents = collect_documents(catalog)

    assert len(documents) == 2
    assert documents[0]["source"] == "test_db"
    assert "Email" in documents[0]["columns"]
    assert "Customer" in documents[0]["text"]


def test_bm25_search_returns_ranked_json(catalog):
    engine = SearchEngine(catalog, use_semantic=False)
    result = engine.search("Customer Email", top_k=5, mode="bm25")

    assert result["query"] == "Customer Email"
    assert result["results"]
    assert result["results"][0]["table"] == "Customer"
    assert result["results"][0]["matched_by"] == ["bm25"]
    assert "score" in result["results"][0]
    assert "columns" in result["results"][0]


def test_empty_query_returns_empty_results(catalog):
    engine = SearchEngine(catalog, use_semantic=False)
    result = engine.search("   ", top_k=5, mode="bm25")

    assert result["results"] == []


def test_hybrid_search_marks_methods(catalog):
    engine = SearchEngine(catalog, use_semantic=True)
    result = engine.search("найди клиентов с почтой", top_k=5, mode="hybrid")

    assert result["results"]
    assert result["results"][0]["table"] == "Customer"
    assert "semantic" in result["results"][0]["matched_by"] or "bm25" in result["results"][0]["matched_by"]


def test_search_function_uses_project_catalog():
    load_engine("data/catalog.json", use_semantic=True)
    result = search("Найди таблицу с клиентами", top_k=5)

    assert result["query"] == "Найди таблицу с клиентами"
    assert "results" in result
    assert result["results"]
    assert result["results"][0]["source"]
    assert result["results"][0]["table"]
