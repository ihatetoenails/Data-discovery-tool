import re

from rank_bm25 import BM25Okapi


class BM25Search:

    def __init__(self, documents):
        self.documents = documents

        self.tokenized_documents = [
            self.tokenize(document["text"])
            for document in documents
        ]

        self.index = None

        if any(self.tokenized_documents):
            self.index = BM25Okapi(self.tokenized_documents)

    @staticmethod
    def tokenize(text):
        return re.findall(
            r"[a-zA-Zа-яА-ЯёЁ0-9_]+",
            str(text).casefold()
        )

    def search(self, query, top_k=10):
        tokens = self.tokenize(query)

        if not tokens or self.index is None:
            return []

        scores = self.index.get_scores(tokens)

        ranked = sorted(
            enumerate(scores),
            key=lambda item: item[1],
            reverse=True
        )

        results = []

        for index, score in ranked:
            document_tokens = self.tokenized_documents[index]

            if not any(token in document_tokens for token in tokens):
                continue

            document = self.documents[index]

            results.append({
                "source": document["source"],
                "table": document["table"],
                "columns": document["columns"],
                "score": float(score),
                "matched_by": ["bm25"]
            })

            if len(results) >= top_k:
                break

        return results