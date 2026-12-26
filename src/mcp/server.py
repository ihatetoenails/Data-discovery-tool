"""
MCP-сервер для Data Discovery Tool.

Запуск из корня проекта:
python -m src.mcp.server
"""

import logging
import sys
from pathlib import Path

import yaml
from mcp.server import MCPServer

from src.datacatalog import DataCatalog
from src.search import load_engine, search as project_search


# Настройка логирования.
# Важно: stdout используется протоколом MCP stdio.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)

logger = logging.getLogger(__name__)


# Создание MCP-сервера.
server = MCPServer("Data Discovery Tool")


# Пути проекта.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "config.yaml"


# Общий объект каталога.
catalog = DataCatalog()

_initialized = False


def get_catalog_path() -> Path:
    """
    Получает путь к каталогу из config.yaml.
    Если catalog_path не указан, использует data/catalog.json.
    """

    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Конфигурация не найдена: {CONFIG_PATH}"
        )

    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file) or {}

    relative_path = config.get(
        "catalog_path",
        "data/catalog.json"
    )

    path = Path(relative_path)

    if path.is_absolute():
        return path

    return PROJECT_ROOT / path


def initialize() -> None:
    """
    Загружает каталог и поисковый движок один раз.
    """

    global _initialized

    if _initialized:
        return

    catalog_path = get_catalog_path()

    if not catalog_path.exists():
        raise FileNotFoundError(
            f"Каталог не найден: {catalog_path}"
        )

    # Загружаем каталог.
    catalog.load_from_json(str(catalog_path))

    # Поисковый движок использует тот же объект каталога.
    load_engine(
        catalog=catalog,
        use_semantic=True
    )

    _initialized = True

    logger.info(
        "Каталог и поисковый индекс успешно загружены"
    )


def list_sources() -> dict:
    """
    Возвращает список источников данных.
    """

    sources = []

    for source in catalog.get_sources():

        if not isinstance(source, dict):
            continue

        tables = source.get("tables")

        sources.append({
            "source_id": source.get("source_id"),
            "source_type": source.get("source_type"),
            "tables_count": (
                len(tables)
                if isinstance(tables, list)
                else 0
            )
        })

    return {
        "sources": sources
    }


def search_tables(
    query: str,
    top_k: int = 10
) -> dict:
    """
    Ищет таблицы и колонки через существующий
    гибридный поиск проекта.
    """

    if not isinstance(query, str) or not query.strip():
        return {
            "error": "query должен быть непустой строкой"
        }

    if (
        isinstance(top_k, bool)
        or not isinstance(top_k, int)
        or not 1 <= top_k <= 50
    ):
        return {
            "error": "top_k должен быть целым числом от 1 до 50"
        }

    try:
        return project_search(
            query.strip(),
            top_k=top_k
        )

    except Exception:
        logger.exception(
            "Ошибка инструмента search"
        )

        return {
            "error": (
                "Не удалось выполнить поиск. "
                "Подробности записаны в лог."
            )
        }


def get_schema(
    source_id: str,
    table_name: str
) -> dict:
    """
    Возвращает схему таблицы из каталога.

    Не возвращает примеры строк или реальные значения.
    """

    if not isinstance(source_id, str) or not source_id.strip():
        return {
            "error": "source_id должен быть непустой строкой"
        }

    if not isinstance(table_name, str) or not table_name.strip():
        return {
            "error": "table_name должен быть непустой строкой"
        }

    source_id = source_id.strip()
    table_name = table_name.strip()

    # Ищем источник.
    source = next(
        (
            item
            for item in catalog.get_sources()
            if (
                isinstance(item, dict)
                and item.get("source_id") == source_id
            )
        ),
        None
    )

    if source is None:
        return {
            "error": f"Источник '{source_id}' не найден",
            "source_id": source_id
        }

    tables = source.get("tables")

    if not isinstance(tables, list):
        tables = []

    # Ищем таблицу.
    table = next(
        (
            item
            for item in tables
            if (
                isinstance(item, dict)
                and isinstance(item.get("name"), str)
                and item["name"].casefold()
                == table_name.casefold()
            )
        ),
        None
    )

    if table is None:
        return {
            "error": (
                f"Таблица '{table_name}' "
                f"не найдена в источнике '{source_id}'"
            ),
            "source_id": source_id,
            "table_name": table_name
        }

    # Формируем список колонок.
    columns = []

    for column in table.get("columns", []):

        if (
            not isinstance(column, dict)
            or not column.get("name")
        ):
            continue

        column_info = {
            "name": column["name"],
            "type": column.get("type")
        }

        tags = column.get("tags")

        if isinstance(tags, list) and tags:
            column_info["tags"] = tags

        columns.append(column_info)

    result = {
        "source": source_id,
        "table": table.get("name"),
        "columns": columns
    }

    if "row_count" in table:
        result["row_count"] = table["row_count"]

    return result


# -----------------------------
# MCP-инструменты
# -----------------------------

@server.tool()
def listSources() -> dict:
    """
    Возвращает список источников данных из каталога.
    """

    return list_sources()


@server.tool()
def search(
    query: str,
    top_k: int = 10
) -> dict:
    """
    Ищет таблицы и колонки по запросу.
    Использует гибридный поиск BM25 + semantic.
    """

    return search_tables(query, top_k)


@server.tool()
def getSchema(
    source_id: str,
    table_name: str
) -> dict:
    """
    Возвращает схему таблицы по источнику и имени.
    """

    return get_schema(source_id, table_name)


def main() -> None:
    """
    Запуск MCP-сервера через stdio.
    """

    initialize()

    logger.info("MCP-сервер запущен через stdio")

    server.run(transport="stdio")


if __name__ == "__main__":
    main()