from sentence_transformers import SentenceTransformer, util


MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class SemanticSearch:

    def __init__(self, documents):
        self.documents = documents
        self.model = None
        self.document_embeddings = None

    def load_model(self):
        if self.model is not None:
            return

        self.model = SentenceTransformer(MODEL_NAME)

        texts = [
            document["text"]
            for document in self.documents
        ]

        if texts:
            self.document_embeddings = self.model.encode(
                texts,
                convert_to_tensor=True,
                normalize_embeddings=True
            )

    def search(self, query, top_k=10):
        if not query.strip() or not self.documents:
            return []

        self.load_model()

        query_embedding = self.model.encode(
            query,
            convert_to_tensor=True,
            normalize_embeddings=True
        )

        scores = util.cos_sim(
            query_embedding,
            self.document_embeddings
        )[0]

        ranked = scores.argsort(descending=True)

        results = []

        for index in ranked[:top_k]:
            index = int(index)
            score = float(scores[index])

            document = self.documents[index]

            results.append({
                "source": document["source"],
                "table": document["table"],
                "columns": document["columns"],
                "score": score,
                "matched_by": ["semantic"]
            })

        return results