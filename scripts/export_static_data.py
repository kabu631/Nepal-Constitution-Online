"""Write the data that the static site (GitHub Pages) needs in the browser: python scripts/export_static_data.py <folder>

Only what readers may see is exported: the published text, approved questions, and glossary pairs printed in the text.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from backend.app.api.public import FIGURES, _bi, _figure, _worst, glossary  # noqa: E402
from backend.app.core.config import ROOT  # noqa: E402
from backend.app.core.db import SessionLocal  # noqa: E402
from backend.app.models import QuizQuestion  # noqa: E402
from backend.app.rag import answer  # noqa: E402
from backend.app.rag.text import STOP, tokenize  # noqa: E402
from backend.app.services.corpus import get_corpus  # noqa: E402

SAMPLES = ["Right to equality", "समानताको हक", "maulik hak", "सङ्ग्रह संग्रह", "प्रदेशहरूको अधिकार", "Article 18", "धारा १८", "duties of citizens", "policies", "राष्ट्रपतिद्वारा नियुक्ति",
           "The Constitution’s “basic” rights — 2/3", "नागरिकता सम्बन्धी"]


def main(out: Path) -> None:
    c = get_corpus()
    out.mkdir(parents=True, exist_ok=True)

    def save(name: str, value) -> None:
        (out / name).write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")

    ids = dict.fromkeys(u.provision_id for u in c.units if u.kind != "outline")
    rows = []
    for i in ids:
        e = c.entries[i]
        rows.append({"id": i, "root": c.root(i).id, "part": c.root(i).part, "label": answer.label(c, e), "title": _bi(c.root(i)), "alignment": _worst(e),
                     "ne": " ".join(answer._flat(e, "ne")), "en": " ".join(answer._flat(e, "en"))})
    save("search.json", {"stop": sorted(STOP), "rows": rows})
    with SessionLocal() as db:
        qs = list(db.scalars(select(QuizQuestion).where(QuizQuestion.review_status == "approved").order_by(QuizQuestion.id)))
        terms = glossary(db)
    save("quiz.json", {"questions": [{"id": q.id, "kind": q.kind, "article": q.article_number, "part": q.part_number, "question": {"ne": q.question_ne, "en": q.question_en},
                                      "options": {"ne": q.options_ne, "en": q.options_en}, "answer": q.answer_index, "source": q.provision_id} for q in qs],
                       "sources": {p: answer.citation(c, p) for p in dict.fromkeys(q.provision_id for q in qs)}})
    import csv
    with (ROOT / "data" / "content" / "glossary.tsv").open(encoding="utf-8", newline="") as f:
        alias = {r["term_ne"]: r["aliases"] for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)}
    save("suggest.json", {"articles": [{"n": a.article, "title": _bi(a)} for a in c.articles], "schedules": [{"n": s.schedule, "title": _bi(s)} for s in c.schedules],
                          "parts": [{"n": p.number, "title": {"ne": p.title_ne, "en": p.title_en}} for p in c.parts.values()],
                          "terms": [{"term": t["term"], "aliases": [a.strip().lower() for a in alias.get(t["term"]["ne"], "").split(",") if a.strip()]} for t in terms]})
    pdf = str(ROOT / "data" / "source_documents" / c.versions["ne"].filename)
    for pid, box in FIGURES.items():
        (out / f"{pid}.webp").write_bytes(_figure(pdf, c.entries[pid].texts["ne"].page, box))
    print(f"{len(rows)} passages, {len(qs)} questions, {len(terms)} terms:", {p.name: p.stat().st_size for p in sorted(out.iterdir())})


if __name__ == "__main__":
    if sys.argv[1:] == ["--samples"]:  # for frontend/tests/static.test.ts
        print(json.dumps({"stop": sorted(STOP), "samples": [[s, tokenize(s)] for s in SAMPLES]}, ensure_ascii=False, indent=1))
    else:
        main(Path(sys.argv[1]))
