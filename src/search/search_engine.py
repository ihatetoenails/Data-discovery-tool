from src.search.catalog_documents import build_documents
from src.search.bm25_search import BM25Search
from src.search.semantic_search import SemanticSearch
from src.search.hybrid_search import HybridSearch


class SearchEngine:

    def __init__(self, sources):
        self.documents = build_documents(sources)

        self.bm25 = BM25Search(self.documents)
        self.semantic = SemanticSearch(self.documents)

        self.hybrid = HybridSearch(
            self.bm25,
            self.semantic
        )

    def search(self, query, top_k=10, method="hybrid"):
        self._validate_query(query, top_k)

        if method == "bm25":
            results = self.bm25.search(query, top_k)

        elif method == "semantic":
            results = self.semantic.search(query, top_k)

        elif method == "hybrid":
            results = self.hybrid.search(query, top_k)

        else:
            raise ValueError("Неизвестный метод поиска")

        return {
            "query": query,
            "results": results
        }

    @staticmethod
    def _validate_query(query, top_k):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Запрос не должен быть пустым")

        if (
            not isinstance(top_k, int)
            or isinstance(top_k, bool)
            or top_k <= 0
        ):
            raise ValueError("top_k должен быть положительным целым числом")