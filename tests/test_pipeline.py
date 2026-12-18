import json

import pandas as pd
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, insert

from src.catalog_validator import validate_catalog_file
from src.pipeline import build_catalog, save_catalog, scan_sources


def make_sqlite(path):
    engine = create_engine(f"sqlite:///{path}")
    metadata = MetaData()

    customers = Table(
        "Customer",
        metadata,
        Column("CustomerId", Integer, primary_key=True),
        Column("Email", String)
    )

    metadata.create_all(engine)

    with engine.begin() as connection:
        connection.execute(
            insert(customers),
            [
                {"CustomerId": 1, "Email": "a@mail.com"},
                {"CustomerId": 2, "Email": "b@mail.com"},
                {"CustomerId": 3, "Email": "c@mail.com"}
            ]
        )

    engine.dispose()


def test_pipeline_writes_valid_catalog(tmp_path):
    database_path = tmp_path / "test.db"
    files_dir = tmp_path / "files"
    catalog_path = tmp_path / "catalog.json"
    files_dir.mkdir()

    make_sqlite(database_path)

    dataframe = pd.DataFrame({
        "InvoiceId": list(range(1, 121)),
        "Total": [10.5] * 120
    })
    dataframe.to_csv(files_dir / "Invoice.csv", index=False)
    dataframe.to_parquet(files_dir / "Track.parquet", index=False)

    config = {
        "catalog_path": str(catalog_path),
        "sample_size": 5,
        "sources": {
            "test_db": {"url": f"sqlite:///{database_path}"},
            "files": {"path": str(files_dir)}
        }
    }

    catalog = scan_sources(config)
    save_catalog(catalog, catalog_path)

    errors = validate_catalog_file(catalog_path)

    assert errors == []

    with open(catalog_path, "r", encoding="utf-8") as file:
        saved = json.load(file)

    source_ids = [source["source_id"] for source in saved["sources"]]
    customer = saved["sources"][0]["tables"][0]

    assert "test_db" in source_ids
    assert "files" in source_ids
    assert customer["name"] == "Customer"
    assert customer["row_count"] == 3
    assert len(customer["examples"]) == 3
    assert customer["columns"][1]["tags"]
    assert "stats" in customer["columns"][0]


def test_build_catalog_from_project_config():
    catalog = build_catalog("config.yaml")
    errors = validate_catalog_file("data/catalog.json")

    assert errors == []
    assert len(catalog["sources"]) == 2
