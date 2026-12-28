import pytest

from src.datacatalog import DataCatalog
from src.mcp import server as mcp_server


@pytest.fixture
def integration_catalog(monkeypatch):

    catalog = DataCatalog()

    catalog.add_source({
        "source_id": "integration_db",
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
                "row_count": 20,
                "examples": []
            }
        ]
    })

    monkeypatch.setattr(
        mcp_server,
        "catalog",
        catalog
    )

    def fake_search(query, top_k=10):

        return {
            "query": query,
            "results": [
                {
                    "source": "integration_db",
                    "table": "Customer",
                    "columns": [
                        "CustomerId",
                        "Email"
                    ],
                    "score": 0.95,
                    "matched_by": [
                        "bm25",
                        "semantic"
                    ]
                }
            ][:top_k]
        }

    monkeypatch.setattr(
        mcp_server,
        "project_search",
        fake_search
    )

    return catalog


def test_full_mcp_scenario(integration_catalog):

    #Получаем список источников

    sources_result = mcp_server.list_sources()

    assert len(sources_result["sources"]) == 1

    source_id = (
        sources_result["sources"][0]["source_id"]
    )

    assert source_id == "integration_db"

    #Ищем подходящие таблицы

    search_result = mcp_server.search_tables(
        "найти данные клиентов",
        top_k=10
    )

    assert "results" in search_result
    assert len(search_result["results"]) > 0

    found_table = search_result["results"][0]

    found_source = found_table["source"]
    table_name = found_table["table"]

    #Проверяем согласованность источника

    assert found_source == source_id

    #Получаем схему найденной таблицы

    schema_result = mcp_server.get_schema(
        found_source,
        table_name
    )

    assert schema_result["source"] == found_source

    assert schema_result["table"] == table_name

    #Проверяем структуру схемы

    assert len(schema_result["columns"]) == 2

    column_names = [
        column["name"]
        for column in schema_result["columns"]
    ]

    assert "CustomerId" in column_names
    assert "Email" in column_names

    assert schema_result["row_count"] == 20


def test_integration_unknown_table(integration_catalog):

    result = mcp_server.get_schema(
        "integration_db",
        "Unknown"
    )

    assert "error" in result


def test_integration_unknown_source(integration_catalog):

    result = mcp_server.get_schema(
        "unknown",
        "Customer"
    )

    assert "error" in result