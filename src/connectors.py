import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow.parquet as pq
from sqlalchemy import MetaData, Table, create_engine, func, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from src.column_quality import calc_stats, detect_tags

SUPPORTED_SUFFIXES = {".csv", ".parquet"}
CSV_CHUNK_SIZE = 50_000   #строки читаются кусками, чтобы не держать файл в памяти


#ошибки
class ConnectorError(Exception):
    """Базовая ошибка коннектора."""

class ConnectionFailed(ConnectorError):
    """Не удалось подключиться к источнику."""

class ConfigError(ConnectorError):
    """Ошибка в конфигурации источника."""


#модели описания
@dataclass
class ColumnInfo:
    name: str
    type: str
    tags: list[str] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

@dataclass
class ObjectInfo:
    """Описание одной таблицы (БД) или одного файла."""
    name: str
    columns: list[ColumnInfo] = field(default_factory=list)
    row_count: int | None = None
    sample_rows: list[dict[str, Any]] = field(default_factory=list)

def to_jsonable(value: Any) -> Any:
    """Приводит значение к типу, который можно записать в JSON."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float):
        return None if math.isnan(value) else value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, bytes):
        return f"<bytes: {len(value)}>"
    return str(value)

#базовый шаблон
class BaseConnector(ABC):
    """
    Общий шаблон для всех источников.
    Наследник реализует 6 методов, а логика сборки описания — здесь.
    """

    SAMPLE_MIN = 3
    SAMPLE_MAX = 5

    source_type: str = "unknown"

    def __init__(self, source_id: str, config: dict[str, Any]):
        self.source_id = source_id
        self.config = config

    # контекстный менеджер: with connector: ...
    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    #что должен реализовать каждый коннектор
    @abstractmethod
    def connect(self) -> None:
        """Открыть соединение или проверить доступность источника."""

    @abstractmethod
    def close(self) -> None:
        """Закрыть соединение."""

    @abstractmethod
    def list_objects(self) -> list[str]:
        """Имена таблиц или файлов."""

    @abstractmethod
    def get_columns(self, name: str) -> list[ColumnInfo]:
        """Колонки и их типы."""

    @abstractmethod
    def count_rows(self, name: str) -> int:
        """Количество строк."""

    @abstractmethod
    def get_samples(self, name: str, limit: int) -> list[dict[str, Any]]:
        """Первые limit строк как список словарей (сырые значения)."""

    @abstractmethod
    def get_column_values(self, name: str) -> dict[str, list[Any]]:
        """Значения колонок для статистики и меток."""

    #общая логика, одинаковая для всех источников
    def describe(self, name: str, sample_size: int = 5) -> ObjectInfo:
        sample_size = max(self.SAMPLE_MIN, min(sample_size, self.SAMPLE_MAX))
        samples = self.get_samples(name, sample_size)
        columns = self._fill_column_quality(name, self.get_columns(name))
        return ObjectInfo(
            name=name,
            columns=columns,
            row_count=self.count_rows(name),
            sample_rows=[{k: to_jsonable(v) for k, v in row.items()} for row in samples],
        )

    def _fill_column_quality(self, name: str, columns: list[ColumnInfo]) -> list[ColumnInfo]:
        values_by_column = self.get_column_values(name)

        for column in columns:
            values = values_by_column.get(column.name, [])
            column.stats = {
                key: to_jsonable(value)
                for key, value in calc_stats(values).items()
            }
            column.tags = detect_tags(column.name, values)

        return columns

    def describe_all(self) -> list[ObjectInfo]:
        return [self.describe(name) for name in self.list_objects()]

#коннектор для БД (SQLite / PostgreSQL)
class SQLConnector(BaseConnector):
    """
    Коннектор для SQLite и PostgreSQL.
    Используется SQLAlchemy Core: запросы строятся объектами, а не текстом.
    """

    def __init__(self, source_id: str, config: dict[str, Any]):
        super().__init__(source_id, config)

        if "url" not in config:
            raise ConfigError(f"[{source_id}] в конфиге нет поля 'url'")
        try:
            url = make_url(config["url"])
        except Exception as e:
            raise ConfigError(f"[{source_id}] неверный url: {e}") from e

        self.source_type = url.get_backend_name()
        self.schema: str | None = config.get("schema")
        self._engine = None
        self._conn = None

    def connect(self) -> None:
        try:
            self._engine = create_engine(self.config["url"])
            self._conn = self._engine.connect()
        except ImportError as e:
            raise ConnectionFailed(
                f"[{self.source_id}] не установлен драйвер БД: {e}. "
                f"Для PostgreSQL: pip install psycopg2-binary"
            ) from e
        except SQLAlchemyError as e:
            raise ConnectionFailed(f"[{self.source_id}] {self._explain(e)}") from e

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def list_objects(self) -> list[str]:
        return inspect(self._conn).get_table_names(schema=self.schema)

    def get_columns(self, name: str) -> list[ColumnInfo]:
        columns = inspect(self._conn).get_columns(name, schema=self.schema)
        return [ColumnInfo(name=c["name"], type=str(c["type"])) for c in columns]

    def count_rows(self, name: str) -> int:
        table = self._table(name)
        return self._conn.execute(select(func.count()).select_from(table)).scalar_one()

    def get_samples(self, name: str, limit: int) -> list[dict[str, Any]]:
        table = self._table(name)
        result = self._conn.execute(select(table).limit(limit))
        return [dict(row._mapping) for row in result]

    def get_column_values(self, name: str) -> dict[str, list[Any]]:
        table = self._table(name)
        rows = self._conn.execute(select(table)).mappings().all()
        values = {column.name: [] for column in self.get_columns(name)}

        for row in rows:
            for column_name in values:
                values[column_name].append(row.get(column_name))

        return values

    def _table(self, name: str) -> Table:
        """Подгружает структуру таблицы из БД (reflection)."""
        return Table(name, MetaData(), autoload_with=self._conn, schema=self.schema)

    @staticmethod
    def _explain(error: Exception) -> str:
        """Переводит типичные ошибки подключения в понятную подсказку."""
        text = str(error).lower()
        if "password authentication failed" in text:
            return "Неверный логин или пароль — проверьте user/password в url"
        if "does not exist" in text and "database" in text:
            return "База данных не существует — проверьте имя базы в url"
        if "connection refused" in text or "could not connect" in text:
            return "Сервер недоступен — проверьте host/port и запущен ли сервер (docker compose ps)"
        if "unable to open database file" in text or "no such file" in text:
            return "Файл SQLite не найден — путь в url считается от папки, где запущен скрипт"
        return f"Ошибка подключения: {error}"


#коннектор для файлов (CSV / Parquet)
class FileConnector(BaseConnector):
    """
    Коннектор для папки с CSV и Parquet файлами.
    Файлы не загружаются целиком, структура берётся из заголовка или метаданных,
    строки считаются потоково, примеры читаются только первые N строк.
    """

    source_type = "files"

    def __init__(self, source_id: str, config: dict[str, Any]):
        super().__init__(source_id, config)

        if "path" not in config:
            raise ConfigError(f"[{source_id}] в конфиге нет поля 'path'")

        self.root = Path(config["path"])
        self.sep: str = config.get("sep", ",")
        self.encoding: str = config.get("encoding", "utf-8")
        #сколько первых строк CSV использовать, чтобы определить типы колонок
        self.infer_rows: int = config.get("infer_rows", 1000)

    def connect(self) -> None:
        if not self.root.is_dir():
            raise ConnectionFailed(
                f"[{self.source_id}] папка не найдена: {self.root.resolve()}"
            )

    def close(self) -> None:
        pass   #файлы открываются и закрываются внутри методов

    def list_objects(self) -> list[str]:
        return sorted(
            p.name for p in self.root.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
        )

    def get_columns(self, name: str) -> list[ColumnInfo]:
        path = self._path(name)
        if self._is_parquet(path):
            schema = pq.ParquetFile(path).schema_arrow   #только метаданные
            return [ColumnInfo(name=f.name, type=str(f.type)) for f in schema]

        #CSV типы определяются по первым infer_rows строкам
        df = pd.read_csv(path, sep=self.sep, encoding=self.encoding, nrows=self.infer_rows)
        return [ColumnInfo(name=str(col), type=str(dtype)) for col, dtype in df.dtypes.items()]

    def count_rows(self, name: str) -> int:
        path = self._path(name)
        if self._is_parquet(path):
            return pq.ParquetFile(path).metadata.num_rows   #берётся из метаданных

        total = 0
        for chunk in pd.read_csv(path, sep=self.sep, encoding=self.encoding,
                                 chunksize=CSV_CHUNK_SIZE):
            total += len(chunk)
        return total

    def get_samples(self, name: str, limit: int) -> list[dict[str, Any]]:
        path = self._path(name)
        if self._is_parquet(path):
            first_batch = next(pq.ParquetFile(path).iter_batches(batch_size=limit), None)
            if first_batch is None:
                return []
            return self._records(first_batch.to_pandas().head(limit))

        df = pd.read_csv(path, sep=self.sep, encoding=self.encoding, nrows=limit)
        return self._records(df.head(limit))

    def get_column_values(self, name: str) -> dict[str, list[Any]]:
        path = self._path(name)

        if self._is_parquet(path):
            dataframe = pd.read_parquet(path)
        else:
            dataframe = pd.read_csv(path, sep=self.sep, encoding=self.encoding)

        dataframe = dataframe.astype(object).where(dataframe.notna(), None)
        return {
            str(column): dataframe[column].tolist()
            for column in dataframe.columns
        }

    def _path(self, name: str) -> Path:
        path = self.root / name
        if not path.is_file():
            raise ConnectionFailed(f"[{self.source_id}] файл не найден: {path}")
        return path

    @staticmethod
    def _is_parquet(path: Path) -> bool:
        return path.suffix.lower() == ".parquet"

    @staticmethod
    def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
        """DataFrame -> список словарей, NaN заменяются на None."""
        df = df.astype(object).where(df.notna(), None)
        return df.to_dict(orient="records")


#фабрика
def create_connector(source_id: str, config: dict) -> BaseConnector:
    """
    Выбирает нужный коннектор по полям конфигурации
    есть 'url' -> база данных (SQLite / PostgreSQL)
    есть 'path' -> папка с файлами (CSV / Parquet)
    """
    if "url" in config:
        return SQLConnector(source_id, config)
    if "path" in config:
        return FileConnector(source_id, config)
    raise ConfigError(
        f"[{source_id}] не могу определить тип источника: "
        f"нужно поле 'url' (БД) или 'path' (файлы)"
    )


def check_connection(source_id: str, config: dict) -> tuple[bool, str]:
    """
    Быстрая диагностика для коллег с ошибками подключения.
    Возвращает (успех, сообщение).
    """
    try:
        with create_connector(source_id, config) as connector:
            objects = connector.list_objects()
        return True, f"OK, найдено объектов: {len(objects)}"
    except ConnectorError as e:
        return False, str(e)

#пример запуска
# if __name__ == "__main__":
#     sources = {
#         "chinook": {"url": "sqlite:///data/chinook.db"},
#         "files":   {"path": "data/files"},
#     }

#     for source_id, config in sources.items():
#         ok, msg = check_connection(source_id, config)
#         print(f"{source_id}: {msg}")
#         if not ok:
#             continue

#         with create_connector(source_id, config) as connector:
#             for obj in connector.describe_all():
#                 print(obj.name, obj.row_count, [c.name for c in obj.columns])