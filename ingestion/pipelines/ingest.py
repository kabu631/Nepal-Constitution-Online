"""Register source PDFs and turn a Nepali/English pair into stored, aligned provisions.

    python -m ingestion.pipelines.ingest register [--manifest path]
    python -m ingestion.pipelines.ingest run [--publish]

Ingesting never touches the published version. Publishing is a separate, explicit step.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from backend.app.core.config import ROOT
from backend.app.core.db import SessionLocal
from backend.app.models import (Alignment, AlignmentHistory, Document, DocumentVersion, IngestionJob, LegalReference, Part, Provision,
                                ProvisionText, SourcePage)

from ..alignment.engine import Unit, align
from ..extractors.pdf import extract, report_dict
from ..extractors.roundtrip import check as roundtrip
from ..parsers.references import article_references
from ..parsers.structure import Node, ParsedConstitution, parse

SOURCE_DIR = ROOT / "data" / "source_documents"
MIN_ROUNDTRIP = 0.999


class IngestionError(Exception):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register_manifest(db: Session, manifest: Path = SOURCE_DIR / "manifest.json") -> list[DocumentVersion]:
    m = json.loads(manifest.read_text(encoding="utf-8"))
    if not db.get(Document, m["document_id"]):
        db.add(Document(id=m["document_id"], title_ne=m["title"]["ne"], title_en=m["title"]["en"]))
        db.flush()
    out = []
    for v in m["versions"]:
        path = SOURCE_DIR / v["filename"]
        if not path.exists():
            raise IngestionError(f"{v['filename']} is missing. Run scripts/fetch_sources.py or copy it to {SOURCE_DIR}.")
        if sha256(path) != v["sha256"]:
            raise IngestionError(f"{v['filename']} does not match its recorded SHA-256; register it as a new version instead.")
        row = db.scalar(select(DocumentVersion).where(DocumentVersion.language == v["language"], DocumentVersion.sha256 == v["sha256"]))
        if row is None:
            row = DocumentVersion(document_id=m["document_id"], **{**v, "retrieved_on": date.fromisoformat(v["retrieved_on"])})
            db.add(row)
        out.append(row)
    db.commit()
    return out


def _flatten(p: ParsedConstitution) -> list[dict]:
    """Reading-order rows for every unit in one language."""
    rows: list[dict] = []

    def add(node: Node, parent: str | None, **ctx):
        rows.append(dict(id=node.path, parent=parent, kind=node.kind, marker=node.marker, text=node.text.strip(), title=ctx.get("title", ""),
                         page=node.page, page_end=max(node.page_end, node.page), amended=node.amended,
                         part=ctx.get("part"), article=ctx.get("article"), schedule=ctx.get("schedule")))
        for c in node.children:
            add(c, node.path, **{**ctx, "title": ""})

    p.preamble.kind = "preamble"
    add(p.preamble, None)
    for a in p.articles:
        a.body.kind = "article"
        add(a.body, None, title=a.title, part=a.part, article=a.number)
    for s in p.schedules:
        s.body.text, s.body.amended = s.relates_to, s.amended
        add(s.body, None, title=s.title, schedule=s.number)
    for r in rows:  # parents end where their last descendant ends
        r["page_end"] = max([r["page_end"]] + [x["page_end"] for x in rows if x["id"].startswith(r["id"] + ".")]) if r["parent"] is None else r["page_end"]
    return rows


def _validate(parsed: ParsedConstitution, report: dict, rt: dict) -> None:
    problems = []
    if [a.number for a in parsed.articles] != list(range(1, len(parsed.articles) + 1)) or not parsed.articles:
        problems.append("article numbers are not a complete sequence")
    if [p["number"] for p in parsed.parts] != list(range(1, len(parsed.parts) + 1)):
        problems.append("part numbers are not a complete sequence")
    if report["undecodable"]:
        problems.append(f"{report['undecodable']} characters could not be decoded")
    if rt.get("applicable") and rt["match_rate"] < MIN_ROUNDTRIP:
        problems.append(f"glyph round-trip check only matched {rt['match_rate']:.2%} of words")
    if problems:
        raise IngestionError(f"{parsed.lang}: " + "; ".join(problems))


def run_job(db: Session, job: IngestionJob, embed=None) -> IngestionJob:
    job.status, job.attempts, job.error = "running", job.attempts + 1, ""
    job.log = []
    db.commit()

    def log(msg):
        job.log = [*job.log, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "message": msg}]
        db.commit()

    try:
        _ingest(db, job, log, embed)
        job.status = "succeeded"
    except Exception as e:  # recorded on the job so that an administrator can retry
        db.rollback()
        job.status, job.error = "failed", f"{type(e).__name__}: {e}"
        for vid in (job.ne_version_id, job.en_version_id):
            v = db.get(DocumentVersion, vid)
            if v.status != "processed":
                v.status = "failed"
    job.finished_at = datetime.now(timezone.utc)
    db.commit()
    return job


def _ingest(db: Session, job: IngestionJob, log, embed) -> None:
    versions = {"ne": db.get(DocumentVersion, job.ne_version_id), "en": db.get(DocumentVersion, job.en_version_id)}
    parsed: dict[str, ParsedConstitution] = {}
    pages = {}
    for lang, v in versions.items():
        path = SOURCE_DIR / v.filename
        if sha256(path) != v.sha256:
            raise IngestionError(f"{v.filename} changed on disk since it was registered")
        lines, reports = extract(path)
        parsed[lang] = parse(lines, lang)
        rep, rt = report_dict(reports), roundtrip(path)
        _validate(parsed[lang], rep, rt)
        pages[lang] = (lines, reports)
        v.report = {**rep, "roundtrip": rt, "parser_warnings": parsed[lang].warnings, "footnotes": parsed[lang].footnotes,
                    "parts": len(parsed[lang].parts), "articles": len(parsed[lang].articles), "schedules": len(parsed[lang].schedules)}
        log(f"{lang}: {rep['pages']} pages, {len(parsed[lang].articles)} articles, {len(parsed[lang].warnings)} parser warnings")

    rows = {lang: {r["id"]: r for r in _flatten(p)} for lang, p in parsed.items()}
    if embed is None:
        from backend.app.rag.embeddings import get_embedder

        embed = get_embedder().passages
    matches = align(*({k: Unit(k, r["parent"], r["title"], r["text"]) for k, r in rows[lang].items()} for lang in ("ne", "en")), embed)
    log("aligned: " + ", ".join(f"{s} {sum(m.status == s for m in matches)}" for s in ("auto_aligned", "requires_review", "ambiguous", "unmatched")))

    # everything below is one transaction
    # Parts and provisions are shared by all versions, so rows that exist are only changed on publishing.
    parts = [[a["number"], a["title"], b["title"]] for a, b in zip(parsed["ne"].parts, parsed["en"].parts)]
    for number, title_ne, title_en in parts:
        if db.get(Part, number) is None:
            db.add(Part(number=number, title_ne=title_ne, title_en=title_en))
    db.flush()
    order = list(rows["ne"])
    for k in rows["en"]:  # place English-only units after their nearest preceding shared sibling
        if k not in rows["ne"]:
            keys = list(rows["en"])
            prev = next((x for x in reversed(keys[: keys.index(k)]) if x in order), None)
            order.insert(order.index(prev) + 1 if prev else 0, k)
    existing = set(db.scalars(select(Provision.id)))
    layout = []
    for pos, k in enumerate(order):
        r = rows["ne"].get(k) or rows["en"][k]
        values = dict(parent_id=r["parent"], kind=r["kind"], part_number=r["part"], article_number=r["article"], schedule_number=r["schedule"], position=pos)
        layout.append({"id": k, **values})
        if k not in existing:
            db.add(Provision(id=k, **values))
        if pos % 200 == 0:
            db.flush()
    db.flush()
    for lang, v in versions.items():
        db.execute(delete(ProvisionText).where(ProvisionText.version_id == v.id))
        db.execute(delete(SourcePage).where(SourcePage.version_id == v.id))
        db.add_all(ProvisionText(provision_id=k, version_id=v.id, language=lang, marker=r["marker"], title=r["title"], text=r["text"],
                                 page=r["page"], page_end=r["page_end"], amended=r["amended"]) for k, r in rows[lang].items())
        lines, reports = pages[lang]
        by_page: dict[int, list[str]] = {}
        for ln in lines:
            by_page.setdefault(ln.page, []).append(ln.text)
        db.add_all(SourcePage(version_id=v.id, page=r.page, text="\n".join(by_page.get(r.page, [])), repaired_chars=r.repaired,
                              undecodable_chars=r.undecodable) for r in reports)
        v.status = "processed"
    db.flush()

    pair = (versions["ne"].id, versions["en"].id)
    versions["ne"].report = {**versions["ne"].report, "layout": {"en_version": pair[1], "parts": parts, "provisions": layout}}
    decided = {h for h in db.scalars(select(AlignmentHistory.provision_id))}
    current = {a.provision_id: a for a in db.scalars(select(Alignment).where(Alignment.ne_version_id == pair[0], Alignment.en_version_id == pair[1]))}
    for m in matches:
        a = current.get(m.id)
        if a is None:
            db.add(Alignment(provision_id=m.id, ne_version_id=pair[0], en_version_id=pair[1], status=m.status, confidence=m.confidence,
                             reasons=m.reasons, en_provision_id=m.id if m.id in rows["en"] else None))
        elif m.id not in decided:  # never overwrite a human decision when re-running
            a.status, a.confidence, a.reasons = m.status, m.confidence, m.reasons

    log(f"stored {len(order)} provisions")
    db.commit()


def _apply_layout(db: Session, ne: DocumentVersion, en: DocumentVersion) -> None:
    """Order, headings and textual cross-references as they are in the pair being published."""
    layout = ne.report.get("layout") or {}
    if layout.get("en_version") == en.id:
        for number, title_ne, title_en in layout["parts"]:
            db.merge(Part(number=number, title_ne=title_ne, title_en=title_en))
        db.execute(update(Provision), layout["provisions"])
    db.execute(delete(LegalReference).where(LegalReference.origin == "textual"))
    refs: dict[tuple[str, str], set[str]] = {}
    texts = db.scalars(select(ProvisionText).where(ProvisionText.version_id.in_((ne.id, en.id)))).all()
    ids = {t.provision_id for t in texts}
    for t in texts:
        root = t.provision_id.split(".")[0]
        for n in article_references(t.text, t.language):
            if f"a{n}" != root and f"a{n}" in ids:
                refs.setdefault((root, f"a{n}"), set()).add(t.language)
    db.add_all(LegalReference(source_id=s, target_id=t, origin="textual", languages="+".join(sorted(ls, reverse=True)), review_status="approved")
               for (s, t), ls in sorted(refs.items()))


def publish(db: Session, ne_id: int, en_id: int) -> None:
    """Make one pair the published Constitution, in a single transaction."""
    ne, en = db.get(DocumentVersion, ne_id), db.get(DocumentVersion, en_id)
    for v, lang in ((ne, "ne"), (en, "en")):
        if v is None or v.language != lang or v.status != "processed":
            raise IngestionError(f"version {v.id if v else '?'} is not a processed {lang} document")
    if not db.scalar(select(func.count()).select_from(Alignment).where(Alignment.ne_version_id == ne_id, Alignment.en_version_id == en_id)):
        raise IngestionError("these two versions have not been processed together")
    db.execute(update(DocumentVersion).where(DocumentVersion.document_id == ne.document_id).values(is_published=False))
    db.execute(update(DocumentVersion).where(DocumentVersion.id.in_((ne_id, en_id))).values(is_published=True))
    _apply_layout(db, ne, en)
    db.commit()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["register", "run"])
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args()
    with SessionLocal() as db:
        ne, en = sorted(register_manifest(db), key=lambda v: v.language, reverse=True)
        print("registered", ne.id, en.id)
        if args.command == "register":
            return 0
        job = IngestionJob(ne_version_id=ne.id, en_version_id=en.id)
        db.add(job)
        db.commit()
        run_job(db, job)
        for e in job.log:
            print(" ", e["message"])
        print(job.status, job.error)
        if job.status == "succeeded" and args.publish:
            if db.scalar(select(func.count()).select_from(DocumentVersion).where(DocumentVersion.is_published)):
                print("a version is already published; replace it from the admin page")
            else:
                publish(db, ne.id, en.id)
                print("published")
        return 0 if job.status == "succeeded" else 1


if __name__ == "__main__":
    raise SystemExit(main())
