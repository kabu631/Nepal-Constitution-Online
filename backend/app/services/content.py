"""Load glossary, study notes, themes and quizzes into the database.

    python -m backend.app.services.content

This content was drafted by an AI model against the published text and is stored as "unreviewed" until
an administrator approves it. Loading refuses any item whose references do not exist, and any glossary
term that does not occur in the Nepali text of the articles it cites.
"""
from __future__ import annotations

import csv
import json
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from ingestion.normalizers.text import normalize_for_search

from ..core.config import ROOT
from ..core.db import SessionLocal
from ..models import Explanation, GlossaryTerm, LegalReference, QuizQuestion
from .corpus import Corpus, Entry, get_corpus
from .study import audit, questions

DIR = ROOT / "data" / "content"
DERIVED = ("article_title", "article_subject", "figures", "part")
AUTHOR = "Claude Opus 5.6 (drafted with the project)"


def full_text(e: Entry, lang: str) -> str:
    own = " ".join(x for x in (e.texts[lang].title, e.texts[lang].text) if x) if lang in e.texts else ""
    return " ".join([own] + [full_text(c, lang) for c in e.children])


def read_glossary() -> list[dict]:
    with (DIR / "glossary.tsv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def load_content(db: Session, corpus: Corpus) -> list[str]:
    notes: list[str] = []

    for g in read_glossary():
        arts = [int(n) for n in g["articles"].split(",")]
        stem = normalize_for_search(g["term_ne"])
        found = [n for n in arts if stem in normalize_for_search(full_text(corpus.entries[f"a{n}"], "ne"))]
        if not found:
            notes.append(f"glossary: '{g['term_ne']}' does not occur in articles {arts}; skipped")
            continue
        row = db.scalar(select(GlossaryTerm).where(GlossaryTerm.term_ne == g["term_ne"])) or GlossaryTerm(term_ne=g["term_ne"])
        if row.review_status != "approved":
            row.term_en, row.definition_ne, row.definition_en, row.articles = g["term_en"], g["definition_ne"], g["definition_en"], arts
            row.review_status = row.review_status or "unreviewed"
        db.add(row)

    for line in (DIR / "explanations.jsonl").read_text(encoding="utf-8").splitlines():
        x = json.loads(line)
        if f"a{x['a']}" not in corpus.entries or db.scalar(select(Explanation).where(Explanation.article_number == x["a"])):
            continue
        db.add(Explanation(article_number=x["a"], simple_ne=x["ne"], simple_en=x["en"], example_ne=x["xne"], example_en=x["xen"],
                           key_points_ne=x["kne"], key_points_en=x["ken"], model=AUTHOR))

    for t in json.loads((DIR / "themes.json").read_text(encoding="utf-8")):
        for n in t["articles"]:
            ids = (f"a{t['hub']}", f"a{n}")
            if not db.scalar(select(LegalReference).where(LegalReference.source_id == ids[0], LegalReference.target_id == ids[1],
                                                          LegalReference.origin == "curated", LegalReference.theme == t["key"])):
                db.add(LegalReference(source_id=ids[0], target_id=ids[1], origin="curated", theme=t["key"]))

    have = set(db.scalars(select(QuizQuestion.key)))
    for line in (DIR / "quiz.jsonl").read_text(encoding="utf-8").splitlines():
        x = json.loads(line)
        e = corpus.entries.get(x["p"])
        if e is None:
            notes.append(f"quiz: unknown provision {x['p']}; skipped")
            continue
        root = corpus.root(x["p"])
        if (key := f"k:{x['p']}") not in have:
            db.add(QuizQuestion(key=key, kind="knowledge", article_number=root.article, part_number=root.part, provision_id=x["p"], question_ne=x["qn"],
                                question_en=x["qe"], options_ne=x["on"], options_en=x["oe"], answer_index=x["c"]))
    # these come straight from the printed text, so there is nothing to review; after a new version is published they are rebuilt
    derived = {}
    for q in questions(corpus):
        if wrong := audit(corpus, q):
            notes.append(f"quiz: {q['key']} left out: {wrong}")
        else:
            derived[q["key"]] = q
    for row in db.scalars(select(QuizQuestion).where(QuizQuestion.kind.in_(DERIVED))).all():
        new = derived.pop(row.key, None)
        if new is None:
            db.delete(row)
        elif row.question_ne != new["question_ne"] or row.question_en != new["question_en"]:
            for k, v in new.items():
                setattr(row, k, v)
    db.add_all(QuizQuestion(**q, review_status="approved") for q in derived.values())
    db.commit()
    return notes


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with SessionLocal() as session:
        for n in load_content(session, get_corpus()):
            print(n)
        for model in (GlossaryTerm, Explanation, LegalReference, QuizQuestion):
            print(model.__tablename__, len(session.scalars(select(model)).all()))
