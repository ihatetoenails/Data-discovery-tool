#Считает по data/catalog.json факты, на которых основано решение о признаках:
#имена: частые слова в именах таблиц и колонок, имена, которые повторяются в разных таблицах;
#типы: распределение по группам (текст, число, дата/время, логический, неизвестно, другое);
#статистика: сколько объектов с числом строк, сколько колонок с примерами значений;
#метки PII: сколько колонок получили каждую подсказку (считает documents.py).

from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from pathlib import Path

from src.documents import build_documents, load_catalog
from src.vocabulary import STOPWORDS, normalize

DEFAULT_CATALOG = Path("data/catalog.json")
DEFAULT_PROFILE = Path("data/catalog_profile.json")

# Порядок важен: побеждает первая подходящая группа.
TYPE_GROUPS = [
    ("неизвестно", ("неизвест",)),
    ("дата/время", ("date", "time")),
    ("логический", ("bool",)),
    ("текст", ("char", "text", "string", "clob")),
    ("число", ("int", "real", "float", "double", "numeric", "decimal", "number", "money")),
]


def type_group(type_name) -> str:
    low = type_name.lower() if isinstance(type_name, str) else ""
    if not low.strip():
        return "неизвестно"
    for group, keys in TYPE_GROUPS:
        if any(key in low for key in keys):
            return group
    return "другое"


def _words(name: str) -> list[str]:
    return [w for w in normalize(name).split() if w not in STOPWORDS]


def _dict_items(parent, key: str) -> list[dict]:
    value = parent.get(key) if isinstance(parent, dict) else None
    if not isinstance(value, list):
        return []
    return [x for x in value if isinstance(x, dict)]


def profile(catalog: dict) -> dict:
    docs = build_documents(catalog)

    sources = 0
    objects = 0
    columns = 0
    objects_with_error = 0
    objects_with_row_count = 0
    columns_with_samples = 0
    type_counter: Counter = Counter()
    word_counter: Counter = Counter()
    column_places: dict[str, list[str]] = defaultdict(list)

    for source in _dict_items(catalog, "sources"):
        sources += 1
        sid = source.get("source_id")
        for obj in _dict_items(source, "objects"):
            name = obj.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            objects += 1
            word_counter.update(_words(name))
            if obj.get("error"):
                objects_with_error += 1
            row_count = obj.get("row_count")
            if isinstance(row_count, int) and not isinstance(row_count, bool):
                objects_with_row_count += 1

            samples = _dict_items(obj, "sample_rows")
            for col in _dict_items(obj, "columns"):
                cname = col.get("name")
                if not isinstance(cname, str) or not cname.strip():
                    continue
                columns += 1
                word_counter.update(_words(cname))
                type_counter[type_group(col.get("type"))] += 1
                column_places[cname].append(f"{sid}:{name}")
                values = [row.get(cname) for row in samples]
                if any(v not in (None, "") for v in values):
                    columns_with_samples += 1

    pii_counter: Counter = Counter()
    for doc in docs:
        if doc.kind == "column":
            pii_counter.update(doc.pii)

    repeated = {n: places for n, places in column_places.items() if len(places) > 1}
    repeated = dict(sorted(repeated.items(), key=lambda kv: -len(kv[1])))

    return {
        "sources": sources,
        "objects": objects,
        "columns": columns,
        "objects_with_error": objects_with_error,
        "objects_with_row_count": objects_with_row_count,
        "columns_with_samples": columns_with_samples,
        "share_columns_with_samples": round(columns_with_samples / columns, 2) if columns else 0.0,
        "types": dict(type_counter.most_common()),
        "top_name_words": word_counter.most_common(20),
        "repeated_column_names": repeated,
        "pii_hints": dict(pii_counter),
        "documents_total": len(docs),
    }


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    try:
        catalog = load_catalog(DEFAULT_CATALOG)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Ошибка: {exc}")
        return 2

    result = profile(catalog)
    DEFAULT_PROFILE.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_PROFILE.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Источников: {result['sources']}, объектов: {result['objects']}, колонок: {result['columns']}")
    print(f"Объектов с ошибкой сборки: {result['objects_with_error']}")
    print(f"Объектов с числом строк: {result['objects_with_row_count']} из {result['objects']}")
    print(f"Колонок с примерами значений: {result['columns_with_samples']} из {result['columns']} "
          f"({result['share_columns_with_samples']:.0%})")
    print(f"Типы колонок: {result['types']}")
    print("Частые слова в именах: " + ", ".join(f"{w} ({n})" for w, n in result["top_name_words"][:10]))
    print("Имена колонок в нескольких объектах:")
    for name, places in list(result["repeated_column_names"].items())[:10]:
        print(f"  {name}: {len(places)} объектов")
    print(f"Метки PII в колонках: {result['pii_hints'] or 'нет'}")
    print(f"Профиль записан в {DEFAULT_PROFILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())