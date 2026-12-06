import argparse

from src.catalog_validator import validate_catalog_file


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "filename",
        nargs="?",
        default="data/catalog.json"
    )

    args = parser.parse_args()

    try:
        errors = validate_catalog_file(args.filename)
    except (OSError, ValueError) as error:
        print(f"Ошибка проверки каталога: {error}")
        return 1

    if errors:
        print("Найдены ошибки:")

        for error in errors:
            print(f"- {error}")

        return 1

    print("Каталог успешно прошёл проверку!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())