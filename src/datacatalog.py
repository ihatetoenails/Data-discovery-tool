import json
import re


class DataCatalog:

    def __init__(self):
        self.sources = []
        self.table_index = {}
        self.column_index = {}

    def add_source(self, source):

        if not isinstance(source, dict):
            raise TypeError("Источник должен быть словарём")

        required_fields = ["source_id", "source_type", "tables"]

        for field in required_fields:
            if field not in source:
                raise ValueError(f"Отсутствует поле: {field}")

        if not isinstance(source["tables"], list):
            raise TypeError("Tables должен быть списком")

        self.sources.append(source)

        self.table_index.clear()
        self.column_index.clear()

    def get_sources(self):

        return self.sources

    def get_schema(self, name):

        name = name.strip().casefold()

        for source in self.sources:
            for table in source["tables"]:

                if table["name"].casefold() == name:
                    return table

        return None

    def load_from_json(self, filename):

        with open(filename, "r", encoding="utf-8") as file:
            data = json.load(file)

        if isinstance(data, dict):
            data = data.get("sources", [data])

        if not isinstance(data, list):
            raise ValueError("Неверный формат JSON")

        self.sources = []
        self.table_index = {}
        self.column_index = {}

        for source in data:
            self.add_source(source)

        self.build_indexes()

    def tokenize(self, text):

        return re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9_]+", text.casefold())

    def build_indexes(self):

        self.table_index = {}
        self.column_index = {}

        for source in self.sources:

            for table in source["tables"]:

                table_name = table["name"]

                table_info = {
                    "source_id": source["source_id"],
                    "source_type": source["source_type"],
                    "table_name": table_name
                }

                for word in self.tokenize(table_name):

                    self.table_index.setdefault(word, []).append(table_info)

                for column in table.get("columns", []):

                    column_name = column["name"]

                    column_info = {
                        "source_id": source["source_id"],
                        "table_name": table_name,
                        "column_name": column_name
                    }

                    for word in self.tokenize(column_name):

                        self.column_index.setdefault(word, []).append(column_info)

    def search_tables(self, keyword):

        words = self.tokenize(keyword)
        results = []

        for word in words:
            results.extend(self.table_index.get(word, []))

        unique_results = []

        for result in results:
            if result not in unique_results:
                unique_results.append(result)

        return unique_results

    def search_columns(self, keyword):

        words = self.tokenize(keyword)
        results = []

        for word in words:
            results.extend(self.column_index.get(word, []))

        unique_results = []

        for result in results:
            if result not in unique_results:
                unique_results.append(result)

        return unique_results