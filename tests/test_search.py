import pytest
from src.datacatalog import DataCatalog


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
                    {"name": "Email", "type": "TEXT"}
                ],
                "row_count": 10,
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