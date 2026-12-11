import json

from src.datacatalog import DataCatalog
from search_questions import search_questions
from src.search import SearchEngine


def main():
    
    catalog = DataCatalog()

    catalog.load_from_json("data/catalog.json")

    print("Каталог успешно загружен")

    sources = catalog.get_sources()

    print("\nСписок источников:")

    for source in sources:
        print(source["source_id"])

    print("\nПоиск таблиц:")

    results = catalog.search_tables("Customer")

    for result in results:
        print(result)

    print("\nПоиск колонок:")

    results = catalog.search_columns("Email")

    for result in results:
        print(result)

    print("\nТестовые вопросы:")

    for number, question in enumerate(search_questions, start=1):
        print(f"{number}. {question}")

    engine = SearchEngine(sources)

    query = input("\nВведите поисковый запрос: ")

    for method in ["bm25", "semantic", "hybrid"]:
        result = engine.search(
            query,
            top_k=5,
            method=method
        )

        print(f"\nРезультаты метода {method}:")

        print(json.dumps(
            result,
            ensure_ascii=False,
            indent=4
        ))


if __name__ == "__main__":
    main()