from src.datacatalog import DataCatalog
from search_questions import search_questions


def main():

    catalog = DataCatalog()

    catalog.load_from_json("data/catalog.json")

    print("Каталог успешно загружен")

    print("\nСписок источников:")

    for source in catalog.get_sources():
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


if __name__ == "__main__":
    main()