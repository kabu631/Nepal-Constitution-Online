"""Behaviour of /chat around the model. What the real models produce is tested in tests/models."""
import pytest

from backend.app.rag import answer
from backend.app.rag.llm import LLMError


class Scripted:
    name = "test/scripted"

    def __init__(self, text):
        self.text, self.prompts = text, []

    def generate(self, system, prompt, max_tokens=700):
        self.prompts.append(prompt)
        if isinstance(self.text, Exception):
            raise self.text
        return self.text


@pytest.fixture
def say(client, monkeypatch):
    def set_reply(text, supported=("dignity",)):
        llm = Scripted(text)
        monkeypatch.setattr(answer, "get_llm", lambda: llm)
        monkeypatch.setattr(answer, "get_verifier", lambda: lambda s, ps: [(0.9 if any(w in s for w in supported) else 0.1, 0.0) for _ in ps])
        answer._cache.clear()
        return llm
    return set_reply


def ask(client, q, **kw):
    r = client.post("/api/v1/chat", json={"question": q, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_without_a_model_the_original_provisions_are_returned(client):
    answer._cache.clear()
    d = ask(client, "What does Article 16 say?")
    assert d["confidence"] == "provisions_only" and d["answer"] == "" and d["model"] is None
    assert d["citations"][0]["article"] == 16 and "dignity" in d["citations"][0]["text"]["en"] and d["citations"][0]["text"]["ne"]


def test_supported_answer_carries_citations_to_stored_text(client, say):
    say("Everyone may live with dignity [1]. The moon is made of cheese [1].")
    d = ask(client, "What does Article 16 say?")
    assert d["confidence"] == "partially_supported" and d["answer"] == "Everyone may live with dignity. [1]"
    assert d["citations"][0]["page"]["ne"] and d["removed_sentences"][0]["sentence"].startswith("The moon")


def test_answer_that_fails_every_check_is_not_shown(client, say):
    say("Article 16 gives every citizen a car [1].", supported=())
    d = ask(client, "What does Article 16 say?")
    assert d["answer"] == "" and d["confidence"] == "provisions_only" and d["citations"]


def test_nonexistent_article_is_refused_without_calling_the_model(client, say):
    llm = say("Article 350 covers taxes [1].")
    d = ask(client, "What does Article 350 say?")
    assert d["confidence"] == "insufficient_evidence" and d["reason"] == "reference_does_not_exist" and "308" in d["answer"] and not llm.prompts
    assert "३०८" in ask(client, "धारा ४०० मा के छ?")["answer"]


def test_model_that_finds_no_answer_leads_to_a_refusal(client, say):
    say("INSUFFICIENT")
    d = ask(client, "President salary amount rupees")
    assert d["confidence"] == "insufficient_evidence" and d["citations"] == []


def test_model_failure_still_returns_the_provisions(client, say):
    say(LLMError("down"))
    d = ask(client, "What does Article 16 say?")
    assert d["confidence"] == "provisions_only" and d["citations"][0]["article"] == 16


def test_answer_language_follows_the_question_or_the_choice(client, say):
    say("Everyone may live with dignity [1].")
    assert ask(client, "What does Article 16 say?")["answer_language"] == "en"
    assert ask(client, "धारा १६ मा के छ?")["answer_language"] == "ne"
    assert ask(client, "Article 16 मा के छ?")["query_language"] == "mixed"
    assert ask(client, "What does Article 16 say?", answer_language="ne")["answer_language"] == "ne"


def test_follow_up_uses_the_previous_topic(client, say):
    llm = say("Everyone may live with dignity [1].")
    d = ask(client, "What about its limits?", history=[{"question": "What does Article 17 say?", "articles": [17]}])
    assert "Article 17" in d["search_query"] and "Freedom of opinion" in llm.prompts[0]


def test_provisos_are_announced(client, say):
    from backend.app.services.corpus import get_corpus
    assert [answer._has_proviso(get_corpus(), p) for p in ("a17.1", "a17.2", "a17.2.a", "a17.2.pv1.1", "part3")] == [False, True, True, True, False]
    say("Everyone may live with dignity [1].")
    assert ask(client, "What does Article 16 say?")["has_conditions"] is False


def test_question_about_a_part_is_listed_from_the_contents(client, say):
    llm = say("nonsense")
    d = ask(client, "Part 3 मा कुन कुन धारा छन्?", answer_language="en")
    assert "Article 16" in d["answer"] and "Article 48" in d["answer"] and not llm.prompts


def test_question_length_is_limited(client):
    assert client.post("/api/v1/chat", json={"question": "x" * 1001}).status_code == 422


def test_specific_question_is_not_answered_with_a_table_of_contents(client, say):
    say("Everyone may live with dignity [1].")
    d = ask(client, "Right to privacy")
    assert d.get("note") != "listed_from_contents" and all(c["kind"] != "part" for c in d["citations"])


def test_a_question_without_words_is_rejected(client):
    assert client.post("/api/v1/chat", json={"question": "???? ??"}).status_code == 422


def test_a_remark_about_the_passages_is_a_refusal_not_an_answer(client, say):
    for remark in ("The passages do not mention traffic fines [1].", "प्रश्नले उल्लेख गरेको विषय उपलब्ध पाठहरूसँग मेल खाँदैन। [1]"):
        say(remark)
        assert ask(client, f"What is the right to dignity? {len(remark)}")["confidence"] == "insufficient_evidence"


def test_a_short_new_topic_is_not_glued_to_the_last_one():
    from backend.app.rag.answer import contextualise
    history = [{"question": "labor act", "articles": []}]
    assert contextualise("labor law", history) == "labor law"
    assert contextualise("When can it be limited?", history) != "When can it be limited?"
