class HybridSearch:

    def __init__(self, bm25_search, semantic_search, rrf_k=60):
        self.bm25_search = bm25_search
        self.semantic_search = semantic_search
        self.rrf_k = rrf_k

    def search(self, query, top_k=10):
        bm25_results = self.bm25_search.search(query, top_k)
        semantic_results = self.semantic_search.search(query, top_k)

        combined = {}

        for method, results in [
            ("bm25", bm25_results),
            ("semantic", semantic_results)
        ]:
            for rank, result in enumerate(results, start=1):
                key = (
                    result["source"],
                    result["table"]
                )

                if key not in combined:
                    combined[key] = {
                        "source": result["source"],
                        "table": result["table"],
                        "columns": result["columns"],
                        "score": 0.0,
                        "matched_by": []
                    }

                combined[key]["score"] += 1 / (
                    self.rrf_k + rank
                )

                if method not in combined[key]["matched_by"]:
                    combined[key]["matched_by"].append(method)

        results = sorted(
            combined.values(),
            key=lambda item: item["score"],
            reverse=True
        )

        return results[:top_k]