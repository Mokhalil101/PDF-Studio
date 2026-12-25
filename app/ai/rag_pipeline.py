"""Parse, chunk and retrieve. Every chunk keeps its document name and page number."""
import math
from collections import Counter
from pathlib import Path

from app.ai.embeddings import VectorIndex, embed_all
from app.engines.pdf_engine.common import open_pdf
from app.services.search_service import tokens
from app.utils.validators import UserError

SIZE, OVERLAP, SMALL_DOC = 1100, 150, 14000
STOP = set("the a an of to in is are was were and or for on with what who when where which how does do did "
           "this that it be by from as at about document file من في على الي عن ما هو هي هل ان او و مع هذا هذه "
           "كم متي اين كيف ماذا الذي التي".split())


def extract_chunks(files, password=""):
    chunks = []
    for f in files:
        with open_pdf(f, password) as doc:
            for n, page in enumerate(doc):
                text = page.get_text(sort=True).strip()
                start = 0
                while start < len(text):
                    end = min(len(text), start + SIZE)
                    if end < len(text):
                        cut = max(text.rfind("\n", start + SIZE // 2, end), text.rfind(". ", start + SIZE // 2, end))
                        end = cut + 1 if cut > 0 else end
                    chunks.append({"doc": Path(f).name, "page": n + 1, "text": text[start:end].strip()})
                    if end >= len(text):
                        break
                    start = end - OVERLAP
    if not chunks:
        raise UserError("No readable text. Run OCR on scanned documents first")
    return chunks


def bm25(chunks, query, k=6):
    q = [t for t in tokens(query) if t not in STOP]
    docs = [Counter(tokens(c["text"])) for c in chunks]
    lengths = [sum(d.values()) for d in docs]
    avg = sum(lengths) / len(lengths) or 1
    scores = [0.0] * len(docs)
    for term in set(q):
        # prefix matching covers plurals and attached suffixes
        tf = [sum(v for w, v in d.items() if w == term or (len(term) > 3 and w.startswith(term))) for d in docs]
        df = sum(1 for x in tf if x)
        if not df:
            continue
        idf = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
        for i, f in enumerate(tf):
            if f:
                scores[i] += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * lengths[i] / avg))
    ranked = sorted((i for i in range(len(docs)) if scores[i] > 0), key=lambda i: -scores[i])
    return ranked[:k]


def retrieve(chunks, query, provider=None, k=6):
    lexical = bm25(chunks, query, k)
    semantic = []
    if provider is not None:
        vectors = embed_all(provider, [c["text"] for c in chunks])
        if vectors:
            qv = provider.embed([query])[0]
            semantic = [i for i, s in VectorIndex(vectors).search(qv, k) if s > 0.25]
    scores = Counter()
    for ranking in (lexical, semantic):
        for pos, i in enumerate(ranking):
            scores[i] += 1 / (10 + pos)
    ids = [i for i, _ in scores.most_common(k)]
    if not ids and provider is not None and sum(len(c["text"]) for c in chunks) <= SMALL_DOC:
        ids = list(range(len(chunks)))      # small documents can be read in full
    return [chunks[i] for i in ids]
