# Data Discovery Tool

Проект собирает метаданные из базы и файлов, сохраняет каталог и ищет таблицы по текстовому запросу.

## Структура

- `src/` — коннекторы, каталог, поиск
- `data/` — Chinook, CSV/Parquet и `catalog.json`
- `tests/` — тесты
- `config.yaml` — источники данных
- `main.py` — сбор каталога и поиск
- `evaluate_search.py` — сравнение BM25, semantic и hybrid

## Установка

```
pip install -r requirements.txt
```

## Запуск

Собрать каталог и выполнить тестовые вопросы:

```
python main.py
```

Найти таблицы по своему запросу:

```
python main.py --query "Где хранятся данные о клиентах?"
```

Если каталог уже собран:

```
python main.py --skip-scan --query "Найди сотрудников"
```

Проверить каталог:

```
python validate_catalog.py
```

## Поиск

Функция `search(query, top_k=10)` возвращает JSON:

```
{
  "query": "найти данные о клиентах",
  "results": [
    {
      "source": "chinook_db",
      "table": "Customer",
      "columns": ["CustomerId", "FirstName", "Email"],
      "score": 0.03,
      "matched_by": ["bm25", "semantic"]
    }
  ]
}
```

Используются три режима:

- BM25 — поиск по ключевым словам
- semantic — локальная модель `paraphrase-multilingual-MiniLM-L12-v2` из sentence-transformers
- hybrid — объединение двух списков через Reciprocal Rank Fusion

Модель скачивается при первом запуске. Нужен интернет только для этой загрузки.

Сравнить методы и посчитать Precision@5 и Recall@5:

```
python evaluate_search.py
```

Отчёт появится в `reports/search_report.txt`.

## Тесты

```
pytest -v
```

## PostgreSQL

По умолчанию проект работает с SQLite `data/chinook.db` и папкой `data/files`.
Если нужна отдельная база, её можно поднять командой:

```
docker compose up -d
```


## MCP-сервер

MCP-сервер предоставляет три инструмента:
`listSources` — возвращает список источников данных и количество таблиц.
`search` — ищет таблицы и колонки через существующий гибридный поиск BM25 + semantic.
`getSchema` — возвращает схему таблицы без примеров и значений исходных строк.

Сервер использует существующий каталог `data/catalog.json`.
Каталог загружается один раз, а поисковый движок использует тот же объект DataCatalog.
Логи направляются в stderr.
stdout используется для протокола MCP stdio.

### Установка

Установить зависимости:

```bash
pip install -r requirements.txt
