from __future__ import annotations

import json
import io
import re
import threading
from datetime import datetime, timezone
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ingestion.normalizers.text import normalize_for_search, to_nepali_digits

from ..core.config import ROOT, settings
from ..core.db import get_db
from ..core.security import general_limit, model_limit
from ..models import Bookmark, DocumentVersion, EvaluationRun, GlossaryTerm, LegalReference, QuizAttempt, QuizQuestion
from ..rag import answer
from ..rag.llm import LLMError, get_note_writer
from ..rag.text import tokenize
from ..schemas import BookmarkRequest, ChatRequest, ExplainRequest, QuizSubmit
from ..services import accounts, editorial, study
from ..services.content import full_text, read_glossary
from ..services.corpus import Entry, get_corpus
from ..services.explain import DraftRejected, explain

router = APIRouter(prefix="/api/v1", dependencies=[Depends(general_limit)])
DB = Annotated[Session, Depends(get_db)]
LANGS = ("ne", "en")


def _bi(e: Entry) -> dict:
    return {g: e.title(g) for g in LANGS}


def _summary(e: Entry) -> dict:
    return {"id": e.id, "number": e.article or e.schedule, "part": e.part, "title": _bi(e), "alignment": _worst(e), "amended": any(_amended(e))}


def _amended(e: Entry):
    yield any(t.amended for t in e.texts.values())
    for c in e.children:
        yield from _amended(c)


def _worst(e: Entry) -> str:
    """The least certain status anywhere inside a provision, so that a problem cannot hide in a clause."""
    order = ["verified", "auto_aligned", "requires_review", "ambiguous", "unmatched"]
    here = e.alignment.status if e.alignment else "unmatched"
    return max([here] + [_worst(c) for c in e.children], key=order.index)


def _tree(e: Entry) -> dict:
    corpus = get_corpus()
    en = corpus.english_for(e)

    def side(x: Entry | None, g: str):
        t = x.texts.get(g) if x else None
        return {"marker": t.marker, "text": t.text, "page": t.page, "amended": t.amended} if t else None

    a = e.alignment
    return {"id": e.id, "kind": e.kind, "ne": side(e, "ne"), "en": side(en, "en"),
            "alignment": {"status": a.status if a else "unmatched", "confidence": a.confidence if a else 0, "reasons": a.reasons if a else []},
            "note": editorial.NOTES.get(e.id), "children": [_tree(c) for c in e.children]}


def _order(pid: str) -> tuple[str, int]:
    """Articles before schedules, each by number."""
    return pid[0], int(pid[1:]) if pid[1:].isdigit() else 0


def _root(pid: str) -> Entry:
    e = get_corpus().entries.get(pid)
    if e is None:
        raise HTTPException(404, "That provision does not exist in the published Constitution.")
    return e


def _sources() -> dict:
    return {g: {"version_id": v.id, "label": v.label, "source_url": v.source_url, "sha256": v.sha256, "is_primary_text": v.is_primary_text,
                "publication_date": v.publication_date, "amendment_status": v.amendment_status, "retrieved_on": str(v.retrieved_on),
                "pages": v.report.get("pages")} for g, v in get_corpus().versions.items()}


@router.get("/parts")
def parts():
    c = get_corpus()
    arts = c.articles
    return {"parts": [{"number": p.number, "title": {"ne": p.title_ne, "en": p.title_en}, "articles": [_summary(a) for a in arts if a.part == p.number]}
                      for p in c.parts.values()],
            "schedules": [_summary(s) for s in c.schedules]}


@router.get("/articles")
def articles(part: int | None = None, page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 50):
    rows = [a for a in get_corpus().articles if part is None or a.part == part]
    return {"total": len(rows), "page": page, "items": [_summary(a) for a in rows[(page - 1) * page_size: page * page_size]]}


def _provision(e: Entry) -> dict:
    c = get_corpus()
    order = [c.entries["preamble"], *c.articles, *c.schedules]
    i = next(k for k, x in enumerate(order) if x.id == e.id)
    p = c.parts.get(e.part)
    return {**_summary(e), "kind": e.kind, "part_title": {"ne": p.title_ne, "en": p.title_en} if p else None, "tree": _tree(e),
            "pages": {g: [t.page, t.page_end] for g, t in e.texts.items()},
            "previous": {"id": order[i - 1].id, "title": _bi(order[i - 1])} if i else None,
            "next": {"id": order[i + 1].id, "title": _bi(order[i + 1])} if i + 1 < len(order) else None,
            "sources": _sources()}


@router.get("/articles/{number}/bilingual")
def bilingual(number: int):
    return _provision(_root(f"a{number}"))


@router.get("/articles/{number}/related")
def related(number: int, db: DB):
    _root(f"a{number}")
    c = get_corpus()
    themes = {t["key"]: {"ne": t["ne"], "en": t["en"]} for t in _themes()}
    pid = f"a{number}"
    out = []
    for r in db.scalars(select(LegalReference).where((LegalReference.source_id == pid) | (LegalReference.target_id == pid), LegalReference.review_status != "rejected")):
        if r.origin != "textual" and not _visible(r):
            continue
        outgoing = r.source_id == pid
        other = r.target_id if outgoing else r.source_id
        out.append({"id": other, "article": c.entries[other].article, "title": _bi(c.entries[other]), "origin": r.origin, "languages": r.languages,
                    "direction": ("cites" if outgoing else "cited_by") if r.origin == "textual" else "theme", "theme": themes.get(r.theme),
                    "review_status": r.review_status})
    return {"article": number, "related": sorted(out, key=lambda x: (x["origin"] != "textual", x["direction"], _order(x["id"])))}


@router.get("/articles/{number}")
def article(number: int):
    return _provision(_root(f"a{number}"))


@router.get("/provisions/{pid}")
def provision(pid: str):
    e = _root(pid)
    if e.parent is not None:
        raise HTTPException(404, "Ask for a whole article, a schedule or the preamble.")
    return _provision(e)


@lru_cache
def _visible(row) -> bool:
    """AI-written or AI-chosen material reaches readers only after a person has approved it."""
    return row.review_status == "approved" or (settings.show_unreviewed_ai and row.review_status != "rejected")


def _themes() -> list[dict]:
    return json.loads((ROOT / "data" / "content" / "themes.json").read_text(encoding="utf-8"))


@router.get("/themes")
def themes(db: DB):
    c = get_corpus()
    if not settings.show_unreviewed_ai:  # only the links that a person has approved
        ok = {(r.theme, r.target_id) for r in db.scalars(select(LegalReference).where(LegalReference.origin == "curated")) if _visible(r)}
        shown = [{**t, "articles": [n for n in t["articles"] if (t["key"], f"a{n}") in ok]} for t in _themes()]
    else:
        shown = _themes()
    return [{"key": t["key"], "title": {"ne": t["ne"], "en": t["en"]}, "articles": [{"article": n, "title": _bi(c.entries[f"a{n}"])} for n in [t["hub"], *t["articles"]]]}
            for t in shown if t["articles"]]


def _snippet(text: str, query: str, width: int = 220) -> str:
    """The stretch of text with the most query terms, cut at word boundaries."""
    terms = set(tokenize(query))
    words = text.split()
    if len(text) <= width:
        return text
    flags = [bool(terms & set(tokenize(w))) for w in words]
    size = max(8, round(width / (len(text) / len(words))))
    best = max(range(max(1, len(words) - size + 1)), key=lambda i: (sum(flags[i:i + size]), -i))
    return ("… " if best else "") + " ".join(words[best:best + size]) + (" …" if best + size < len(words) else "")


@router.get("/search")
def search(q: Annotated[str, Query(min_length=1, max_length=300)], part: int | None = None, exact: bool = False,
           page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=50)] = 10):
    c, terms = get_corpus(), q
    if exact:
        needle = normalize_for_search(q)
        found = []
        for e in c.entries.values():
            root = c.root(e.id)
            if part and root.part != part:
                continue
            for g, t in e.texts.items():
                hay = f"{t.title} {t.text}".strip()
                if needle in normalize_for_search(hay):
                    found.append((e, g, None))
                    break
    else:
        found, seen = [], set()
        result = answer.search(q, part=part)
        terms = result.query.search_text  # includes the Nepali for romanised terms, so that snippets match too
        for h in result.hits:
            if h.unit.kind == "outline":
                p = c.parts[h.unit.part]
                key, item = f"part{p.number}", ("part", p, h.score)
            else:
                e = c.entries[h.unit.provision_id]
                key, item = c.root(e.id).id, (e, None, h.score)
            if key not in seen and (h.score > 0.005 or len(found) < 3):
                seen.add(key)
                found.append(item)
    items = []
    for e, g, s in found[(page - 1) * page_size: page * page_size]:
        if e == "part":
            items.append({"id": f"part{g.number}", "href": f"/constitution#part-{g.number}", "label": {"ne": f"भाग {to_nepali_digits(g.number)}", "en": f"Part {g.number}"},
                          "title": {"ne": g.title_ne, "en": g.title_en}, "snippet": {"ne": "", "en": ""}, "score": s, "alignment": None})
            continue
        root = c.root(e.id)
        flat = {l: " ".join(answer._flat(e, l)) for l in LANGS}
        items.append({"id": e.id, "href": f"/read/{root.id}" + (f"#{e.id}" if e is not root else ""), "label": answer.label(c, e), "title": _bi(root),
                      "snippet": {l: _snippet(flat[l], terms) for l in LANGS}, "score": round(s, 3) if s is not None else None, "alignment": _worst(e)})
    first = next((c.root(e.id).id for e, *_ in found if e != "part"), None)
    facts = [_fact(f) for f in study.facts(c) if first and c.root(f.provision_id).id == first][:4] if page == 1 else []
    return {"query": q, "terms": terms, "exact": exact, "total": len(found), "page": page, "items": items, "facts": facts}


@router.post("/chat", dependencies=[Depends(model_limit)])
def chat(body: ChatRequest):
    return answer.ask(body.question.strip(), body.answer_language, [t.model_dump() for t in body.history])


@router.get("/articles/{number}/explanation")
def stored_explanation(number: int, db: DB):
    _root(f"a{number}")
    return {"explanation": explain(db, number, generate=False), "can_write": settings.show_unreviewed_ai and get_note_writer() is not None}


@router.post("/explain", dependencies=[Depends(model_limit)])
def explain_article(body: ExplainRequest, db: DB):
    _root(f"a{body.article_number}")
    if not settings.show_unreviewed_ai:
        raise HTTPException(403, "Notes written by AI are not shown until a person has approved them.")
    try:
        return {"explanation": explain(db, body.article_number, generate=True)}
    except DraftRejected as e:
        raise HTTPException(502, str(e)) from e
    except LLMError as e:
        raise HTTPException(503, str(e)) from e


@router.get("/glossary")
def glossary(db: DB, q: str = ""):
    c = get_corpus()
    needle = normalize_for_search(q)
    rows = db.scalars(select(GlossaryTerm).where(GlossaryTerm.review_status != "rejected").order_by(GlossaryTerm.term_en)).all()
    def printed(t: GlossaryTerm) -> bool:
        """Both words stand in one of the cited articles, so the pair itself comes from the official texts."""
        return any(normalize_for_search(t.term_ne) in normalize_for_search(full_text(c.entries[f"a{n}"], "ne"))
                   and re.search(rf"\b{re.escape(t.term_en.lower())}", full_text(c.entries[f"a{n}"], "en").lower()) for n in t.articles)

    # an unapproved entry is reduced to what the two official texts themselves show: the pair of words and where they stand
    rows = [t for t in rows if _visible(t) or printed(t)]
    return [{"id": t.id, "printed": printed(t), "term": {"ne": t.term_ne, "en": t.term_en}, "definition": {"ne": t.definition_ne, "en": t.definition_en} if _visible(t) else {"ne": "", "en": ""}, "review_status": t.review_status,
             "articles": [{"article": n, "title": _bi(c.entries[f"a{n}"])} for n in t.articles]}
            for t in rows if not needle or needle in normalize_for_search(f"{t.term_ne} {t.term_en}")]


Client = Annotated[str, Query(pattern=r"^[0-9a-fA-F-]{36}$")]


def _memory(db: Session, client_id: str) -> dict:
    return study.remember(db.execute(select(QuizAttempt.question_id, QuizAttempt.correct, QuizAttempt.created_at)
                                     .where(QuizAttempt.client_id == client_id).order_by(QuizAttempt.created_at, QuizAttempt.id)).all())


@router.get("/quizzes")
def quizzes(request: Request, db: DB, kind: str | None = None, part: int | None = None, article: int | None = None, count: Annotated[int, Query(ge=1, le=50)] = 10,
            client_id: Annotated[str | None, Query(pattern=r"^[0-9a-fA-F-]{36}$", description="Choose questions to suit this reader's past answers")] = None):
    # exam candidates learn from these, so only answers printed in the text or approved by a person are served
    s = select(QuizQuestion).where(QuizQuestion.review_status == "approved")
    for col, v in ((QuizQuestion.kind, kind), (QuizQuestion.part_number, part), (QuizQuestion.article_number, article)):
        if v is not None:
            s = s.where(col == v)
    rows = list(db.scalars(s))
    client_id = accounts.owner_id(db, request, client_id)
    picked = study.choose(rows, _memory(db, client_id) if client_id else {}, count, datetime.now(timezone.utc))
    # the correct answer is only revealed by /quiz/submit
    return {"available": len(rows), "questions": [{"id": r.id, "kind": r.kind, "article": r.article_number, "question": {"ne": r.question_ne, "en": r.question_en},
                                                   "options": {"ne": r.options_ne, "en": r.options_en}, "review_status": r.review_status, "why": why} for r, why in picked]}


@router.post("/quiz/submit")
def submit(body: QuizSubmit, request: Request, db: DB):
    c, owner = get_corpus(), accounts.owner_id(db, request, body.client_id)
    out = []
    for a in body.answers:
        q = db.get(QuizQuestion, a.question_id)
        if q is None or (a.chosen is not None and a.chosen >= len(q.options_ne)):
            raise HTTPException(422, "Unknown question or option.")
        ok = a.chosen == q.answer_index
        if a.chosen is not None:  # a skipped question says nothing about what the reader knows
            db.add(QuizAttempt(client_id=owner, question_id=q.id, chosen=a.chosen, correct=ok))
        out.append({"question_id": q.id, "correct": ok, "answer_index": q.answer_index, "source": answer.citation(c, q.provision_id)})
    db.commit()
    return {"score": sum(r["correct"] for r in out), "total": len(out), "results": out}


def _read_again(db: Session, memory: dict) -> list[dict]:
    c, missed = get_corpus(), [i for i, m in memory.items() if m.missed]
    rows = db.execute(select(QuizQuestion.article_number, func.count()).where(QuizQuestion.id.in_(missed)).group_by(QuizQuestion.article_number)
                      .order_by(func.count().desc(), QuizQuestion.article_number).limit(8)).all() if missed else []
    return [{"article": n, "title": _bi(c.entries[f"a{n}"]), "missed": k} for n, k in rows if f"a{n}" in c.entries]


@router.get("/progress")
def progress(client_id: Client, request: Request, db: DB):
    client_id = accounts.owner_id(db, request, client_id)
    rows = db.execute(select(QuizQuestion.part_number, func.count(), func.count().filter(QuizAttempt.correct)).join(QuizAttempt)
                      .where(QuizAttempt.client_id == client_id).group_by(QuizQuestion.part_number)).all()
    c, now, memory = get_corpus(), datetime.now(timezone.utc), _memory(db, client_id)
    return {"answered": sum(r[1] for r in rows), "correct": sum(r[2] for r in rows),
            "available": db.scalar(select(func.count()).select_from(QuizQuestion).where(QuizQuestion.review_status == "approved")),
            "seen": len(memory), "due": sum(m.due(now) for m in memory.values()), "missed": sum(m.missed for m in memory.values()),
            "learned": sum(not m.missed and m.streak >= 2 for m in memory.values()),
            # the study plan: articles behind the questions last answered wrongly, most often missed first
            "read_again": _read_again(db, memory),
            "parts": [{"part": p, "title": {"ne": c.parts[p].title_ne, "en": c.parts[p].title_en}, "answered": n, "correct": k} for p, n, k in sorted(rows)]}


def _fact(f: study.Fact) -> dict:
    c = get_corpus()
    return {"provision_id": f.provision_id, "label": answer.label(c, c.entries[f.provision_id]), "title": _bi(c.root(f.provision_id)), "part": f.part, "unit": f.unit,
            "value": f.value, "figure": f.figure, "sentence": f.sentence, "href": f"/read/{c.root(f.provision_id).id}#{f.provision_id}"}


@router.get("/facts")
def key_figures(part: int | None = None, unit: str | None = None):
    """Terms, ages, deadlines, majorities and percentages on which the Nepali and English texts agree."""
    return [_fact(f) for f in study.facts(get_corpus()) if (part is None or f.part == part) and (unit is None or f.unit == unit)]


@router.get("/suggest")
def suggest(q: Annotated[str, Query(min_length=1, max_length=100)]):
    """Suggestions while typing. Uses headings and the glossary only, no model."""
    return {"question": study.is_question(q), "items": study.suggest(get_corpus(), _aliases(), q)}


@lru_cache(maxsize=1)
def _aliases() -> list[dict]:
    return read_glossary()


@router.get("/bookmarks")
def bookmarks(client_id: Client, request: Request, db: DB):
    c, client_id = get_corpus(), accounts.owner_id(db, request, client_id)
    ids = db.scalars(select(Bookmark.provision_id).where(Bookmark.client_id == client_id).order_by(Bookmark.created_at.desc())).all()
    return [{"provision_id": i, "label": answer.label(c, c.entries[i]), "title": _bi(c.root(i)), "root": c.root(i).id} for i in ids if i in c.entries]


@router.post("/bookmarks", status_code=201)
def add_bookmark(body: BookmarkRequest, request: Request, db: DB):
    owner = accounts.owner_id(db, request, body.client_id)
    _root(body.provision_id)
    if db.scalar(select(func.count()).select_from(Bookmark).where(Bookmark.client_id == owner)) >= 500:
        raise HTTPException(422, "You have reached the limit of 500 bookmarks.")
    db.merge(Bookmark(client_id=owner, provision_id=body.provision_id))
    db.commit()
    return {"ok": True}


@router.delete("/bookmarks")
def remove_bookmark(body: BookmarkRequest, request: Request, db: DB):
    owner = accounts.owner_id(db, request, body.client_id)
    db.execute(delete(Bookmark).where(Bookmark.client_id == owner, Bookmark.provision_id == body.provision_id))
    db.commit()
    return {"ok": True}


@router.get("/sources")
def sources():
    return _sources()


_drawing = threading.Lock()  # the PDF library must not be used from two threads at once


def _webp(pix) -> bytes:
    """Lossless, so the page looks exactly as it did, at well under half the size of a PNG."""
    from PIL import Image

    out = io.BytesIO()
    Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(out, "WEBP", lossless=True, method=3)
    return out.getvalue()


@lru_cache(maxsize=64)
def _render(path: str, page: int) -> bytes | None:
    import pymupdf

    with _drawing, pymupdf.open(path) as doc:
        return _webp(doc[page - 1].get_pixmap(dpi=110)) if 1 <= page <= len(doc) else None


@router.get("/sources/{version_id}/pages/{page}.webp")
def source_page(version_id: int, page: int, db: DB):
    """The page of the official PDF that a citation points to, so readers can check it themselves."""
    v = db.get(DocumentVersion, version_id)
    path = ROOT / "data" / "source_documents" / re.sub(r"[/\\]", "", v.filename) if v and v.is_published else None
    if path is None or not path.exists() or (img := _render(str(path), page)) is None:
        raise HTTPException(404, "That source page is not available.")
    return Response(img, media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


# the two pictures that are part of the Constitution: where they stand on the official Nepali pages, in points
FIGURES = {"s1": (130, 145, 318, 390), "s3": (183, 203, 416, 407)}


@lru_cache(maxsize=4)
def _figure(path: str, page: int, box: tuple) -> bytes:
    import pymupdf

    with _drawing, pymupdf.open(path) as doc:
        return _webp(doc[page - 1].get_pixmap(dpi=220, clip=pymupdf.Rect(box)))


@router.get("/figures/{pid}.webp")
def figure(pid: str):
    """The national flag (Schedule 1) and the coat of arms (Schedule 3), cut from the official document."""
    c = get_corpus()
    path = ROOT / "data" / "source_documents" / re.sub(r"[/\\]", "", c.versions["ne"].filename)
    if pid not in FIGURES or not path.exists():
        raise HTTPException(404, "There is no picture for this provision.")
    return Response(_figure(str(path), c.entries[pid].texts["ne"].page, FIGURES[pid]), media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/evaluation/summary")
def evaluation_summary(db: DB):
    """Headline results of the latest runs. Failures and logs are for administrators."""
    out = {}
    for kind in ("retrieval", "models", "generation"):
        run = db.scalar(select(EvaluationRun).where(EvaluationRun.kind == kind).order_by(EvaluationRun.id.desc()).limit(1))
        if run:
            out[kind] = {"created_at": run.created_at, "config": run.config, "metrics": run.metrics}
    return out


@router.get("/references")
def references(db: DB):
    """Every cross-reference to an article that the Constitution itself makes, in an article or a schedule."""
    c = get_corpus()
    rows = db.scalars(select(LegalReference).where(LegalReference.origin == "textual")).all()
    return [{"source": r.source_id, "source_title": _bi(c.entries[r.source_id]), "target": r.target_id, "target_title": _bi(c.entries[r.target_id]), "languages": r.languages}
            for r in sorted(rows, key=lambda r: (_order(r.source_id), _order(r.target_id)))]
