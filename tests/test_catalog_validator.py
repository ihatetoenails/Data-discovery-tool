import json

from src.catalog_validator import (
    validate_catalog,
    validate_catalog_file
)


def valid_catalog():
    return {
        "sources": [
            {
                "source_id": "test_db",
                "source_type": "sqlite",
                "tables": [
                    {
                        "name": "Customer",
                        "columns": [
                            {
                                "name": "CustomerId",
                                "type": "INTEGER"
                            },
                            {
                                "name": "Email",
                                "type": "TEXT"
                            }
                        ],
                        "row_count": 10,
                        "examples": []
                    }
                ]
            }
        ]
    }


def test_valid_catalog():
    errors = validate_catalog(valid_catalog())

    assert errors == []


def test_missing_column_type():
    catalog = valid_catalog()
    catalog["sources"][0]["tables"][0]["columns"][0].pop("type")

    errors = validate_catalog(catalog)

    assert len(errors) > 0


def test_empty_sources():
    catalog = {"sources": []}

    errors = validate_catalog(catalog)

    assert len(errors) > 0


def test_validate_catalog_file(tmp_path):
    filename = tmp_path / "catalog.json"

    with open(filename, "w", encoding="utf-8") as file:
        json.dump(valid_catalog(), file)

    errors = validate_catalog_file(filename)

    assert errors == []