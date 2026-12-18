from pathlib import Path

from search_eval_queries import EVAL_QUERIES
from src.search import load_engine


K = 5
MODES = ["bm25", "semantic", "hybrid"]


def result_key(item):
    return f"{item['source']}.{item['table']}"


def precision_at_k(found, relevant, k):
    top = found[:k]
    hits = [item for item in top if item in relevant]
    return len(hits) / k


def recall_at_k(found, relevant, k):
    if not relevant:
        return 0.0

    top = found[:k]
    hits = [item for item in top if item in relevant]
    return len(hits) / len(relevant)


def evaluate_mode(engine, mode):
    rows = []

    for item in EVAL_QUERIES:
        answer = engine.search(item["query"], top_k=K, mode=mode)
        found = [result_key(result) for result in answer["results"]]
        relevant = item["relevant"]

        rows.append({
            "query": item["query"],
            "relevant": relevant,
            "found": found,
            "precision": precision_at_k(found, relevant, K),
            "recall": recall_at_k(found, relevant, K)
        })

    return rows


def average(rows, field):
    if not rows:
        return 0.0

    return sum(row[field] for row in rows) / len(rows)


def write_report(all_rows, filename):
    lines = [
        "Отчёт по поиску, неделя 2",
        f"K = {K}",
        f"Запросов: {len(EVAL_QUERIES)}",
        ""
    ]

    for mode in MODES:
        rows = all_rows[mode]
        lines.append(f"Режим: {mode}")
        lines.append(f"Средний Precision@{K}: {average(rows, 'precision'):.3f}")
        lines.append(f"Средний Recall@{K}: {average(rows, 'recall'):.3f}")
        lines.append("")

        good = [row for row in rows if row["recall"] == 1]
        partial = [row for row in rows if 0 < row["recall"] < 1]
        bad = [row for row in rows if row["recall"] == 0]

        lines.append("Удачные запросы:")

        if not good:
            lines.append("- нет")
        else:
            for row in good:
                lines.append(f"- {row['query']}")
                lines.append(f"  найдено: {', '.join(row['found']) or 'пусто'}")

        lines.append("")
        lines.append("Частично удачные запросы:")

        if not partial:
            lines.append("- нет")
        else:
            for row in partial:
                lines.append(f"- {row['query']}")
                lines.append(f"  ожидалось: {', '.join(row['relevant'])}")
                lines.append(f"  найдено: {', '.join(row['found']) or 'пусто'}")

        lines.append("")
        lines.append("Неудачные запросы:")

        if not bad:
            lines.append("- нет")
        else:
            for row in bad:
                lines.append(f"- {row['query']}")
                lines.append(f"  ожидалось: {', '.join(row['relevant'])}")
                lines.append(f"  найдено: {', '.join(row['found']) or 'пусто'}")

        lines.append("")

    Path(filename).parent.mkdir(parents=True, exist_ok=True)

    with open(filename, "w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def main():
    engine = load_engine("data/catalog.json", use_semantic=True)
    all_rows = {}

    for mode in MODES:
        print(f"Считаю метрики для режима {mode}")
        all_rows[mode] = evaluate_mode(engine, mode)
        print(
            f"{mode}: Precision@{K}={average(all_rows[mode], 'precision'):.3f}, "
            f"Recall@{K}={average(all_rows[mode], 'recall'):.3f}"
        )

    write_report(all_rows, "reports/search_report.txt")
    print("Отчёт сохранён: reports/search_report.txt")


if __name__ == "__main__":
    main()
