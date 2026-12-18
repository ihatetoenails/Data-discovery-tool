import sqlite3
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "chinook.db"
FILES_DIR = ROOT / "data" / "files"


def export_table(connection, table_name, filename):
    dataframe = pd.read_sql_query(f"SELECT * FROM {table_name}", connection)
    path = FILES_DIR / filename

    if path.suffix.lower() == ".parquet":
        dataframe.to_parquet(path, index=False)
    else:
        dataframe.to_csv(path, index=False)

    print(f"{filename}: {len(dataframe)} строк")


def main():
    FILES_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    tables = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()

    print("Таблицы Chinook:")

    for (name,) in tables:
        count = connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        print(f"- {name}: {count}")

    export_table(connection, "Invoice", "Invoice.csv")
    export_table(connection, "InvoiceLine", "InvoiceLine.csv")
    export_table(connection, "Track", "Track.parquet")

    connection.close()


if __name__ == "__main__":
    main()
