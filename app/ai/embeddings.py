"""Vector index over chunk embeddings (FAISS when available, otherwise NumPy)."""
import numpy as np


class VectorIndex:
    def __init__(self, vectors):
        m = np.asarray(vectors, dtype="float32")
        self.matrix = m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)
        try:
            import faiss
            self.faiss = faiss.IndexFlatIP(self.matrix.shape[1])
            self.faiss.add(self.matrix)
        except ImportError:
            self.faiss = None

    def search(self, vector, k=6):
        q = np.asarray([vector], dtype="float32")
        q /= max(np.linalg.norm(q), 1e-9)
        if self.faiss is not None:
            scores, ids = self.faiss.search(q, min(k, len(self.matrix)))
            return [(int(i), float(s)) for i, s in zip(ids[0], scores[0]) if i >= 0]
        scores = self.matrix @ q[0]
        return [(int(i), float(scores[i])) for i in np.argsort(-scores)[:k]]


def embed_all(provider, texts, batch=32):
    out = []
    for i in range(0, len(texts), batch):
        vectors = provider.embed(texts[i:i + batch])
        if not vectors:
            return None
        out.extend(vectors)
    return out
