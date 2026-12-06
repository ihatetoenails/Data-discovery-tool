import json


def validate_catalog(data):
    errors = []

    if isinstance(data, dict):
        sources = data.get("sources")
    elif isinstance(data, list):
        sources = data
    else:
        return ["Каталог должен быть JSON-объектом или списком источников"]

    if not isinstance(sources, list):
        return ["Поле 'sources' должно быть списком"]

    if not sources:
        errors.append("Список источников пуст")

    for source_number, source in enumerate(sources, start=1):
        prefix = f"Источник {source_number}"

        if not isinstance(source, dict):
            errors.append(f"{prefix}: должен быть словарём")
            continue

        for field in ("source_id", "source_type"):
            value = source.get(field)

            if not isinstance(value, str) or not value.strip():
                errors.append(f"{prefix}: отсутствует или пустое поле '{field}'")

        tables = source.get("tables")

        if not isinstance(tables, list):
            errors.append(f"{prefix}: поле 'tables' должно быть списком")
            continue

        if not tables:
            errors.append(f"{prefix}: список таблиц пуст")

        for table_number, table in enumerate(tables, start=1):
            table_prefix = f"{prefix}, таблица {table_number}"

            if not isinstance(table, dict):
                errors.append(f"{table_prefix}: должна быть словарём")
                continue

            name = table.get("name")

            if not isinstance(name, str) or not name.strip():
                errors.append(f"{table_prefix}: отсутствует имя таблицы")

            columns = table.get("columns")

            if not isinstance(columns, list):
                errors.append(f"{table_prefix}: поле 'columns' должно быть списком")
            else:
                if not columns:
                    errors.append(f"{table_prefix}: список колонок пуст")

                for column_number, column in enumerate(columns, start=1):
                    column_prefix = f"{table_prefix}, колонка {column_number}"

                    if not isinstance(column, dict):
                        errors.append(f"{column_prefix}: должна быть словарём")
                        continue

                    for field in ("name", "type"):
                        value = column.get(field)

                        if not isinstance(value, str) or not value.strip():
                            errors.append(
                                f"{column_prefix}: отсутствует или пустое поле '{field}'"
                            )

            row_count = table.get("row_count")

            if (
                not isinstance(row_count, int)
                or isinstance(row_count, bool)
                or row_count < 0
            ):
                errors.append(f"{table_prefix}: неверное значение 'row_count'")

            examples = table.get("examples", table.get("sample_rows"))

            if not isinstance(examples, list):
                errors.append(f"{table_prefix}: поле примеров должно быть списком")

    return errors


def validate_catalog_file(filename):
    with open(filename, "r", encoding="utf-8") as file:
        data = json.load(file)

    return validate_catalog(data)