import json
import math
import re

import numpy as np

from src.datacatalog import DataCatalog


MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
MODEL_VERSION = "sentence-transformers"
RRF_K = 60

SYNONYMS = {
    "клиент": ["customer", "client"],
    "клиенты": ["customer", "client"],
    "покупател": ["customer"],
    "сотрудник": ["employee", "staff"],
    "работник": ["employee"],
    "персонал": ["employee"],
    "почт": ["email", "mail"],
    "email": ["почта", "mail"],
    "телефон": ["phone", "fax"],
    "phone": ["телефон", "fax"],
    "заказ": ["invoice", "order"],
    "invoice": ["заказ", "order"],
    "транзакц": ["invoice", "invoiceline", "transaction"],
    "платеж": ["invoice", "payment", "total"],
    "оплат": ["invoice", "payment", "total"],
    "трек": ["track", "song"],
    "песн": ["track", "song"],
    "альбом": ["album"],
    "артист": ["artist"],
    "исполнител": ["artist"],
    "жанр": ["genre"],
    "плейлист": ["playlist"],
    "адрес": ["address"],
    "город": ["city"],
    "страна": ["country"],
    "компани": ["company"],
    "сумм": ["total"],
    "цен": ["price", "unitprice"]
}


def tokenize(text):
    if not text:
        return []

    text = str(text)
    text = re.sub(r"([a-zа-яё])([A-Z])", r"\1 \2", text)
    text = text.casefold()
    text = text.replace("_", " ").replace("-", " ")
    return re.findall(r"[a-zа-яё0-9]+", text)


def expand_tokens(tokens):
    result = list(tokens)

    for token in tokens:
        for key, values in SYNONYMS.items():
            if key in token:
                result.extend(values)

    unique = []

    for token in result:
        if token not in unique:
            unique.append(token)

    return unique


def table_to_text(source, table):
    parts = [
        source.get("source_id", ""),
        source.get("source_type", ""),
        table.get("name", "")
    ]

    for column in table.get("columns", []):
        if not isinstance(column, dict):
            continue

        parts.append(column.get("name", ""))
        parts.append(column.get("type", ""))
        parts.extend(column.get("tags", []))

    return " ".join(str(part) for part in parts if part)


def collect_documents(catalog):
    documents = []

    for source in catalog.get_sources():
        if not isinstance(source, dict):
            continue

        source_id = source.get("source_id") or "unknown"
        tables = source.get("tables") or []

        if not isinstance(tables, list):
            continue

        for table in tables:
            if not isinstance(table, dict):
                continue

            table_name = table.get("name")

            if not table_name:
                continue

            columns = []

            for column in table.get("columns") or []:
                if isinstance(column, dict) and column.get("name"):
                    columns.append(column["name"])

            documents.append({
                "source": source_id,
                "table": table_name,
                "columns": columns,
                "text": table_to_text(source, table)
            })

    return documents


class BM25:
    def __init__(self, corpus):
        self.corpus = corpus
        self.k1 = 1.5
        self.b = 0.75
        self.doc_len = [len(doc) for doc in corpus]
        self.avgdl = sum(self.doc_len) / max(len(corpus), 1)
        self.tf = []
        self.df = {}

        for doc in corpus:
            counts = {}

            for token in doc:
                counts[token] = counts.get(token, 0) + 1

            self.tf.append(counts)

            for token in counts:
                self.df[token] = self.df.get(token, 0) + 1

        self.n = len(corpus)

    def score(self, query_tokens, index):
        score = 0.0
        freqs = self.tf[index]
        doc_len = self.doc_len[index]

        for token in query_tokens:
            if token not in freqs:
                continue

            df = self.df.get(token, 0)
            idf = math.log(1 + (self.n - df + 0.5) / (df + 0.5))
            freq = freqs[token]
            denom = freq + self.k1 * (1 - self.b + self.b * doc_len / max(self.avgdl, 1))
            score += idf * (freq * (self.k1 + 1) / denom)

        return score

    def search(self, query_tokens, top_k):
        scored = []

        for index in range(self.n):
            scored.append((index, self.score(query_tokens, index)))

        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]


class SearchEngine:
    def __init__(self, catalog, use_semantic=True):
        self.catalog = catalog
        self.documents = collect_documents(catalog)
        self.corpus = [expand_tokens(tokenize(doc["text"])) for doc in self.documents]
        self.bm25 = BM25(self.corpus)
        self.use_semantic = use_semantic
        self.model = None
        self.embeddings = None

        if use_semantic and self.documents:
            self._load_semantic()

    def _load_semantic(self):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(MODEL_NAME)
        texts = [doc["text"] for doc in self.documents]
        self.embeddings = self.model.encode(texts, convert_to_numpy=True)

    def _bm25_rank(self, query, top_k):
        tokens = expand_tokens(tokenize(query))
        ranked = self.bm25.search(tokens, max(top_k, len(self.documents)))
        results = []

        for index, score in ranked:
            if score <= 0:
                continue

            results.append((index, float(score)))

        return results[:top_k]

    def _semantic_rank(self, query, top_k):
        if self.model is None or self.embeddings is None:
            return []

        query_vector = self.model.encode([query], convert_to_numpy=True)[0]
        query_norm = np.linalg.norm(query_vector)
        doc_norms = np.linalg.norm(self.embeddings, axis=1)
        scores = (self.embeddings @ query_vector) / (doc_norms * query_norm + 1e-9)

        ranked = sorted(enumerate(scores), key=lambda item: item[1], reverse=True)
        return [(index, float(score)) for index, score in ranked[:top_k]]

    def _rrf(self, rankings):
        scores = {}
        matched = {}

        for method, ranking in rankings.items():
            for rank, (index, _score) in enumerate(ranking, start=1):
                scores[index] = scores.get(index, 0.0) + 1.0 / (RRF_K + rank)
                matched.setdefault(index, [])

                if method not in matched[index]:
                    matched[index].append(method)

        ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        return ordered, matched

    def _format_result(self, index, score, matched_by):
        document = self.documents[index]
        return {
            "source": document["source"],
            "table": document["table"],
            "columns": document["columns"],
            "score": round(float(score), 4),
            "matched_by": matched_by
        }

    def search(self, query, top_k=10, mode="hybrid"):
        query = "" if query is None else str(query).strip()
        top_k = max(1, min(int(top_k), 50))

        if not query or not self.documents:
            return {"query": query, "results": []}

        if mode == "bm25":
            ranked = self._bm25_rank(query, top_k)
            results = [
                self._format_result(index, score, ["bm25"])
                for index, score in ranked
            ]
            return {"query": query, "results": results}

        if mode == "semantic":
            ranked = self._semantic_rank(query, top_k)
            results = [
                self._format_result(index, score, ["semantic"])
                for index, score in ranked
            ]
            return {"query": query, "results": results}

        bm25_ranked = self._bm25_rank(query, max(top_k, 10))
        semantic_ranked = self._semantic_rank(query, max(top_k, 10))
        ordered, matched = self._rrf({
            "bm25": bm25_ranked,
            "semantic": semantic_ranked
        })

        results = [
            self._format_result(index, score, matched[index])
            for index, score in ordered[:top_k]
        ]
        return {"query": query, "results": results}


_ENGINE = None


def load_engine(
    catalog_path="data/catalog.json",
    use_semantic=True,
    catalog=None
):
    """
    Загружает поисковый движок.
    Если catalog передан, используется уже загруженный
    объект каталога.
    """

    global _ENGINE

    if catalog is None:
        catalog = DataCatalog()
        catalog.load_from_json(catalog_path)

    _ENGINE = SearchEngine(
        catalog,
        use_semantic=use_semantic
    )

    return _ENGINE

def search(query, top_k=10, mode="hybrid"):
    """
    Выполняет поиск через загруженный поисковый движок.
    По умолчанию используется гибридный режим.
    """

    if _ENGINE is None:
        raise RuntimeError(
            "Поисковый движок не загружен. Сначала вызовите load_engine()."
        )

    return _ENGINE.search(
        query=query,
        top_k=top_k,
        mode=mode
    )


def save_search_result(result, filename):
    with open(filename, "w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=4)
