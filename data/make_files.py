from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

DB = Path("data/chinook.db")
OUT = Path("data/files")


def main():
    if not DB.exists():
        raise SystemExit(f"Нет файла {DB}. Положите Chinook_Sqlite.sqlite в data/ под именем chinook.db")

    OUT.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{DB.as_posix()}")
    try:
        pd.read_sql_table("Track", engine).to_csv(OUT / "tracks.csv", index=False)
        pd.read_sql_table("Invoice", engine).to_csv(OUT / "invoices.csv", index=False)
        pd.read_sql_table("InvoiceLine", engine).to_parquet(OUT / "invoice_lines.parquet", index=False)
    finally:
        engine.dispose()

    print(f"Файлы записаны в {OUT}")


if __name__ == "__main__":
    main()