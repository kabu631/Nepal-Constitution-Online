import uuid

import pytest

V = "/api/v1"


def test_contents(client):
    d = client.get(f"{V}/parts").json()
    assert len(d["parts"]) == 35 and sum(len(p["articles"]) for p in d["parts"]) == 308 and len(d["schedules"]) == 9
    assert client.get(f"{V}/articles", params={"part": 3, "page_size": 100}).json()["total"] == 33


def test_bilingual_article_is_paired_clause_by_clause(client):
    d = client.get(f"{V}/articles/17/bilingual").json()
    second = d["tree"]["children"][1]
    assert second["children"][0]["ne"]["marker"] == "(क)" and second["children"][0]["en"]["marker"] == "(a)"
    assert "अभिव्यक्ति" in second["children"][0]["ne"]["text"] and "expression" in second["children"][0]["en"]["text"]
    assert d["pages"]["ne"][0] > 1 and d["sources"]["ne"]["is_primary_text"] and not d["sources"]["en"]["is_primary_text"]
    assert d["previous"]["id"] == "a16" and d["next"]["id"] == "a18"


def test_known_source_discrepancy_is_flagged(client):
    d = client.get(f"{V}/articles/286").json()
    fifth = next(c for c in d["tree"]["children"] if c["id"] == "a286.5")
    assert fifth["alignment"]["status"] in ("requires_review", "ambiguous") and d["alignment"] != "auto_aligned"


def test_missing_provisions_are_404(client):
    assert client.get(f"{V}/articles/350").status_code == 404
    assert client.get(f"{V}/provisions/a17.2").status_code == 404
    assert client.get(f"{V}/articles/abc").status_code == 422


def test_schedule_and_preamble(client):
    assert client.get(f"{V}/provisions/s5").json()["title"]["en"]
    assert client.get(f"{V}/provisions/preamble").json()["next"]["id"] == "a1"


def test_exact_search_in_both_languages(client):
    en = client.get(f"{V}/search", params={"q": "preventive detention", "exact": True}).json()
    assert "a23" in {x["id"].split(".")[0] for x in en["items"]}
    ne = client.get(f"{V}/search", params={"q": "निवारक नजरबन्द", "exact": True}).json()
    assert "a23" in {x["id"].split(".")[0] for x in ne["items"]}


def test_search_by_number_and_part_filter(client):
    assert client.get(f"{V}/search", params={"q": "धारा ३१"}).json()["items"][0]["id"].startswith("a31")
    items = client.get(f"{V}/search", params={"q": "President", "part": 6}).json()["items"]
    assert items and all(61 <= int(x["id"].split(".")[0][1:]) <= 73 for x in items if x["id"].startswith("a"))


def test_search_validation(client):
    assert client.get(f"{V}/search", params={"q": ""}).status_code == 422
    assert client.get(f"{V}/search", params={"q": "x" * 301}).status_code == 422


def test_related_distinguishes_stated_from_curated(client):
    rel = client.get(f"{V}/articles/46/related").json()["related"]
    assert {r["origin"] for r in rel} >= {"textual"}
    assert all(r["review_status"] == "unreviewed" for r in rel if r["origin"] == "curated")


def test_explanation_is_labelled(client):
    x = client.get(f"{V}/articles/16/explanation").json()["explanation"]
    assert x["ai_generated"] and x["review_status"] == "unreviewed" and x["simple"]["ne"] and x["simple"]["en"]
    assert client.get(f"{V}/articles/300/explanation").json()["explanation"] is None


def test_explain_without_a_language_model_says_so(client):
    assert client.post(f"{V}/explain", json={"article_number": 300}).status_code == 503


def test_quiz_hides_and_then_reveals_the_answer_with_its_source(client):
    me = str(uuid.uuid4())
    q = client.get(f"{V}/quizzes", params={"count": 3}).json()["questions"]
    assert len(q) == 3 and "answer" not in str(q[0].keys())
    r = client.post(f"{V}/quiz/submit", json={"client_id": me, "answers": [{"question_id": q[0]["id"], "chosen": 0}]}).json()
    assert r["total"] == 1 and r["results"][0]["source"]["text"]["ne"]
    assert client.get(f"{V}/progress", params={"client_id": me}).json()["answered"] == 1


def test_bookmarks_belong_to_one_reader(client):
    me, other = str(uuid.uuid4()), str(uuid.uuid4())
    body = {"client_id": me, "provision_id": "a17"}
    assert client.post(f"{V}/bookmarks", json=body).status_code == 201 == client.post(f"{V}/bookmarks", json=body).status_code
    assert [b["provision_id"] for b in client.get(f"{V}/bookmarks", params={"client_id": me}).json()] == ["a17"]
    assert client.get(f"{V}/bookmarks", params={"client_id": other}).json() == []
    client.request("DELETE", f"{V}/bookmarks", json=body)
    assert client.get(f"{V}/bookmarks", params={"client_id": me}).json() == []
    assert client.post(f"{V}/bookmarks", json={"client_id": "x", "provision_id": "a17"}).status_code == 422
    assert client.post(f"{V}/bookmarks", json={**body, "provision_id": "a999"}).status_code == 404


def test_source_page_image(client, database):
    r = client.get(f"{V}/sources/{database[0]}/pages/20.webp")
    assert r.status_code == 200 and r.content[8:12] == b"WEBP"
    assert client.get(f"{V}/sources/{database[0]}/pages/9999.webp").status_code == 404


def test_health(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").json()["constitution"] is True


def test_cross_references_include_those_made_by_schedules(client):
    refs = client.get(f"{V}/references").json()
    assert {r["source"][0] for r in refs} == {"a", "s"}
    target = next(r["target"] for r in refs if r["source"].startswith("s"))
    related = client.get(f"{V}/articles/{target[1:]}/related").json()["related"]
    assert any(r["id"].startswith("s") for r in related)



@pytest.fixture
def aligned(client):
    """The stand-in embedder makes every clause look doubtful. Accept the pairs for these tests, then put the doubts back."""
    from backend.app.services.corpus import get_corpus
    c = get_corpus()
    was = {e.id: e.alignment.status for e in c.entries.values() if e.alignment}
    for i in was:
        c.entries[i].alignment.status = "auto_aligned"
    c._facts = None
    yield c
    for i, status in was.items():
        c.entries[i].alignment.status = status
    c._facts = None


def test_every_derived_question_passes_the_audit(aligned):
    from collections import Counter
    from backend.app.services import study
    qs = study.questions(aligned)
    assert Counter(q["kind"] for q in qs)["figures"] > 150
    assert [(q["key"], w) for q in qs if (w := study.audit(aligned, q))] == []


def test_the_audit_catches_a_wrong_answer(aligned):
    from backend.app.services import study
    for kind in ("figures", "article_title", "article_subject", "part"):
        q = next(q for q in study.questions(aligned) if q["kind"] == kind)
        assert study.audit(aligned, {**q, "answer_index": (q["answer_index"] + 1) % 4}), kind


def test_key_figures_agree_in_both_languages(client, aligned):
    f = next(x for x in client.get(f"{V}/facts").json() if x["provision_id"] == "a63.1")
    assert (f["value"], f["unit"]) == (5, "year") and "five years" in f["sentence"]["en"] and "पाँच वर्ष" in f["sentence"]["ne"]


def test_doubtful_clauses_never_become_key_figures(client):
    from backend.app.services.corpus import get_corpus
    c = get_corpus()
    assert all(c.entries[x["provision_id"]].alignment.status in ("auto_aligned", "verified") for x in client.get(f"{V}/facts").json())


def test_practice_returns_a_missed_question_and_skipping_is_not_an_answer(client):
    me = "99999999-0000-4000-8000-000000000000"
    q = client.get(f"{V}/quizzes", params={"count": 1}).json()["questions"][0]
    skip = client.post(f"{V}/quiz/submit", json={"client_id": me, "answers": [{"question_id": q["id"]}]}).json()["results"][0]
    assert not skip["correct"] and client.get(f"{V}/progress", params={"client_id": me}).json()["answered"] == 0
    client.post(f"{V}/quiz/submit", json={"client_id": me, "answers": [{"question_id": q["id"], "chosen": (skip["answer_index"] + 1) % 4}]})
    p = client.get(f"{V}/progress", params={"client_id": me}).json()
    assert p["missed"] == p["due"] == 1
    again = client.get(f"{V}/quizzes", params={"count": 10, "client_id": me}).json()["questions"]
    assert [x["why"] for x in again if x["id"] == q["id"]] == ["missed"]


def test_suggestions_understand_numbers_and_both_languages(client):
    first = lambda q: client.get(f"{V}/suggest", params={"q": q}).json()["items"][0]["href"]
    assert first("धारा १८") == "/read/a18" and first("18") == "/read/a18" and first("anusuchi 5") == "/read/s5" and first("part 3") == "/constitution#part-3"
    assert "/read/a28" in [x["href"] for x in client.get(f"{V}/suggest", params={"q": "right to pr"}).json()["items"]]
    assert client.get(f"{V}/suggest", params={"q": "who appoints the prime minister"}).json()["question"]


def test_unreviewed_questions_are_never_served(client):
    rows = client.get(f"{V}/quizzes", params={"count": 50}).json()["questions"]
    assert rows and all(r["review_status"] == "approved" and r["kind"] != "knowledge" for r in rows)


def test_the_flag_and_coat_of_arms_come_from_the_official_pages(client):
    for pid in ("s1", "s3"):
        r = client.get(f"{V}/figures/{pid}.webp")
        assert r.status_code == 200 and r.content[8:12] == b"WEBP" and len(r.content) > 5_000
    assert client.get(f"{V}/figures/s2.webp").status_code == 404


def test_the_owners_decisions_move_official_text_and_change_none_of_it(client):
    """Every word before and after must be the same; only the rows differ."""
    import collections

    from sqlalchemy import select

    from backend.app.core.db import SessionLocal
    from backend.app.models import ProvisionText
    from backend.app.services.corpus import get_corpus
    words = lambda rows: collections.Counter(w for m, t in rows for w in f"{m} {t}".replace("(", " ").replace(")", " ").split())
    with SessionLocal() as db:
        for g in ("ne", "en"):
            stored = [(t.marker, t.text) for t in db.scalars(select(ProvisionText).where(ProvisionText.version_id == get_corpus().versions[g].id))]
            assert words(stored) == words((e.texts[g].marker, e.texts[g].text) for e in get_corpus().entries.values() if g in e.texts), g
    a = client.get(f"{V}/provisions/a250").json()["tree"]["children"]
    eight = next(c for c in a if c["id"] == "a250.8")
    assert eight["ne"]["text"].startswith("राष्ट्रिय प्राकृतिक स्रोत") and eight["children"][0]["ne"]["text"].startswith("तर कुनै राजनीतिक पदमा")
    p = client.get(f"{V}/provisions/preamble").json()["tree"]["children"]
    assert len(p) == 7 and p[5]["ne"]["text"].startswith("जनताको प्रतिस्पर्धात्मक") and p[5]["en"]["text"].startswith("BEING COMMITTED")
    assert next(c for c in client.get(f"{V}/provisions/a242").json()["tree"]["children"] if c["id"] == "a242.8")["note"]
