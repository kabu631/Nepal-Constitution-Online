"""End-to-end behaviour with the real models. Slow and hardware-dependent, so these are opt-in:

    python -m pytest tests/models -m models
"""
import os

import httpx
import pytest

pytestmark = pytest.mark.models
pytest.importorskip("torch")


@pytest.fixture(scope="module")
def pipeline(database):
    from qdrant_client import QdrantClient

    from backend.app.core.config import settings
    from backend.app.rag import answer
    from backend.app.rag.embeddings import get_embedder, get_reranker
    from backend.app.rag.retriever import Retriever
    from backend.app.services.corpus import get_corpus, reset_corpus

    reset_corpus()
    r = answer._retriever = Retriever(get_corpus(), QdrantClient(":memory:"), get_embedder(), get_reranker())
    answer.get_retriever = lambda: r
    settings.llm_provider, settings.llm_model = "ollama", os.environ.get("TEST_LLM_MODEL", "gemma3:4b")
    yield answer


@pytest.fixture(scope="module")
def ask(pipeline):
    try:
        httpx.get("http://127.0.0.1:11434/api/tags", timeout=3).raise_for_status()
    except httpx.HTTPError:
        pytest.skip("Ollama is not running")
    return pipeline.ask


def top(hits, n=5):
    return [h.unit.provision_id.split(".")[0] for h in hits[:n]]


@pytest.mark.parametrize("query", ["protection from being tortured by police", "प्रहरीले यातना दिन पाउँछ?"])
def test_vector_search_finds_meaning_without_shared_words(pipeline, query):
    from backend.app.rag.retriever import Config
    assert "a22" in top(pipeline.search(query, Config(bm25=False, rerank=False, lookup=False, expand=False)).hits, 10)


@pytest.mark.parametrize("query,article", [("right to education", "a31"), ("शिक्षा सम्बन्धी हक", "a31"), ("impeachment of the President", "a101"), ("What is mahabhiyog?", "a101")])
def test_hybrid_search_with_reranking(pipeline, query, article):
    assert article in top(pipeline.search(query).hits)


def test_reranking_changes_the_order_for_the_better(pipeline):
    from backend.app.rag.retriever import Config
    q = "How long does the President stay in office?"
    before, after = (top(pipeline.search(q, Config(rerank=x)).hits, 10) for x in (False, True))
    assert after.index("a63") <= before.index("a63")


@pytest.mark.parametrize("question,lang,article", [
    ("What happens if someone is denied emergency health care?", "en", 35),
    ("राष्ट्रपतिको पदावधि कति वर्षको हुन्छ?", "ne", 63),
    ("Right to privacy सम्बन्धी व्यवस्था के छ?", "ne", 28)])
def test_grounded_answers_in_nepali_english_and_mixed(ask, question, lang, article):
    r = ask(question)
    assert r["answer_language"] == lang and article in {c["article"] for c in r["citations"]}
    if r["answer"]:
        import re
        assert all(re.search(r"\[\d\]$", line) for line in r["answer"].split("\n"))
        assert bool(re.search(r"[\u0900-\u097f]", r["answer"])) == (lang == "ne")


@pytest.mark.parametrize("question", ["Who won the last World Cup?", "How do I renew my passport?", "काठमाडौंमा आज मौसम कस्तो छ?"])
def test_questions_outside_the_constitution_are_refused(ask, question):
    assert ask(question)["confidence"] == "insufficient_evidence"


def test_false_premise_is_not_repeated(ask):
    r = ask("राष्ट्रपतिको पदावधि दश वर्ष किन राखिएको हो?")
    assert "दश" not in r["answer"] and any(c["article"] == 63 for c in r["citations"])


def test_verifier_separates_true_from_false_statements():
    from backend.app.rag.embeddings import get_verifier
    text = "No law shall be made providing for the death penalty to anyone."
    v = get_verifier()
    assert v("No law can provide for the death penalty.", [text])[0][0] > 0.6
    assert v("The death penalty is allowed by law.", [text])[0][0] < 0.2


def test_president_term_limit_is_not_misstated(ask):
    """Article 64(2) bars a person elected twice. An earlier version let "once" through."""
    from backend.app.rag.verify import quantities
    for q in ("राष्ट्रपतिको पदावधि कति वर्षको हुन्छ?", "How many times can a person be elected President?"):
        assert (1, "time") not in quantities(ask(q)["answer"] or ""), q
