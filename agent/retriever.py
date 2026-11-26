"""
retriever.py - the "R" in RAG (Retrieval-Augmented Generation).

Given a question like "termination notice", find the contract sections most
likely to answer it. We use BM25, a classic keyword-ranking method used by
search engines. It is fast, free, runs on any laptop and needs no extra
downloads. (A possible upgrade: vector embeddings with a vector database.)
"""
import re

from rank_bm25 import BM25Okapi

STOPWORDS = set(
    "a an and are as at be by for from has have in is it its of on or shall that the "
    "this to was were will with any all such may other each".split()
)


def tokenize(text: str):
    words = re.findall(r"[a-z0-9]+", text.lower())
    # crude stemming so "terminate", "termination", "terminates" match each other
    return [w[:7] for w in words if w not in STOPWORDS]


class SectionRetriever:
    def __init__(self, sections):
        self.sections = sections
        self.index = BM25Okapi([tokenize(s["title"] + " " + s["text"]) for s in sections])

    def search(self, query: str, top_k: int = 3):
        """Return [(section, score)] best first."""
        scores = self.index.get_scores(tokenize(query))
        ranked = sorted(zip(self.sections, scores), key=lambda x: x[1], reverse=True)
        return [(s, float(sc)) for s, sc in ranked[:top_k] if sc > 0]
