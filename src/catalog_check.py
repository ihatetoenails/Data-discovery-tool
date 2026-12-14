# проверяет структуру каталога и перечисляет проблемы по каждой записи;
# строит документы через build_documents и проверяет, что каждый источник попал в индекс или что причина этого зафиксирована;
# проверяет согласованность документов: уникальность id, ссылки колонок на таблицы, непустой текст, правило формирования id;
# пишет отчёт в data/catalog_report.json.

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

from src.documents import Document, build_documents, load_catalog

DEFAULT_CATALOG = Path("data/catalog.json")
DEFAULT_REPORT = Path("data/catalog_report.json")

# ERROR — запись или источник не попадёт в индекс.
# WARNING — запись попадёт в индекс, но часть полей будет подставлена по умолчанию.
ERROR = "error"
WARNING = "warning"


def _issue(level: str, where: str, field: str | None, message: str) -> dict:
    return {"level": level, "where": where, "field": field, "message": message}


def _check_object(obj: Any, where: str) -> list[dict]:
    """Проверяет одну запись объекта (таблицы или файла) и его колонки."""
    if not isinstance(obj, dict):
        return [_issue(ERROR, where, None, "запись объекта не является словарём; пропущена")]

    name = obj.get("name")
    if not isinstance(name, str) or not name.strip():
        return [_issue(ERROR, where, "name", "нет имени объекта; объект пропущен")]

    where = f"{where}, объект {name}"
    issues: list[dict] = []

    if obj.get("error"):
        issues.append(_issue(WARNING, where, "error",
                             f"объект с ошибкой при сборке: {obj['error']}"))

    columns = obj.get("columns", [])
    if not isinstance(columns, list):
        issues.append(_issue(ERROR, where, "columns",
                             "columns не является списком; колонки не индексируются"))
        columns = []

    if not columns and not obj.get("error"):
        issues.append(_issue(WARNING, where, "columns", "объект без колонок"))

    for pos, col in enumerate(columns):
        field = f"columns[{pos}]"
        if not isinstance(col, dict) or not isinstance(col.get("name"), str) or not col["name"].strip():
            issues.append(_issue(ERROR, where, field, "колонка без имени; колонка пропущена"))
            continue
        if not isinstance(col.get("type"), str) or not col["type"].strip():
            issues.append(_issue(WARNING, where, f"{field}.type",
                                 f"у колонки {col['name']} нет типа; будет указан 'неизвестен'"))

    row_count = obj.get("row_count")
    if row_count is not None and (
        isinstance(row_count, bool) or not isinstance(row_count, int) or row_count < 0
    ):
        issues.append(_issue(WARNING, where, "row_count",
                             "row_count некорректен; будет указано 'неизвестно'"))

    samples = obj.get("sample_rows", [])
    if samples is not None and not isinstance(samples, list):
        issues.append(_issue(WARNING, where, "sample_rows",
                             "sample_rows не является списком; примеры не используются"))

    return issues


def _check_documents(docs: list[Document]) -> list[dict]:
    """Проверяет документы, которые получились после индексации."""
    issues: list[dict] = []
    table_keys = {(d.source_id, d.table) for d in docs if d.kind == "table"}
    seen_ids: set[str] = set()

    for doc in docs:
        where = f"документ {doc.id}"

        if doc.id in seen_ids:
            issues.append(_issue(ERROR, where, "id", "повторный id в индексе"))
        seen_ids.add(doc.id)

        if not doc.source_id or not doc.table:
            issues.append(_issue(ERROR, where, "source_id/table",
                                 "документ без ссылки на источник или таблицу"))
        if not doc.text or not doc.text.strip():
            issues.append(_issue(ERROR, where, "text", "пустой текст документа"))

        if doc.kind == "table":
            expected_id = f"{doc.source_id}:{doc.table}"
        elif doc.kind == "column":
            expected_id = f"{doc.source_id}:{doc.table}:{doc.column}"
            if (doc.source_id, doc.table) not in table_keys:
                issues.append(_issue(ERROR, where, "table",
                                     "колонка ссылается на таблицу, которой нет в индексе"))
        else:
            issues.append(_issue(ERROR, where, "kind", f"неизвестный вид документа: {doc.kind}"))
            continue

        if doc.id != expected_id:
            issues.append(_issue(ERROR, where, "id",
                                 f"id не соответствует правилу: ожидалось {expected_id}"))

    return issues


def _make_report(source_path: str, issues: list[dict], stats: dict) -> dict:
    errors = sum(1 for i in issues if i["level"] == ERROR)
    warnings = sum(1 for i in issues if i["level"] == WARNING)
    return {
        "catalog_path": source_path,
        "ok": errors == 0,
        "errors": errors,
        "warnings": warnings,
        **stats,
        "issues": issues,
    }


def check_catalog(catalog: Any, source_path: str = "") -> dict:
    """Проверяет уже загруженный каталог (словарь) и возвращает отчёт."""
    issues: list[dict] = []
    stats = {
        "sources_total": 0,
        "sources_indexed": 0,
        "objects_total": 0,
        "objects_indexed": 0,
        "documents_total": 0,
        "table_documents": 0,
        "column_documents": 0,
    }

    sources = catalog.get("sources") if isinstance(catalog, dict) else None
    if not isinstance(sources, list):
        issues.append(_issue(ERROR, "корень файла", "sources",
                             "нет списка sources; индексировать нечего"))
        return _make_report(source_path, issues, stats)

    stats["sources_total"] = len(sources)
    seen_sources: set[str] = set()

    for pos, source in enumerate(sources):
        where = f"sources[{pos}]"

        if not isinstance(source, dict):
            issues.append(_issue(ERROR, where, None,
                                 "запись источника не является словарём; источник пропущен"))
            continue

        source_id = source.get("source_id")
        if not isinstance(source_id, str) or not source_id.strip():
            issues.append(_issue(ERROR, where, "source_id",
                                 "нет source_id; источник пропущен"))
            continue

        where = f"источник {source_id}"
        if source_id in seen_sources:
            issues.append(_issue(ERROR, where, "source_id",
                                 "повторный source_id; второй экземпляр пропущен"))
            continue
        seen_sources.add(source_id)

        source_type = source.get("source_type")
        if not isinstance(source_type, str) or not source_type.strip():
            issues.append(_issue(WARNING, where, "source_type",
                                 "нет source_type; будет указан 'неизвестен'"))

        if source.get("error"):
            issues.append(_issue(WARNING, where, "error",
                                 f"источник с ошибкой при сборке: {source['error']}"))

        objects = source.get("objects", [])
        if not isinstance(objects, list):
            issues.append(_issue(ERROR, where, "objects",
                                 "objects не является списком; источник не индексируется"))
            continue

        stats["objects_total"] += len(objects)
        seen_names: set[str] = set()
        for opos, obj in enumerate(objects):
            issues.extend(_check_object(obj, f"{where}, objects[{opos}]"))
            name = obj.get("name") if isinstance(obj, dict) else None
            if isinstance(name, str) and name.strip():
                if name in seen_names:
                    issues.append(_issue(WARNING, f"{where}, объект {name}", "name",
                                         "повторное имя объекта в одном источнике; "
                                         "в индексе будет не больше одного документа с этим id"))
                seen_names.add(name)

    try:
        docs = build_documents(catalog)
    except Exception as exc:  # ошибка индексации не должна скрывать остальные проверки
        issues.append(_issue(ERROR, "индексация", None,
                             f"build_documents завершился ошибкой: {exc!r}"))
        docs = []

    indexed_sources = {d.source_id for d in docs if d.kind == "table"}
    stats["documents_total"] = len(docs)
    stats["table_documents"] = sum(1 for d in docs if d.kind == "table")
    stats["column_documents"] = sum(1 for d in docs if d.kind == "column")
    stats["objects_indexed"] = stats["table_documents"]
    stats["sources_indexed"] = len(indexed_sources & seen_sources)

    for source_id in sorted(seen_sources - indexed_sources):
        issues.append(_issue(ERROR, f"источник {source_id}", "objects",
                             "в индекс не попал ни один объект; "
                             "проверьте поле error источника и его objects"))

    issues.extend(_check_documents(docs))
    return _make_report(source_path, issues, stats)


def check_file(path: Path | str = DEFAULT_CATALOG) -> dict:
    """Загружает каталог из файла и проверяет его
    Бросает FileNotFoundError, если файла нет, и ValueError, если JSON повреждён."""
    catalog = load_catalog(path)
    return check_catalog(catalog, source_path=str(path))


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    path = Path(args[0]) if args else DEFAULT_CATALOG

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    try:
        report = check_file(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Ошибка: {exc}")
        return 2

    DEFAULT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_REPORT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"Каталог: {report['catalog_path']}")
    print(f"Источников проиндексировано: {report['sources_indexed']} из {report['sources_total']}")
    print(f"Объектов проиндексировано: {report['objects_indexed']} из {report['objects_total']}")
    print(f"Документов: {report['documents_total']} "
          f"(таблиц {report['table_documents']}, колонок {report['column_documents']})")
    print(f"Ошибок: {report['errors']}, предупреждений: {report['warnings']}")
    for issue in report["issues"]:
        print(f"[{issue['level']}] {issue['where']}: {issue['message']}")
    print(f"Отчёт записан в {DEFAULT_REPORT}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())