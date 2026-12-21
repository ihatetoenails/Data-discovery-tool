import json
import logging
import sys
from pathlib import Path

from search_eval_queries import EVAL_QUERIES
from src.search import (
    MODES,
    RRF_K,
    SEMANTIC_MIN_SCORE,
    get_model_info,
    load_engine,
    search,
)


logging.basicConfig(
    stream=sys.stderr,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


REPORT_PATH = "reports/search_check.txt"
COMPLEX_PATH = "data/complex_queries.json"
FIELDS = {"source", "table", "columns", "score", "matched_by"}
ROUND_TOLERANCE = 1e-4

DEMO_QUERIES = [
    "Где хранятся данные о клиентах?",
    "customer email",
    "клиент",
    "цена трека",
    "сотрудники",
    "genre"
]
NONSENSE_QUERIES = ["asdfghjkl qwerty", "zzzz xxxx yyyy", "лорем ипсум долор"]
EMPTY_QUERIES = ["", "   ", None, "!!!", "?"]
TOP_K_VALUES = [None, 0, 1, 10, 50, 51, -5, 2.0, 2.5, "3", "abc", True, 10**9]

lines = []


def say(text=""):
    print(text)
    lines.append(str(text))


def key(item):
    return f"{item['source']}.{item['table']}"


def short(result, count=3):
    items = result["results"][:count]

    if not items:
        return "пусто"

    return "; ".join(
        f"{key(i)} [{'+'.join(i['matched_by'])}] {i['score']}" for i in items
    )


def check_contract(result, limit, mode):
    if "query" not in result or "results" not in result:
        return ["нет полей query/results"]

    problems = []
    items = result["results"]

    if len(items) > limit:
        problems.append(f"результатов больше top_k: {len(items)} > {limit}")

    for item in items:
        missing = FIELDS - set(item)

        if missing:
            return problems + [f"нет полей {sorted(missing)}"]

        if not isinstance(item["columns"], list):
            problems.append(f"columns не список: {key(item)}")

        if not isinstance(item["score"], (int, float)):
            problems.append(f"score не число: {key(item)}")
            continue

        if not item["matched_by"] or not set(item["matched_by"]) <= {"bm25", "semantic"}:
            problems.append(f"matched_by некорректен: {key(item)} {item['matched_by']}")

        if mode in ("bm25", "semantic") and item["matched_by"] != [mode]:
            problems.append(f"matched_by не совпадает с режимом {mode}: {key(item)}")

        if mode == "semantic" and not -1.0 <= item["score"] <= 1.0:
            problems.append(f"cosine вне [-1, 1]: {key(item)} {item['score']}")

        if mode == "hybrid" and item["score"] > 2 / (RRF_K + 1) + ROUND_TOLERANCE:
            problems.append(f"RRF-оценка выше возможного максимума: {key(item)} {item['score']}")

    keys = [key(i) for i in items]
    scores = [i["score"] for i in items if isinstance(i.get("score"), (int, float))]

    if len(set(keys)) != len(keys):
        problems.append("дубликаты объектов в выдаче")

    if scores != sorted(scores, reverse=True):
        problems.append("выдача не отсортирована по score")

    return problems


def check_hybrid(engine, query, top_k):
    # независимый пересчёт RRF по спискам BM25 и semantic
    pool = max(top_k, 10)
    expected = {}

    for name, ranking in (
        ("bm25", engine._bm25_rank(query, pool)),
        ("semantic", engine._semantic_rank(query, pool)),
    ):
        for rank, (index, _score) in enumerate(ranking, start=1):
            entry = expected.setdefault(key(engine.documents[index]), {"score": 0.0, "by": []})
            entry["score"] += 1.0 / (RRF_K + rank)
            entry["by"].append(name)

    result = search(query, top_k)["results"]
    problems = []

    for item in result:
        entry = expected.get(key(item))

        if entry is None:
            problems.append(f"{key(item)} нет ни в одном из списков")
            continue

        if sorted(entry["by"]) != sorted(item["matched_by"]):
            problems.append(
                f"matched_by {key(item)}: ожидалось {entry['by']}, получено {item['matched_by']}"
            )

        if abs(entry["score"] - item["score"]) > ROUND_TOLERANCE:
            problems.append(
                f"score {key(item)}: ожидалось {entry['score']:.4f}, получено {item['score']}"
            )

    ordered = sorted(expected.values(), key=lambda v: -v["score"])[:top_k]
    want = [round(v["score"], 4) for v in ordered]
    got = [i["score"] for i in result]

    if want != got:
        problems.append(f"оценки отличаются от пересчёта: ожидалось {want}, получено {got}")

    return problems


def all_cosines(engine, query):
    ranked = engine._semantic_rank(query, len(engine.documents), min_score=-1.0)
    return {key(engine.documents[index]): score for index, score in ranked}


def section_state(engine):
    say("1. Состояние")
    say(f"Документов в индексе: {len(engine.documents)}")
    say(f"Модель: {get_model_info()}")
    say(f"Семантический поиск загружен: {engine.semantic_ready}")
    say(f"SEMANTIC_MIN_SCORE = {SEMANTIC_MIN_SCORE}")

    by_source = {}
    empty_columns = 0

    for doc in engine.documents:
        by_source[doc["source"]] = by_source.get(doc["source"], 0) + 1
        empty_columns += 0 if doc["columns"] else 1

    say(f"Таблиц по источникам: {by_source}")
    say(f"Таблиц без колонок: {empty_columns}")
    say()


def section_modes(engine):
    say("2. Три режима на демонстрационных запросах (top-3: объект [matched_by] score)")

    for query in DEMO_QUERIES:
        say(query)

        for mode in MODES:
            say(f"  {mode}: {short(engine.search(query, top_k=5, mode=mode))}")

    say()


def section_contract(engine):
    say("3. Контракт, оценки и matched_by на запросах аналитика (top_k=5)")
    problems = []
    differs_bm25 = 0
    differs_semantic = 0
    both_methods = 0

    for item in EVAL_QUERIES:
        query = item["query"]
        answers = {m: engine.search(query, top_k=5, mode=m) for m in MODES}

        for mode, answer in answers.items():
            for problem in check_contract(answer, 5, mode):
                problems.append(f"{mode} | {query} | {problem}")

        for problem in check_hybrid(engine, query, 5):
            problems.append(f"пересчёт RRF | {query} | {problem}")

        hybrid = answers["hybrid"]["results"]
        both_methods += sum(1 for i in hybrid if len(i["matched_by"]) == 2)

        if [key(i) for i in hybrid] != [key(i) for i in answers["bm25"]["results"]]:
            differs_bm25 += 1

        if [key(i) for i in hybrid] != [key(i) for i in answers["semantic"]["results"]]:
            differs_semantic += 1

    total = len(EVAL_QUERIES)
    say(f"Проблем: {len(problems)}")

    for problem in problems[:30]:
        say(f"  {problem}")

    say(f"Top-5 hybrid отличается от BM25: {differs_bm25} из {total}")
    say(f"Top-5 hybrid отличается от semantic: {differs_semantic} из {total}")
    say(f"Объектов в top-5 hybrid, найденных обоими методами: {both_methods}")
    say()


def section_threshold(engine):
    say("4. Порог семантики (cosine без отсечения)")

    if not engine.semantic_ready:
        say("Семантика не загружена, раздел пропущен")
        say()
        return

    relevant = []

    for item in EVAL_QUERIES:
        scores = all_cosines(engine, item["query"])

        for name in item["relevant"]:
            if name in scores:
                relevant.append((scores[name], item["query"], name))

    relevant.sort()
    say("Самые низкие cosine у объектов из ожиданий аналитика:")

    for score, query, name in relevant[:5]:
        say(f"  {score:.3f}  {query} -> {name}")

    say("Лучший cosine у бессмысленных запросов:")
    best_nonsense = []

    for query in NONSENSE_QUERIES:
        best = max(all_cosines(engine, query).values())
        best_nonsense.append(best)
        say(f"  {best:.3f}  {query}")

    say(f"Максимум по бессмысленным: {max(best_nonsense):.3f}")
    say(f"Минимум по ожиданиям: {relevant[0][0]:.3f}" if relevant else "Ожиданий не найдено")
    say("Порог должен быть выше максимума по бессмысленным запросам.")
    say("Если он выше минимума по ожиданиям, часть ожидаемых объектов в semantic будет потеряна.")
    say()


def section_boundaries(engine):
    say("5. Границы top_k (запрос 'customer')")

    for top_k in TOP_K_VALUES:
        try:
            result = search("customer", top_k)
            problems = check_contract(result, 50, "hybrid")
            say(f"  top_k={top_k!r}: результатов {len(result['results'])}, проблем {len(problems)}")
        except Exception as error:
            say(f"  top_k={top_k!r}: {type(error).__name__}: {error}")

    say("Пустые запросы (top_k=10)")

    for query in EMPTY_QUERIES:
        try:
            say(f"  query={query!r}: результатов {len(search(query, 10)['results'])}")
        except Exception as error:
            say(f"  query={query!r}: {type(error).__name__}: {error}")

    say("Бессмысленные запросы (ожидаемо 0 результатов)")

    for query in NONSENSE_QUERIES:
        say(
            f"  {query!r}: bm25 {len(engine.search(query, 10, 'bm25')['results'])}, "
            f"semantic {len(engine.search(query, 10, 'semantic')['results'])}, "
            f"hybrid {len(search(query, 10)['results'])}"
        )

    say("Неизвестный режим")

    try:
        engine.search("customer", 5, "unknown")
        say("  mode='unknown': ошибки нет (ожидалась ValueError)")
    except ValueError as error:
        say(f"  mode='unknown': ValueError: {error}")

    say()


def section_complex(engine):
    say("6. Сложные запросы (top-5)")
    path = Path(COMPLEX_PATH)

    if not path.exists():
        say(f"Файл {COMPLEX_PATH} не найден")
        return

    data = json.loads(path.read_text(encoding="utf-8"))
    queries = data if isinstance(data, list) else data.get("queries", [])

    for item in queries:
        say(f"{item.get('id', '?')}: {item.get('text', '')}")
        say(f"  чем сложен: {item.get('why_hard', '')}")
        say(f"  гипотезы: {item.get('hypothesis_objects')}")

        for mode in MODES:
            say(f"  {mode}: {short(engine.search(item['text'], top_k=5, mode=mode), 5)}")


def main():
    engine = load_engine("data/catalog.json", use_semantic=True)
    section_state(engine)
    section_modes(engine)
    section_contract(engine)
    section_threshold(engine)
    section_boundaries(engine)
    section_complex(engine)

    Path(REPORT_PATH).parent.mkdir(parents=True, exist_ok=True)
    Path(REPORT_PATH).write_text("\n".join(lines), encoding="utf-8")
    print(f"\nОтчёт сохранён: {REPORT_PATH}")


if __name__ == "__main__":
    main()