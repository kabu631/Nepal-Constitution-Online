"""With the default setting a reader must never receive AI writing that no person has approved."""
import json

import pytest

from backend.app.core.config import Settings, settings

V = "/api/v1"


@pytest.fixture(autouse=True)
def official_only(client, monkeypatch):
    from backend.app.rag import answer
    monkeypatch.setattr(settings, "show_unreviewed_ai", False)
    answer._cache.clear()
    yield
    answer._cache.clear()


def ai_texts():
    from sqlalchemy import select

    from backend.app.core.db import SessionLocal
    from backend.app.models import Explanation, GlossaryTerm
    with SessionLocal() as db:
        out = [t for g in db.scalars(select(GlossaryTerm).where(GlossaryTerm.review_status == "unreviewed")) for t in (g.definition_ne, g.definition_en)]
        for x in db.scalars(select(Explanation).where(Explanation.review_status == "unreviewed")):
            out += [x.simple_ne, x.simple_en, x.example_ne, x.example_en, *x.key_points_ne, *x.key_points_en]
    from backend.app.services.corpus import get_corpus
    official = " ".join(f"{t.title} {t.text}" for e in get_corpus().entries.values() for t in e.texts.values())
    return [t for t in out if len(t) > 15 and t not in official]  # a note may quote a heading of the Constitution


def test_hidden_is_the_default():
    assert Settings.model_fields["show_unreviewed_ai"].default is False


def test_no_unapproved_writing_leaves_the_server(client):
    texts = ai_texts()
    assert len(texts) > 100
    pages = ["/glossary", "/themes", "/facts", "/parts", "/references", "/quizzes?count=50"] + [f"/articles/{n}/{k}" for n in range(1, 60) for k in ("explanation", "related", "bilingual")]
    for p in pages:
        body = json.dumps(client.get(V + p).json(), ensure_ascii=False)
        assert not [t for t in texts if json.dumps(t, ensure_ascii=False)[1:-1] in body], p
    assert client.post(f"{V}/explain", json={"article_number": 300}).status_code == 403


def test_an_answer_is_the_official_text_and_nothing_else(client):
    from backend.app.services.corpus import get_corpus
    d = client.post(f"{V}/chat", json={"question": "right to live with dignity"}).json()
    assert d["answer"] == "" and "quotes" in d and d["model"] is None and not d["practical_example"] and d["citations"]
    texts = {t.text for e in get_corpus().entries.values() for t in e.texts.values()}
    for c in d["citations"]:
        assert all(any(line.endswith(t) for t in texts if t) for g in ("ne", "en") for line in c["text"][g].split("\n") if line.strip())


def test_approving_an_item_brings_it_back(client, admin):
    find = lambda i: next((t for t in client.get(f"{V}/glossary").json() if t["id"] == i), None)
    term = client.get(f"{V}/glossary").json()[3]
    assert term["definition"] == {"ne": "", "en": ""}
    client.put(f"{V}/admin/review/glossary/{term['id']}", headers=admin, json={"review_status": "approved"})
    assert find(term["id"])["definition"]["ne"]
    client.put(f"{V}/admin/review/glossary/{term['id']}", headers=admin, json={"review_status": "unreviewed"})
    assert find(term["id"])["definition"]["ne"] == ""


def test_a_whole_part_is_listed_only_when_the_question_names_it(client):
    d = client.post(f"{V}/chat", json={"question": "Fundamental Rights and Duties explained"}).json()
    assert d["note"] == "listed_from_contents" and "33" in d["answer"] and d["model"] is None
    # a question about one point must get the article: this went wrong once, and no list may be offered in its place
    from backend.app.rag.answer import whole_part
    from backend.app.rag.text import analyse
    from backend.app.services.corpus import get_corpus
    c = get_corpus()
    assert {q: whole_part(analyse(q), c) for q in ("explain maulik hak", "न्यायपालिका बारे बुझाउनुहोस्")} == {"explain maulik hak": 3, "न्यायपालिका बारे बुझाउनुहोस्": 11}
    for q in ("Which article discusses the right to education?", "naturalized citizenship", "राष्ट्रपतिको काम, कर्तव्य र अधिकार के के हुन्?", "who can declare emergency", "What is lok sewa aayog and what does it do?", "rights"):
        assert whole_part(analyse(q), c) is None, q


class Replies:
    """A model that gives these replies in turn; None stands for a failed call."""
    name = "test"

    def __init__(self, *replies):
        self.replies, self.asked = list(replies), 0

    def generate(self, system, prompt, max_tokens=0):
        from backend.app.rag.llm import LLMError
        self.asked += 1
        reply = self.replies.pop(0) if self.replies else None
        if reply is None:
            raise LLMError("down")
        return reply


@pytest.mark.parametrize("replies, state", [
    (["NONE", "NONE"], "outside"),
    (["NONE", "clean environment\nhealthy environment"], "ok"),
    ([None, "clean environment"], "ok"),
    (["NONE", None], "failed"),
    ([None, None], "failed"),
    (["", ""], "failed"),
])
def test_one_bad_reply_does_not_decide(client, monkeypatch, replies, state):
    from backend.app.rag import answer
    from backend.app.services.corpus import get_corpus
    monkeypatch.setattr(answer, "get_selector", lambda: Replies(*replies))
    assert answer._dig(get_corpus(), "may a factory foul the river", [])[1] == state


def test_a_subject_that_the_search_found_is_never_called_outside_the_law(client, monkeypatch):
    from backend.app.rag import answer
    from backend.app.services.corpus import get_corpus
    monkeypatch.setattr(answer, "get_selector", lambda: Replies("NONE", "NONE"))
    hits = answer.search("term of office of the President").hits
    hits[0].score = 0.9
    assert answer._dig(get_corpus(), "why is the President's term ten years?", hits)[1] == "failed"


def test_a_failed_search_says_so_and_is_not_remembered(client, monkeypatch):
    from backend.app.rag import answer
    monkeypatch.setattr(answer.settings, "llm_provider", "test")
    monkeypatch.setattr(answer.settings, "weak_evidence_score", 2.0)
    monkeypatch.setattr(answer, "_nearest", lambda *a, **k: [])
    monkeypatch.setattr(answer, "get_selector", lambda: Replies())
    for _ in range(2):
        d = client.post(f"{V}/chat", json={"question": "May a factory foul the river?"}).json()
        assert d["reason"] == "search_incomplete" and "ask again" in d["answer"] and not d["cached"]


def test_the_main_rule_is_offered_beside_its_exceptions_and_cited_exactly(client, monkeypatch):
    """Asked how the Prime Minister is appointed, the answer once quoted 76(2) and 76(3) and left out the rule in 76(1)."""
    from backend.app.rag import answer
    from backend.app.services.corpus import get_corpus
    c = get_corpus()
    rule = c.entries["a76.1"].texts["en"].text

    class Points:
        name = "test"

        def generate(self, system, prompt, max_tokens=0):
            import re
            blocks = {int(n): body for n, body in re.findall(r"^\[(\d+)\] (.*?)(?=^\[\d+\] |^Question:|\Z)", prompt, re.S | re.M)}
            n = next(n for n, body in blocks.items() if rule in body)
            assert c.entries["a76.2"].texts["en"].text in blocks[n], "the exceptions stand in the same passage"
            return f"[{n}] {rule}"
    monkeypatch.setattr(answer, "get_selector", lambda: Points())
    monkeypatch.setattr(answer.settings, "weak_evidence_score", 0.0)
    q = answer.analyse("How is the Prime Minister appointed?")
    unit = next(u for u in c.units if u.provision_id.startswith("a76.3"))
    d = answer._grounded(c, q, q.original, "en", [answer.Hit(unit, 0.9)], {}, False)
    assert [x["provision_id"] for x in d["citations"]] == ["a76.1"] and d["quotes"] == [{"n": 1, "text": rule}]


def test_when_the_model_is_away_the_matches_are_called_only_near(client, monkeypatch):
    from backend.app.rag import answer
    from backend.app.services.corpus import get_corpus
    monkeypatch.setattr(answer, "get_selector", lambda: Replies(None))
    c = get_corpus()
    unit = next(u for u in c.units if u.provision_id.startswith("a228"))
    d = answer._grounded(c, answer.analyse("What is the income tax rate?"), "What is the income tax rate?", "en", [answer.Hit(unit, 0.9)], {}, False)
    assert d["note"] == "selection_unavailable" and d["weak_match"] and d["citations"]
