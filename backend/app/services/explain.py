"""Study notes for an article: stored ones first, generated once on demand when an LLM is configured."""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..models import Explanation, GlossaryTerm, LegalReference
from ..rag.embeddings import get_verifier
from ..rag.llm import LLMError, get_note_writer
from ..rag.verify import Evidence, check
from .content import full_text
from .corpus import Entry, get_corpus

PROMPT = """Explain this article of the Constitution of Nepal to a school student.
Use ONLY the article below. Add no facts, numbers, rights, exceptions or examples that it does not state.
Write in {language}. Use exactly this layout:
SIMPLE: two or three short, complete sentences
POINT: one key point as a complete sentence
POINT: one key point as a complete sentence

Article {n}. {title}
{text}"""
ATTEMPTS = 3


class DraftRejected(LLMError):
    """The model answered, but what it wrote is not supported by the article."""


def _evidence(e: Entry, lang: str) -> list[Evidence]:
    """The article as a whole and clause by clause: a short passage is easier to check a sentence against."""
    pieces = [e, *e.children]
    return [Evidence(i, {e.article}, " ".join(full_text(p, g) for g in ("ne", "en")), full_text(p, lang)) for i, p in enumerate(pieces, 1)]


def _checked(e: Entry, lang: str, raw: str) -> tuple[str, list[str]] | None:
    """The sentences that the article supports, or None when the draft is unusable. Nothing unsupported is kept."""
    raw = re.sub(r"[*#]", "", raw)
    first, *rest = re.split(r"\n\s*(?:POINT\s*\d*\s*[:.]|[-•]\s)", "\n" + raw)
    simple = first.split("SIMPLE:")[-1].strip()  # models like to add a line before it
    rest = [p.split("SIMPLE:")[0] for p in rest]
    evidence = _evidence(e, lang)

    def supported(text: str) -> str | None:
        v = check(text, evidence, get_verifier(), settings.min_entailment)
        return None if v.contradicted else re.sub(r"\s*\[\d+\]", "", v.text).replace("\n", " ").strip()

    if not simple or (lang == "ne" and not re.search(r"[\u0900-\u097f]{3}", simple)) or not (text := supported(simple)):
        return None
    points = [supported(p.strip()) for p in rest if p.strip()]
    if None in points:  # one false point means the model misread the article
        return None
    return text, [p for p in points if p][:4]


def _generate(e: Entry) -> Explanation:
    llm = get_note_writer()
    if llm is None:
        raise LLMError("No language model is configured, so new explanations cannot be written.")
    parts, writers = {}, set()
    for g, language in (("ne", "simple Nepali in Devanagari script"), ("en", "simple English")):
        prompt = PROMPT.format(language=language, n=e.article, title=e.title(g), text=full_text(e, g)[:6000])
        for _ in range(ATTEMPTS):
            if good := _checked(e, g, llm.generate("You write careful, plain study notes.", prompt, 600)):
                parts[g] = good
                writers.add(llm.name)
                break
        else:
            raise DraftRejected(f"The drafts did not match Article {e.article} and were discarded.")
    return Explanation(article_number=e.article, simple_ne=parts["ne"][0], example_ne="", key_points_ne=parts["ne"][1],
                       simple_en=parts["en"][0], example_en="", key_points_en=parts["en"][1], model=", ".join(sorted(writers)))


def explain(db: Session, number: int, generate: bool) -> dict | None:
    corpus = get_corpus()
    e = corpus.entries[f"a{number}"]
    x = db.scalar(select(Explanation).where(Explanation.article_number == number))
    if x is None or x.review_status == "rejected":
        if not generate:
            return None
        fresh = _generate(e)
        if x is not None:
            db.delete(x)
            db.flush()
        db.add(fresh)
        db.commit()
        x = fresh
    # readers get what a person has approved, unless the site is set to show unreviewed writing with its label
    allowed = ("approved", "unreviewed") if settings.show_unreviewed_ai else ("approved",)
    if x.review_status not in allowed:
        return None
    terms = [t for t in db.scalars(select(GlossaryTerm).where(GlossaryTerm.review_status.in_(allowed))) if number in t.articles]
    related = db.scalars(select(LegalReference.target_id).where(LegalReference.source_id == e.id, (LegalReference.origin == "textual") | LegalReference.review_status.in_(allowed), LegalReference.review_status != "rejected")).all()
    return {
        "article_number": number, "ai_generated": True, "model": x.model, "review_status": x.review_status,
        "simple": {"ne": x.simple_ne, "en": x.simple_en}, "example": {"ne": x.example_ne, "en": x.example_en},
        "key_points": {"ne": x.key_points_ne, "en": x.key_points_en},
        "terms": [{"ne": t.term_ne, "en": t.term_en, "definition": {"ne": t.definition_ne, "en": t.definition_en}} for t in terms],
        "related": [{"article": int(r[1:]), "title": {g: corpus.entries[r].title(g) for g in ("ne", "en")}} for r in dict.fromkeys(related)],
    }
