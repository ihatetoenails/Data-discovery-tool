# Проверяет:
# 1. Нормализация: как меняется совпадение слов в текстах документов, если учитывать регистр и CamelCase (например, customer внутри CustomerId).
# 2. Синонимы: для каждого понятия словаря сколько документов содержат его термины. Понятия без совпадений попадают в сводку, решение принимает команда.
# 3. Метки PII: подтверждены ли они значениями примеров. Метки только по имени отмечаются для ручной проверки. Расхождение с documents.py выводится отдельно.
# 4. Сложные запросы (data/complex_queries.json): сколько документов находит запрос без словаря и со словарём, какие слова не покрыты, найдены ли гипотезы объектов.

from __future__ import annotations

import json
import logging
from pathlib import Path

from src.documents import build_documents, detect_pii, load_catalog
from src.vocabulary import DEFAULT_SYNONYMS, STOPWORDS, expand_query, load_synonyms, normalize

DEFAULT_CATALOG = Path("data/catalog.json")
DEFAULT_QUERIES = Path("data/complex_queries.json")
DEFAULT_REPORT = Path("data/quality_report.json")
SAMPLE_IDS = 10
PROBES = ["customer", "email", "phone", "birth date", "first name", "unit price"]


def _padded(text: str) -> str:
    return f" {normalize(text)} "


def _has(padded: str, term: str) -> bool:
    """Термин встречается как целое слово или фраза (границы — пробелы)."""
    return f" {term} " in padded


def _index(docs) -> list[tuple[object, str]]:
    return [(doc, _padded(doc.text)) for doc in docs]


def _matching_ids(indexed, terms: list[str]) -> list[str]:
    return [doc.id for doc, text in indexed if any(_has(text, t) for t in terms)]


def _dict_items(parent, key: str) -> list[dict]:
    value = parent.get(key) if isinstance(parent, dict) else None
    if not isinstance(value, list):
        return []
    return [x for x in value if isinstance(x, dict)]


def check_normalization(docs) -> list[dict]:
    """Сравнивает наивный поиск подстроки и поиск по нормализованному тексту."""
    rows = []
    for probe in PROBES:
        naive = sum(1 for d in docs if probe in d.text.lower())
        normal = sum(1 for d in docs if _has(_padded(d.text), normalize(probe)))
        rows.append({"probe": probe, "naive_docs": naive, "normalized_docs": normal})
    return rows


def check_synonyms(groups: dict[str, list[str]], indexed) -> dict:
    result = {}
    for concept, terms in groups.items():
        rows = []
        matched: set[str] = set()
        for term in terms:
            ids = _matching_ids(indexed, [term])
            matched.update(ids)
            rows.append({"term": term, "docs": len(ids), "examples": ids[:SAMPLE_IDS]})
        result[concept] = {
            "docs_total": len(matched),
            "no_match": not matched,
            "terms": rows,
            "terms_without_match": [r["term"] for r in rows if r["docs"] == 0],
        }
    return result


def check_pii(catalog: dict, docs) -> dict:
    column_docs = {d.id: d for d in docs if d.kind == "column"}
    rows: list[dict] = []
    mismatches: list[dict] = []

    for source in _dict_items(catalog, "sources"):
        sid = source.get("source_id")
        for obj in _dict_items(source, "objects"):
            table = obj.get("name")
            if not isinstance(sid, str) or not isinstance(table, str):
                continue
            samples = _dict_items(obj, "sample_rows")
            for col in _dict_items(obj, "columns"):
                cname = col.get("name")
                if not isinstance(cname, str):
                    continue
                values = [row.get(cname) for row in samples]
                filled = sum(1 for v in values if v not in (None, ""))
                by_name = detect_pii(cname, [])      # только подсказка по имени
                by_values = detect_pii("", values)   # только подтверждение значениями
                expected = by_name + by_values
                if not expected:
                    continue

                col_id = f"{sid}:{table}:{cname}"
                doc = column_docs.get(col_id)
                if doc is not None and doc.pii != expected:
                    mismatches.append({"id": col_id, "expected": expected, "documents_py": doc.pii})

                if by_values:
                    status = "подтверждено значениями"
                elif filled == 0:
                    status = "только по имени; примеров нет, нужна ручная проверка"
                else:
                    status = "только по имени; примеры не подтверждают, нужна ручная проверка"

                rows.append({
                    "id": col_id,
                    "hints": expected,
                    "filled_examples": filled,
                    "status": status,
                    "manual_check": not by_values,
                })

    return {
        "columns": rows,
        "mismatches": mismatches,
        "manual_check_count": sum(1 for r in rows if r["manual_check"]),
    }


def check_queries(queries: list[dict], groups: dict[str, list[str]], indexed) -> list[dict]:
    group_words = {w for terms in groups.values() for t in terms for w in t.split()}
    catalog_text = " ".join(text for _, text in indexed)
    rows = []

    for q in queries:
        qid = q.get("id")
        text = q.get("text")
        if not isinstance(text, str) or not text.strip():
            rows.append({"id": qid, "error": "пустой текст запроса"})
            continue

        exp = expand_query(text, groups)
        words = exp["tokens"]
        expanded_terms = list(dict.fromkeys(words + exp["terms"]))
        base_ids = _matching_ids(indexed, words)
        exp_ids = _matching_ids(indexed, expanded_terms)
        uncovered = [w for w in words if w not in group_words and not _has(catalog_text, w)]

        raw_hyp = q.get("hypothesis_objects")
        hyp = [h for h in raw_hyp if isinstance(h, str)] if isinstance(raw_hyp, list) else []

        rows.append({
            "id": qid,
            "text": text,
            "why_hard": q.get("why_hard", ""),
            "concepts": exp["concepts"],
            "words": words,
            "uncovered_words": uncovered,
            "docs_without_dictionary": len(base_ids),
            "docs_with_dictionary": len(exp_ids),
            "status": "нет совпадений" if not exp_ids else "есть совпадения",
            "examples": exp_ids[:SAMPLE_IDS],
            "hypothesis_found": [h for h in hyp if h in exp_ids],
            "hypothesis_missing": [h for h in hyp if h not in exp_ids],
        })
    return rows


def summarize(report: dict) -> dict:
    return {
        "concepts_without_match": [c for c, v in report["synonyms"].items() if v["no_match"]],
        "pii_manual_check": report["pii"]["manual_check_count"],
        "pii_mismatches": len(report["pii"]["mismatches"]),
        "queries_without_results": [q["id"] for q in report["queries"] if q.get("status") == "нет совпадений"],
        "queries_with_uncovered_words": [q["id"] for q in report["queries"] if q.get("uncovered_words")],
        "hypothesis_missing": sum(len(q.get("hypothesis_missing", [])) for q in report["queries"]),
    }


def _load_queries(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"Файл запросов не найден: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Файл запросов повреждён: {path}: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError(f"{path}: ожидается список запросов")
    return [q for q in data if isinstance(q, dict)]


def run(catalog_path=DEFAULT_CATALOG, queries_path=DEFAULT_QUERIES,
        synonyms_path=DEFAULT_SYNONYMS) -> dict:
    catalog = load_catalog(catalog_path)
    docs = build_documents(catalog)
    indexed = _index(docs)
    groups = load_synonyms(synonyms_path)
    queries = _load_queries(Path(queries_path))

    report = {
        "catalog_path": str(catalog_path),
        "documents_total": len(docs),
        "normalization": check_normalization(docs),
        "synonyms": check_synonyms(groups, indexed),
        "pii": check_pii(catalog, docs),
        "queries": check_queries(queries, groups, indexed),
    }
    report["summary"] = summarize(report)
    return report


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    try:
        report = run()
    except (FileNotFoundError, ValueError) as exc:
        print(f"Ошибка: {exc}")
        return 2

    DEFAULT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    s = report["summary"]
    print(f"Документов в каталоге: {report['documents_total']}")
    print("Понятия словаря без совпадений: " + (", ".join(s["concepts_without_match"]) or "нет"))
    print(f"Метки PII для ручной проверки: {s['pii_manual_check']}")
    print(f"Расхождения меток с documents.py: {s['pii_mismatches']}")
    print("Запросы без результатов: " + (", ".join(s["queries_without_results"]) or "нет"))
    print("Запросы с непокрытыми словами: " + (", ".join(s["queries_with_uncovered_words"]) or "нет"))
    print(f"Гипотезы объектов, не найденные запросами: {s['hypothesis_missing']}")
    print(f"Отчёт записан в {DEFAULT_REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())