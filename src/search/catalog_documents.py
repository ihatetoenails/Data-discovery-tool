def build_documents(sources):
    documents = []

    for source in sources:
        if not isinstance(source, dict):
            continue

        source_id = source.get("source_id", "")
        source_type = source.get("source_type", "")
        tables = source.get("tables", [])

        if not isinstance(tables, list):
            continue

        for table in tables:
            if not isinstance(table, dict):
                continue

            table_name = table.get("name", "")

            if not isinstance(table_name, str) or not table_name.strip():
                continue

            columns = table.get("columns", [])

            if not isinstance(columns, list):
                columns = []

            valid_columns = []
            column_text = []

            for column in columns:
                if not isinstance(column, dict):
                    continue

                name = column.get("name", "")
                column_type = column.get("type", "")

                if not isinstance(name, str) or not name.strip():
                    continue

                valid_columns.append(name)
                column_text.append(f"{name} {column_type}")

            description = table.get("description", "")

            if not isinstance(description, str):
                description = ""

            text = " ".join([
                str(source_id),
                str(source_type),
                table_name,
                " ".join(column_text),
                description
            ])

            documents.append({
                "source": source_id,
                "source_type": source_type,
                "table": table_name,
                "columns": valid_columns,
                "text": text
            })

    return documents