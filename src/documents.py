# Каждая таблица и каждая колонка становятся документом. У документа есть:
# текст для индексации (text);
# ссылка на исходный объект каталога (source_id, table, column);
# список колонок и подсказки о персональных данных (pii).

from __future__ import annotations

import dataclasses
import json
import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_CATALOG = Path("data/catalog.json")
UNKNOWN_TYPE = "неизвестен"
UNKNOWN_ROWS = "неизвестно"
MAX_EXAMPLES = 5
MAX_EXAMPLE_LEN = 50

# Токены из имени колонки (после разбиения по регистру и разделителям), которые намекают на персональные данные.
PII_NAME_TOKENS = frozenset({
    "email", "mail", "phone", "tel", "telephone", "mobile", "passport",
    "birth", "birthday", "birthdate", "address", "ssn",
    "телефон", "почта", "паспорт", "адрес", "рождения",
})
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
PHONE_RE = re.compile(r"\+?[\d\s\-()]+")

@dataclass
class Document:
    id: str                       # source:table или source:table:column
    kind: str                     # "table" или "column"
    source_id: str
    source_type: str
    table: str                    # имя таблицы или файла (ссылка на объект каталога)
    column: str | None = None     # имя колонки; для таблицы None
    data_type: str | None = None  # тип колонки; для таблицы None
    columns: list[str] = field(default_factory=list)
    pii: list[str] = field(default_factory=list)
    text: str = ""

def _str_field(value) -> str:
    """Имя или идентификатор: строка без пробелов по краям, иначе пустая строка."""
    return value.strip() if isinstance(value, str) else ""

def _clean_value(value) -> str:
    """Значение из примера: None становится пустой строкой, остальное переводится в строку."""
    return "" if value is None else str(value).strip()

def _name_tokens(name: str) -> set[str]:
    """CustomerId -> {'customer', 'id'}; Address_Line -> {'address', 'line'}."""
    spaced = re.sub(r"(?<=[a-zа-яё])(?=[A-ZА-ЯЁ])", "_", name)
    return {t for t in re.split(r"[\W_]+", spaced.lower()) if t}

def _is_phone(value: str) -> bool:
    if not PHONE_RE.fullmatch(value):
        return False
    return 10 <= sum(ch.isdigit() for ch in value) <= 15

def detect_pii(column_name: str, raw_values) -> list[str]:
    """Возвращает подсказки о персональных данных: name_hint, email, phone.

    Это эвристика, а не проверка. Подсказка email или phone ставится,
    только если все непустые примеры подходят под шаблон.
    """
    hints: list[str] = []
    if _name_tokens(column_name) & PII_NAME_TOKENS:
        hints.append("name_hint")

    values = [v for v in (_clean_value(x) for x in raw_values) if v]
    if values:
        if all(EMAIL_RE.fullmatch(v) for v in values):
            hints.append("email")
        elif all(_is_phone(v) for v in values):
            hints.append("phone")
    return hints

def _table_doc(source_id, source_type, name, columns, row_count, table_pii) -> Document:
    cols_text = ", ".join(f"{c['name']} ({c['type']})" for c in columns) or "нет"
    rows_text = str(row_count) if row_count is not None else UNKNOWN_ROWS
    text = (
        f"Таблица {name} из источника {source_id} ({source_type}). "
        f"Колонки: {cols_text}. Строк: {rows_text}."
    )
    if table_pii:
        text += f" Признаки персональных данных: {', '.join(table_pii)}."
    return Document(
        id=f"{source_id}:{name}",
        kind="table",
        source_id=source_id,
        source_type=source_type,
        table=name,
        columns=[c["name"] for c in columns],
        pii=table_pii,
        text=text,
    )

def _column_doc(source_id, source_type, table, col, values, pii) -> Document:
    examples: list[str] = []
    for v in values:
        s = _clean_value(v)
        if not s:
            continue
        examples.append(s[:MAX_EXAMPLE_LEN])
        if len(examples) == MAX_EXAMPLES:
            break

    examples_text = ", ".join(examples) if examples else "нет"
    text = (
        f"Колонка {col['name']} таблицы {table} из источника {source_id} ({source_type}). "
        f"Тип: {col['type']}. Примеры значений: {examples_text}."
    )
    if pii:
        text += f" Признаки персональных данных: {', '.join(pii)}."
    return Document(
        id=f"{source_id}:{table}:{col['name']}",
        kind="column",
        source_id=source_id,
        source_type=source_type,
        table=table,
        column=col["name"],
        data_type=col["type"],
        columns=[col["name"]],
        pii=pii,
        text=text,
    )

def _object_to_documents(source_id: str, source_type: str, obj, where: str) -> list[Document]:
    """Один объект каталога -> документ таблицы и документы его колонок.

    Некорректные части пропускаются с предупреждением, остальное индексируется.
    """
    if not isinstance(obj, dict):
        log.warning("%s: запись объекта не словарь, пропущена", where)
        return []

    name = _str_field(obj.get("name"))
    if not name:
        log.warning("%s: нет имени объекта, объект пропущен", where)
        return []

    where = f"{where} ({name})"

    columns_raw = obj.get("columns", [])
    if not isinstance(columns_raw, list):
        log.warning("%s: columns не список, колонки не индексируются", where)
        columns_raw = []

    columns: list[dict] = []
    for pos, col in enumerate(columns_raw):
        if not isinstance(col, dict) or not _str_field(col.get("name")):
            log.warning("%s: колонка %d без имени, пропущена", where, pos)
            continue
        columns.append({
            "name": _str_field(col["name"]),
            "type": _str_field(col.get("type")) or UNKNOWN_TYPE,
        })

    row_count = obj.get("row_count")
    if isinstance(row_count, bool) or not isinstance(row_count, int) or row_count < 0:
        row_count = None

    samples = obj.get("sample_rows", [])
    if not isinstance(samples, list):
        samples = []
    samples = [row for row in samples if isinstance(row, dict)]

    table_pii: list[str] = []
    column_docs: list[Document] = []
    for col in columns:
        values = [row.get(col["name"]) for row in samples]
        pii = detect_pii(col["name"], values)
        table_pii.extend(f"{col['name']}:{hint}" for hint in pii)
        column_docs.append(_column_doc(source_id, source_type, name, col, values, pii))

    table = _table_doc(source_id, source_type, name, columns, row_count, table_pii)
    return [table, *column_docs]

def build_documents(catalog) -> list[Document]:
    """Строит список документов из каталога (словаря, загруженного из JSON)."""
    if not isinstance(catalog, dict) or not isinstance(catalog.get("sources"), list):
        log.warning("в каталоге нет списка sources, индексировать нечего")
        return []

    docs: list[Document] = []
    seen: set[str] = set()

    for pos, source in enumerate(catalog["sources"]):
        if not isinstance(source, dict):
            log.warning("sources[%d]: запись источника не словарь, пропущена", pos)
            continue

        source_id = _str_field(source.get("source_id"))
        if not source_id:
            log.warning("sources[%d]: нет source_id, источник пропущен", pos)
            continue

        source_type = _str_field(source.get("source_type")) or UNKNOWN_TYPE
        objects = source.get("objects", [])
        if not isinstance(objects, list):
            log.warning("источник %s: objects не список, источник пропущен", source_id)
            continue

        for opos, obj in enumerate(objects):
            where = f"источник {source_id}, objects[{opos}]"
            for doc in _object_to_documents(source_id, source_type, obj, where):
                if doc.id in seen:
                    log.warning("повторный id %s, документ пропущен", doc.id)
                    continue
                seen.add(doc.id)
                docs.append(doc)

    return docs

def load_catalog(path: Path | str = DEFAULT_CATALOG) -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Файл каталога не найден: {path}. Сначала выполните: python -m src.build_catalog"
        )
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Файл каталога повреждён: {path}: {exc}") from exc

def load_documents(path: Path | str = DEFAULT_CATALOG) -> list[Document]:
    """Точка входа для поискового модуля: читает каталог и возвращает документы."""
    return build_documents(load_catalog(path))

def documents_to_dicts(docs: list[Document]) -> list[dict]:
    """Документы в виде словарей для JSON и передачи между модулями."""
    return [dataclasses.asdict(d) for d in docs]

def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    args = sys.argv[1:] if argv is None else argv
    path = Path(args[0]) if args else DEFAULT_CATALOG

    try:
        docs = load_documents(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Ошибка: {exc}")
        return 2

    tables = sum(d.kind == "table" for d in docs)
    print(f"Документов: {len(docs)} (таблиц {tables}, колонок {len(docs) - tables})")
    for doc in docs[:3]:
        print(f"- {doc.id}: {doc.text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())