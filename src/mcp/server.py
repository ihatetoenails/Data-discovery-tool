import logging
from pathlib import Path
from mcp.server import MCPServer
from src.datacatalog import DataCatalog
from src.search import load_engine, search

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(message)s",
    stream=__import__("sys").stderr
)

logger = logging.getLogger(__name__)

server = MCPServer("Data Discovery Tool")

catalog = DataCatalog()
catalog_path = Path("data/catalog.json")


def initialize():
    if not catalog_path.exists():
        raise FileNotFoundError(
            f"Каталог не найден: {catalog_path}"
        )

    catalog.load_from_json(str(catalog_path))
    load_engine(str(catalog_path))

    logger.info("Каталог и поисковый модуль загружены")


@server.tool()
def listSources() -> dict:
    """Возвращает список источников данных из каталога."""

    sources = []

    for source in catalog.get_sources():
        tables = source.get("tables", [])

        sources.append({
            "source_id": source.get("source_id"),
            "source_type": source.get("source_type"),
            "tables_count": len(tables)
        })

    return {
        "sources": sources
    }


@server.tool()
def search_tool(query: str, top_k: int = 10) -> dict:
    """Ищет таблицы и колонки по запросу через гибридный поиск"""

    if not isinstance(query, str) or not query.strip():
        return {
            "error": "Поисковый запрос не должен быть пустым"
        }

    if (
        not isinstance(top_k, int)
        or isinstance(top_k, bool)
        or not 1 <= top_k <= 50
    ):
        return {
            "error": "top_k должен быть целым числом от 1 до 50"
        }

    try:
        return search(query, top_k=top_k)

    except Exception:
        logger.exception("Ошибка инструмента search")

        return {
            "error": "не удалось выполнить поиск"
        }


@server.tool()
def getSchema(source_id: str, table_name: str) -> dict:
    """Возвращает схему таблицы по источнику и имени таблицы."""

    if not source_id or not source_id.strip():
        return {
            "error": "Не указан source_id"
        }

    if not table_name or not table_name.strip():
        return {
            "error": "Не указано имя таблицы"
        }

    for source in catalog.get_sources():
        if source.get("source_id") != source_id:
            continue

        for table in source.get("tables", []):
            if table.get("name", "").casefold() == table_name.casefold():

                columns = []

                for column in table.get("columns", []):
                    columns.append({
                        "name": column.get("name"),
                        "type": column.get("type"),
                        "tags": column.get("tags", [])
                    })

                return {
                    "source": source_id,
                    "table": table.get("name"),
                    "columns": columns,
                    "row_count": table.get("row_count")
                }

        return {
            "error": f"Таблица {table_name} не найдена",
            "source_id": source_id
        }

    return {
        "error": f"Источник {source_id} не найден"
    }


def main():
    initialize()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()