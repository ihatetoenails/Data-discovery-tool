#normalize(): приводит текст к одному виду. Регистр, ё→е, разбор CamelCase (CustomerId -> customer id), знаки и подчёркивания заменяются пробелами.
#STOPWORDS: служебные слова и слова структуры документов, которые не помогают поиску.
#load_synonyms(): читает data/synonyms.json. Поля, которые не являются списком (например, "_примечание"), пропускаются.
#expand_query(): находит понятия в запросе по фразам и возвращает все их термины.

from __future__ import annotations

import json
import re
from pathlib import Path

DEFAULT_SYNONYMS = Path("data/synonyms.json")

_CAMEL_RE = re.compile(r"(?<=[a-zа-яё])(?=[A-ZА-ЯЁ])")
_NON_WORD_RE = re.compile(r"[^\w\s]|_")
_SPACES_RE = re.compile(r"\s+")

STOPWORDS = frozenset({
    # служебные слова
    "и", "в", "во", "на", "о", "об", "по", "с", "со", "из", "к", "у", "от", "для",
    "а", "но", "или", "не", "ли", "что", "как", "то", "это", "все", "всё", "мне",
    "the", "a", "an", "of", "in", "on", "and", "or", "to", "is", "are", "for", "with", "from", "by",
    # вопросы и глаголы запроса
    "где", "кто", "какие", "какой", "какая", "какое", "сколько", "есть", "можно",
    "найти", "найди", "покажи", "показать", "посмотреть", "хранятся", "хранится",
    "информацию", "информация",
    # общее слово, в текстах каталога как отдельное не встречается
    "данные",
    "where", "which", "find", "show",
    # слова структуры документов: есть почти в каждом тексте каталога
    "таблица", "таблицы", "таблице", "таблиц",
    "колонка", "колонки", "колонок", "колонке",
    "источник", "источника", "тип", "признаки", "примеры", "значений", "значения",
})


def normalize(text) -> str:
    """Приводит текст к единому виду для сравнения.

    'Где хранятся CustomerId и E-mail клиентов?' -> 'где хранятся customer id и e mail клиентов'
    """
    if not isinstance(text, str):
        return ""
    s = _CAMEL_RE.sub(" ", text)
    s = s.lower().replace("ё", "е")
    s = _NON_WORD_RE.sub(" ", s)
    return _SPACES_RE.sub(" ", s).strip()


def load_synonyms(path: Path | str = DEFAULT_SYNONYMS) -> dict[str, list[str]]:
    """Читает словарь вида {понятие: [термины]}. Термины сразу нормализуются."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Словарь синонимов не найден: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Словарь синонимов повреждён: {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: ожидается объект вида {{понятие: [термины]}}")

    groups: dict[str, list[str]] = {}
    for concept, terms in raw.items():
        if not isinstance(terms, list):  # например, "_примечание"
            continue
        clean: list[str] = []
        for term in terms:
            n = normalize(term)
            if n and n not in clean:
                clean.append(n)
        if clean:
            groups[concept] = clean
    return groups


def expand_query(query: str, groups: dict[str, list[str]]) -> dict:
    """Находит понятия в запросе и возвращает все их термины.

    Возвращает:
      tokens   — слова запроса без стоп-слов;
      concepts — понятия, найденные по фразам запроса;
      terms    — все термины найденных понятий.
    """
    norm = normalize(query)
    padded = f" {norm} "
    tokens = [t for t in norm.split() if t not in STOPWORDS]

    concepts = sorted(
        concept
        for concept, terms in groups.items()
        if any(f" {t} " in padded for t in terms)
    )

    terms: list[str] = []
    for concept in concepts:
        for t in groups[concept]:
            if t not in terms:
                terms.append(t)

    return {"tokens": tokens, "concepts": concepts, "terms": terms}