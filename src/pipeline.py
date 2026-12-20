import json
import logging
from pathlib import Path

import yaml

from src.connectors import ConnectorError, create_connector


logger = logging.getLogger(__name__)


def load_config(filename="config.yaml"):
    with open(filename, "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)

    if not isinstance(config, dict):
        raise ValueError("Конфиг должен быть YAML-объектом")

    if "sources" not in config or not isinstance(config["sources"], dict):
        raise ValueError("В конфиге нет словаря sources")

    return config


def column_to_dict(column):
    return {
        "name": column.name,
        "type": column.type,
        "tags": column.tags,
        "stats": column.stats
    }


def object_to_table(obj):
    return {
        "name": obj.name,
        "columns": [column_to_dict(column) for column in obj.columns],
        "row_count": obj.row_count,
        "examples": obj.sample_rows
    }


def scan_sources(config):
    sources = []
    sample_size = config.get("sample_size", 5)

    for source_id, source_config in config["sources"].items():
        logger.info("Сканирую источник: %s", source_id)

        try:
            with create_connector(source_id, source_config) as connector:
                tables = []

                for name in connector.list_objects():
                    logger.info("  объект: %s", name)
                    tables.append(object_to_table(connector.describe(name, sample_size)))

                sources.append({
                    "source_id": source_id,
                    "source_type": connector.source_type,
                    "tables": tables
                })
        except ConnectorError as error:
            logger.error("Не удалось просканировать %s: %s", source_id, error)

    return {"sources": sources}


def save_catalog(catalog, filename):
    path = Path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(catalog, file, ensure_ascii=False, indent=4)

    logger.info("Каталог сохранён: %s", path)


def build_catalog(config_path="config.yaml"):
    config = load_config(config_path)
    catalog = scan_sources(config)
    catalog_path = config.get("catalog_path", "data/catalog.json")
    save_catalog(catalog, catalog_path)
    return catalog
