import argparse
import json
import logging

from src.catalog_validator import validate_catalog
from src.pipeline import build_catalog, load_config
from src.search import load_engine, search
from search_questions import search_questions


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--query", default="")
    parser.add_argument("--skip-scan", action="store_true")
    args = parser.parse_args()

    setup_logging()
    logger = logging.getLogger(__name__)

    config = load_config(args.config)
    catalog_path = config.get("catalog_path", "data/catalog.json")

    if args.skip_scan:
        logger.info("Сканирование пропущено, загружаю готовый каталог")
    else:
        logger.info("Запускаю сбор метаданных")
        catalog = build_catalog(args.config)
        errors = validate_catalog(catalog)

        if errors:
            logger.error("Каталог собран с ошибками:")

            for error in errors:
                logger.error("- %s", error)

            return 1

        logger.info("Каталог успешно собран и проверен")

    logger.info("Загружаю поисковый модуль")
    load_engine(catalog_path)

    queries = [args.query] if args.query else search_questions

    for query in queries:
        result = search(query)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
