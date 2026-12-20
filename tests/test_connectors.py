import pandas as pd
import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, insert

from src.connectors import (
    ConnectionFailed,
    FileConnector,
    SQLConnector,
    check_connection
)


def test_sqlite_connector_in_memory():
    connector = SQLConnector("memory_db", {"url": "sqlite://"})

    with connector:
        metadata = MetaData()

        users = Table(
            "users",
            metadata,
            Column("id", Integer, primary_key=True),
            Column("name", String),
            Column("email", String)
        )

        metadata.create_all(connector._conn)

        connector._conn.execute(
            insert(users),
            [
                {"id": 1, "name": "Anna", "email": "anna@mail.com"},
                {"id": 2, "name": "Ivan", "email": "ivan@mail.com"}
            ]
        )
        connector._conn.commit()

        objects = connector.list_objects()
        columns = connector.get_columns("users")
        row_count = connector.count_rows("users")
        samples = connector.get_samples("users", 5)
        description = connector.describe("users")

        assert "users" in objects
        assert len(columns) == 3
        assert row_count == 2
        assert len(samples) == 2
        assert "email" in description.columns[2].tags
        assert description.columns[0].stats["unique_count"] == 2


def test_check_sqlite_connection(tmp_path):
    database_path = tmp_path / "test.db"

    result, message = check_connection(
        "test_db",
        {"url": f"sqlite:///{database_path}"}
    )

    assert result is True
    assert "найдено объектов" in message


def test_csv_connector_reads_file(tmp_path):
    dataframe = pd.DataFrame({
        "id": [1, 2],
        "name": ["Anna", "Ivan"]
    })

    dataframe.to_csv(tmp_path / "employees.csv", index=False)

    connector = FileConnector(
        "employees",
        {"path": str(tmp_path)}
    )

    with connector:
        objects = connector.list_objects()
        columns = connector.get_columns("employees.csv")
        row_count = connector.count_rows("employees.csv")
        samples = connector.get_samples("employees.csv", 5)

        assert "employees.csv" in objects
        assert len(columns) == 2
        assert row_count == 2
        assert len(samples) == 2


def test_parquet_connector_reads_file(tmp_path):
    dataframe = pd.DataFrame({
        "id": [1, 2, 3],
        "phone": ["+7 999 111-22-33", "+7 999 111-22-34", "+7 999 111-22-35"]
    })

    dataframe.to_parquet(tmp_path / "clients.parquet", index=False)

    connector = FileConnector(
        "clients",
        {"path": str(tmp_path)}
    )

    with connector:
        objects = connector.list_objects()
        description = connector.describe("clients.parquet")

        assert "clients.parquet" in objects
        assert description.row_count == 3
        assert len(description.sample_rows) == 3
        assert "phone" in description.columns[1].tags


def test_csv_connector_reports_missing_file(tmp_path):
    connector = FileConnector(
        "employees",
        {"path": str(tmp_path)}
    )

    with connector:
        with pytest.raises(ConnectionFailed):
            connector.get_columns("missing.csv")
