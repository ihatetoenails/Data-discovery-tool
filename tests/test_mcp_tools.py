import pytest

pytest.importorskip("mcp")

from src.mcp import server as mcp_server


@pytest.fixture(autouse=True)
def sample_catalog(monkeypatch):

    mcp_server.catalog.sources = []

    mcp_server.catalog.add_source({
        "source_id": "sample_db",
        "source_type": "sqlite",
        "tables": [
            {
                "name": "Customer",
                "columns": [
                    {
                        "name": "CustomerId",
                        "type": "INTEGER",
                        "tags": []
                    },
                    {
                        "name": "Email",
                        "type": "TEXT",
                        "tags": ["email"]
                    }
                ],
                "row_count": 12,
                "examples": [
                    {
                        "Email": "private@example.test"
                    }
                ]
            }
        ]
    })

    # Подменяем поиск тестовой функцией.
    monkeypatch.setattr(
        mcp_server,
        "project_search",
        lambda query, top_k=10: {
            "query": query,
            "results": [
                {
                    "source": "sample_db",
                    "table": "Customer",
                    "columns": [
                        "CustomerId",
                        "Email"
                    ],
                    "score": 0.5,
                    "matched_by": [
                        "bm25",
                        "semantic"
                    ]
                }
            ][:top_k]
        }
    )


def test_list_sources_returns_catalog_data():

    result = mcp_server.list_sources()

    assert result == {
        "sources": [
            {
                "source_id": "sample_db",
                "source_type": "sqlite",
                "tables_count": 1
            }
        ]
    }


def test_search_uses_project_hybrid_search():

    result = mcp_server.search_tables(
        "клиенты",
        5
    )

    assert result["results"][0]["matched_by"] == [
        "bm25",
        "semantic"
    ]


@pytest.mark.parametrize(
    "query",
    ["", "   ", None]
)
def test_search_rejects_empty_query(query):

    result = mcp_server.search_tables(query)

    assert "error" in result


@pytest.mark.parametrize(
    "top_k",
    [0, 51, -1, 1.5, True, "10"]
)
def test_search_rejects_invalid_top_k(top_k):

    result = mcp_server.search_tables(
        "клиенты",
        top_k
    )

    assert "error" in result


def test_search_accepts_boundary_top_k_values():

    assert "results" in mcp_server.search_tables(
        "клиенты",
        1
    )

    assert "results" in mcp_server.search_tables(
        "клиенты",
        50
    )


def test_get_schema_matches_search_result_and_excludes_examples():

    found = mcp_server.search_tables(
        "клиенты"
    )["results"][0]

    schema = mcp_server.get_schema(
        found["source"],
        found["table"]
    )

    assert schema["table"] == found["table"]
    assert schema["source"] == found["source"]

    assert schema["columns"][1] == {
        "name": "Email",
        "type": "TEXT",
        "tags": ["email"]
    }

    assert schema["row_count"] == 12

    assert "examples" not in schema

    assert "private@example.test" not in str(schema)


def test_get_schema_unknown_source_and_table_are_structured_errors():

    assert "error" in mcp_server.get_schema(
        "missing",
        "Customer"
    )

    assert "error" in mcp_server.get_schema(
        "sample_db",
        "Missing"
    )


def test_empty_catalog_returns_empty_sources():

    mcp_server.catalog.sources = []

    assert mcp_server.list_sources() == {
        "sources": []
    }