# подключается к каждому источнику через коннектор из src/connectors.py;
# описывает все таблицы и файлы: колонки, типы, число строк, примеры;
# ошибку одного источника или объекта записывает в поле error и не останавливает сборку;
# пишет каталог через временный файл, чтобы не испортить старый при сбое.

from __future__ import annotations

import dataclasses
import json
import logging
from pathlib import Path
from typing import Any

from src.connectors import create_connector

log = logging.getLogger(__name__)

SOURCES: dict[str, dict[str, Any]] = {
    "chinook": {"url": "sqlite:///data/chinook.db"},
    "files": {"path": "data/files"},
}
OUT_PATH = Path("data/catalog.json")


def _source_type(config: dict) -> str:
    url = config.get("url", "")
    if url.startswith("sqlite"):
        return "sqlite"
    if url.startswith("postgresql"):
        return "postgresql"
    if url:
        return "sql"
    return "files"


def _check_location(config: dict) -> None:
    """Проверяет, что источник существует, до подключения."""
    url = config.get("url")
    if url and url.startswith("sqlite:///"):
        db = url[len("sqlite:///"):]
        if db != ":memory:" and not Path(db).exists():
            raise FileNotFoundError(f"файл SQLite не найден: {db}")

    path = config.get("path")
    if path and not Path(path).exists():
        raise FileNotFoundError(f"путь не найден: {path}")


def _to_plain(obj: Any) -> dict:
    """Приводит описание объекта к словарю (dataclass или dict)."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return dataclasses.asdict(obj)
    if isinstance(obj, dict):
        return obj
    raise TypeError(f"неожиданный тип описания объекта: {type(obj).__name__}")


def _describe_objects(connector) -> list[dict]:
    objects: list[dict] = []
    for name in connector.list_objects():
        try:
            info = _to_plain(connector.describe(name))
            info.setdefault("name", name)
            objects.append(info)
        except Exception as exc:
            log.warning("объект %s не описан: %s", name, exc)
            objects.append({
                "name": name,
                "columns": [],
                "row_count": None,
                "sample_rows": [],
                "error": str(exc),
            })
    return objects


def build_source(source_id: str, config: dict) -> dict:
    """Собирает описание одного источника. Ошибки не пробрасываются."""
    source_type = _source_type(config)
    try:
        _check_location(config)
        with create_connector(source_id, config) as connector:
            objects = _describe_objects(connector)
    except Exception as exc:
        log.error("источник %s не собран: %s", source_id, exc)
        return {
            "source_id": source_id,
            "source_type": source_type,
            "objects": [],
            "error": str(exc),
        }
    return {"source_id": source_id, "source_type": source_type, "objects": objects}


def build_catalog(sources: dict[str, dict], out_path: Path | str = OUT_PATH) -> dict:
    catalog = {"sources": [build_source(sid, cfg) for sid, cfg in sources.items()]}

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp")
    tmp.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    tmp.replace(out_path)
    return catalog


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    catalog = build_catalog(SOURCES, OUT_PATH)

    for source in catalog["sources"]:
        if source.get("error"):
            status = f"ошибка: {source['error']}"
        else:
            status = f"объектов: {len(source['objects'])}"
        print(f"{source['source_id']} ({source['source_type']}): {status}")

    print(f"Каталог записан в {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())