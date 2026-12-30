import pytest
from fastapi.testclient import TestClient

from tests.conftest import fake_embed

PASSWORD = "a test password, never used elsewhere"


class FakeEmbedder:
    name = "test-embedder"
    queries = passages = staticmethod(fake_embed)


class FakeReranker:
    """Share of the question's words found in the passage."""

    def score(self, query, passages):
        from backend.app.rag.text import tokenize
        q = set(tokenize(query))
        return [len(q & set(tokenize(p))) / max(1, len(q)) for p in passages]


@pytest.fixture(scope="session")
def client(database):
    from backend.app.core import security
    from backend.app.core.config import settings
    from backend.app.main import app
    from backend.app.rag import answer
    from backend.app.rag.retriever import Retriever
    from backend.app.services.corpus import get_corpus
    from qdrant_client import QdrantClient

    settings.admin_password_hash, settings.admin_token_secret = security.hash_password(PASSWORD), "s" * 40
    settings.rate_limit_per_minute = settings.chat_rate_limit_per_minute = 10_000
    settings.show_unreviewed_ai = True  # most tests check the writing itself; test_official_only.py checks that it stays hidden
    security.login_limit.limit = lambda: 10_000
    qdrant = QdrantClient(":memory:")

    def get_retriever():
        if answer._retriever is None or answer._retriever.corpus is not get_corpus():
            answer._retriever = Retriever(get_corpus(), qdrant, FakeEmbedder(), FakeReranker())
            answer._cache.clear()
        return answer._retriever

    answer.get_retriever = get_retriever
    yield TestClient(app)  # not entered, so the start-up hook that loads the real models does not run


@pytest.fixture
def admin(client):
    token = client.post("/api/v1/admin/login", json={"password": PASSWORD}).json()["token"]
    return {"Authorization": f"Bearer {token}"}
