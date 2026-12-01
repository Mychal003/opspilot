import hashlib

import pytest

from app.models import Category
from app.rag import tokenize


def test_all_runbooks_load(runbooks):
    assert len(runbooks) >= 10
    assert all(rb.body and rb.keywords for rb in runbooks)


@pytest.mark.parametrize("query,expected", [
    ("VPN disconnects every few minutes when working from home", "rb-vpn-connectivity"),
    ("drukarka nie drukuje, zadania wiszą w kolejce", "rb-printer-issues"),
    ("Disk Free C: 3 % free space", "rb-server-disk-full"),
    ("NET::ERR_CERT_DATE_INVALID on the portal", "rb-tls-certificate"),
    ("hasło wygasło, nie mogę się zalogować", "rb-account-lockout"),
])
def test_bm25_finds_expected_runbook(retriever, query, expected):
    assert retriever.search(query, k=3)[0].id == expected


def test_category_boost_reorders_close_calls(retriever):
    query = "access point offline"
    boosted = retriever.search(query, category=Category.NETWORK, k=1)[0]
    assert boosted.category == Category.NETWORK


def test_scores_are_normalised(retriever):
    for match in retriever.search("server not responding", k=5):
        assert 0.0 <= match.score <= 1.0


def test_tokenize_stems_inflections():
    assert tokenize("dostęp dostępu") == ["dostę", "dostę"]
    assert tokenize("printer printing") == ["print", "print"]


class HashEmbedding:
    """Deterministic bag-of-words embedding so the Chroma path is tested without a model."""

    def __init__(self, dim: int = 256):
        self.dim = dim

    def __call__(self, input):
        vectors = []
        for text in input:
            vec = [0.0] * self.dim
            for tok in tokenize(text):
                vec[int(hashlib.md5(tok.encode()).hexdigest(), 16) % self.dim] += 1.0
            vectors.append(vec)
        return vectors

    def embed_query(self, input):  # newer chromadb versions embed queries separately
        return self(input)

    def name(self):  # required by newer chromadb versions
        return "hash-embedding"

    def is_legacy(self):
        return True


def test_chroma_retriever_plumbing(runbooks):
    pytest.importorskip("chromadb")
    from app.rag import ChromaRetriever

    r = ChromaRetriever(runbooks, "unused", embedding_function=HashEmbedding())
    top = r.search("printer queue stuck toner", k=3)
    assert top[0].id == "rb-printer-issues"
    assert all(0.0 <= m.score <= 1.0 for m in top)
