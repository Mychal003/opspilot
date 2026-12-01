"""Runbook knowledge base: loading markdown runbooks and retrieving the best matches.

Two interchangeable retrievers:
- BM25Retriever   - keyword ranking, no model download, used in the container.
- ChromaRetriever - vector search with multilingual sentence-transformers embeddings.
Both return scores normalised to 0-1 and get a small boost when the runbook category
matches the category predicted by the classifier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import yaml

from app.models import Category, RunbookMatch

CATEGORY_BOOST = 0.15
BM25_SCALE = 10.0
_TOKEN = re.compile(r"[a-ząćęłńóśźż0-9]+", re.IGNORECASE)


@dataclass(frozen=True)
class Runbook:
    id: str
    title: str
    category: Category
    self_service: bool
    est_minutes: int
    keywords: list[str]
    body: str

    @property
    def search_text(self) -> str:
        return f"{self.title}\n{' '.join(self.keywords)}\n{self.body}"

    def to_match(self, score: float) -> RunbookMatch:
        return RunbookMatch(
            id=self.id, title=self.title, category=self.category, score=round(score, 3),
            self_service=self.self_service, est_minutes=self.est_minutes,
        )


def load_runbooks(directory: Path) -> list[Runbook]:
    runbooks = []
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
        if not match:
            raise ValueError(f"{path.name}: missing YAML front matter")
        meta, body = yaml.safe_load(match.group(1)), match.group(2).strip()
        runbooks.append(Runbook(
            id=meta["id"], title=meta["title"], category=Category(meta["category"]),
            self_service=bool(meta.get("self_service", False)),
            est_minutes=int(meta.get("est_minutes", 15)),
            keywords=list(meta.get("keywords", [])), body=body,
        ))
    if not runbooks:
        raise ValueError(f"no runbooks found in {directory}")
    return runbooks


STEM_LEN = 5


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens, truncated to 5 characters as a crude stemmer.

    Truncation handles Polish inflection (dostęp / dostępu, drukarka / drukarki) and English
    word forms (print / printer / printing) without a language-specific stemmer.
    """
    return [t.lower()[:STEM_LEN] for t in _TOKEN.findall(text) if len(t) > 1]


class Retriever(Protocol):
    runbooks: dict[str, Runbook]

    def search(self, query: str, category: Category | None = None, k: int = 3) -> list[RunbookMatch]:
        ...


def _rank(scores: dict[str, float], runbooks: dict[str, Runbook],
          category: Category | None, k: int) -> list[RunbookMatch]:
    for rb_id, rb in runbooks.items():
        if category is not None and rb.category == category:
            scores[rb_id] = min(1.0, scores[rb_id] + CATEGORY_BOOST)
    best = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:k]
    return [runbooks[rb_id].to_match(score) for rb_id, score in best if score > 0]


class BM25Retriever:
    def __init__(self, runbooks: list[Runbook]):
        from rank_bm25 import BM25Okapi

        self.runbooks = {rb.id: rb for rb in runbooks}
        self._ids = list(self.runbooks)
        # keywords and title are repeated to weight them higher than the body text
        corpus = [
            tokenize(f"{rb.title} {' '.join(rb.keywords)} " * 3 + rb.body)
            for rb in self.runbooks.values()
        ]
        self._bm25 = BM25Okapi(corpus)

    def search(self, query: str, category: Category | None = None, k: int = 3) -> list[RunbookMatch]:
        raw = self._bm25.get_scores(tokenize(query))
        # squash unbounded BM25 scores into 0-1: ~0.3 is a weak match, 0.7+ a strong one
        scores = {rb_id: float(s) / (float(s) + BM25_SCALE) for rb_id, s in zip(self._ids, raw)}
        return _rank(scores, self.runbooks, category, k)


class ChromaRetriever:
    def __init__(self, runbooks: list[Runbook], embedding_model: str, embedding_function=None):
        import chromadb

        if embedding_function is None:
            from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

            embedding_function = SentenceTransformerEmbeddingFunction(model_name=embedding_model)
        self.runbooks = {rb.id: rb for rb in runbooks}
        client = chromadb.EphemeralClient()
        self._collection = client.get_or_create_collection(
            "runbooks", embedding_function=embedding_function, metadata={"hnsw:space": "cosine"},
        )
        self._collection.upsert(
            ids=list(self.runbooks),
            documents=[rb.search_text for rb in self.runbooks.values()],
        )

    def search(self, query: str, category: Category | None = None, k: int = 3) -> list[RunbookMatch]:
        res = self._collection.query(query_texts=[query], n_results=len(self.runbooks))
        scores = {rb_id: 0.0 for rb_id in self.runbooks}
        for rb_id, distance in zip(res["ids"][0], res["distances"][0]):
            scores[rb_id] = max(0.0, 1.0 - float(distance))  # cosine distance -> similarity
        return _rank(scores, self.runbooks, category, k)


def build_retriever(kind: str, runbooks_dir: Path, embedding_model: str) -> Retriever:
    runbooks = load_runbooks(runbooks_dir)
    if kind == "chroma":
        return ChromaRetriever(runbooks, embedding_model)
    if kind == "bm25":
        return BM25Retriever(runbooks)
    raise ValueError(f"unknown retriever: {kind}")
