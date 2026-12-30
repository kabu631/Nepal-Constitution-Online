"""Evaluation questions live in a reviewable TSV; this loads and validates them."""
from __future__ import annotations

import csv
from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..core.config import ROOT
from ..models import EvaluationQuestion
from ..services.corpus import Corpus

PATH = ROOT / "data" / "evaluation" / "questions.tsv"


@dataclass
class Question:
    id: str
    language: str
    category: str
    difficulty: str
    query: str
    expected: list[str]
    answer_points: list[str]

    @property
    def answerable(self) -> bool:
        return bool(self.expected)

    @property
    def roots(self) -> set[str]:
        """Expected articles, schedules or parts, ignoring depth."""
        return {e.split(".")[0] for e in self.expected}


def load_questions() -> list[Question]:
    def items(s):
        return [x.strip() for x in s.split(";") if x.strip()]

    with PATH.open(encoding="utf-8", newline="") as f:
        return [Question(r["id"], r["language"], r["category"], r["difficulty"], r["query"], items(r["expected"]), items(r["answer_points"] or ""))
                for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)]


def validate(questions: list[Question], corpus: Corpus) -> list[str]:
    known = set(corpus.entries) | {f"part{n}" for n in corpus.parts}
    return [f"{q.id}: unknown provision {e}" for q in questions for e in q.expected if e not in known]


def sync(db: Session, questions: list[Question]) -> None:
    for q in questions:
        row = db.get(EvaluationQuestion, q.id) or EvaluationQuestion(id=q.id, human_verified=False)
        if row.query is not None and row.query != q.query:
            row.human_verified = False  # an edited question needs a new review
        row.query, row.language, row.category = q.query, q.language, q.category
        row.expected, row.answer_points, row.difficulty = q.expected, q.answer_points, q.difficulty
        db.add(row)
    db.commit()
