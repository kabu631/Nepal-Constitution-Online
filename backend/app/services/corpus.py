"""Read-only, in-memory view of the published Constitution.

The published text changes only when an administrator publishes a version, so it is loaded once and
shared by the reader, search and RAG code instead of querying 4,000 rows per request.
"""
from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ingestion.chunking.provisions import TextNode, Unit, split

from ..models import Alignment, DocumentVersion, Part, Provision, ProvisionText
from . import editorial


@dataclass
class Entry:
    id: str
    kind: str
    parent: str | None
    part: int | None
    article: int | None
    schedule: int | None
    texts: dict[str, ProvisionText] = field(default_factory=dict)
    alignment: Alignment | None = None
    children: list["Entry"] = field(default_factory=list)

    def title(self, lang: str) -> str:
        t = self.texts.get(lang) or next(iter(self.texts.values()))
        return t.title


@dataclass
class Corpus:
    versions: dict[str, DocumentVersion]
    parts: dict[int, Part]
    entries: dict[str, Entry]
    units: list[Unit]
    fingerprint: str

    @property
    def articles(self) -> list[Entry]:
        return [e for e in self.entries.values() if e.kind == "article"]

    @property
    def schedules(self) -> list[Entry]:
        return [e for e in self.entries.values() if e.kind == "schedule"]

    def root(self, pid: str) -> Entry | None:
        return self.entries.get(pid.split(".")[0])

    def english_for(self, e: Entry) -> Entry | None:
        """The English counterpart, honouring administrator corrections."""
        target = e.alignment.en_provision_id if e.alignment else e.id
        return self.entries.get(target) if target else None


def _node(e: Entry) -> TextNode:
    return TextNode(e.id, {g: t.marker for g, t in e.texts.items()}, {g: t.text for g, t in e.texts.items()}, [_node(c) for c in e.children])


def _build_units(entries: dict[str, Entry], parts: dict[int, Part]) -> list[Unit]:
    units: list[Unit] = []
    for e in entries.values():
        if e.parent is not None:
            continue
        made = split(_node(e))
        for u in made:
            u.article, u.schedule, u.part = e.article, e.schedule, e.part
            for g in ("ne", "en"):
                title = e.texts[g].title if g in e.texts else ""
                if e.article:
                    p = parts[e.part]
                    head = (f"भाग {p.number} {p.title_ne} > धारा {e.article} {title}" if g == "ne"
                            else f"Part {p.number} {p.title_en} > Article {e.article} {title}")
                elif e.schedule:
                    head = f"अनुसूची {e.schedule} {title}" if g == "ne" else f"Schedule {e.schedule} {title}"
                else:
                    head = "नेपालको संविधान > प्रस्तावना" if g == "ne" else "Constitution of Nepal > Preamble"
                u.context[g] = head
        units += made
    for p in parts.values():  # headings only, so that "which rights are there?" can be answered
        arts = [e for e in entries.values() if e.kind == "article" and e.part == p.number]
        units.append(Unit(
            f"part{p.number}", f"part{p.number}", [a.id for a in arts],
            {"ne": "\n".join(f"धारा {a.article}: {a.title('ne')}" for a in arts), "en": "\n".join(f"Article {a.article}: {a.title('en')}" for a in arts)},
            {"ne": f"भाग {p.number} {p.title_ne} मा रहेका धाराहरू", "en": f"Articles in Part {p.number} {p.title_en}"}, part=p.number, kind="outline"))
    return units


def load(db: Session) -> Corpus:
    versions = {v.language: v for v in db.scalars(select(DocumentVersion).where(DocumentVersion.is_published))}
    if set(versions) != {"ne", "en"}:
        raise LookupError("No published Constitution yet. Run: python -m ingestion.pipelines.ingest run --publish")
    parts = {p.number: p for p in db.scalars(select(Part).order_by(Part.number))}
    ids = {v.id for v in versions.values()}
    entries: dict[str, Entry] = {}
    texts: dict[str, dict[str, ProvisionText]] = {}
    for t in db.scalars(select(ProvisionText).where(ProvisionText.version_id.in_(ids))):
        texts.setdefault(t.provision_id, {})[t.language] = t
    aligns = {a.provision_id: a for a in db.scalars(
        select(Alignment).where(Alignment.ne_version_id == versions["ne"].id, Alignment.en_version_id == versions["en"].id))}
    for p in db.scalars(select(Provision).order_by(Provision.position)):
        if p.id in texts:
            entries[p.id] = Entry(p.id, p.kind, p.parent_id, p.part_number, p.article_number, p.schedule_number, texts[p.id], aligns.get(p.id))
    db.expunge_all()  # from here on nothing can be written back to the database
    editorial.apply(entries)
    for e in entries.values():
        if e.parent in entries:
            entries[e.parent].children.append(e)
    units = _build_units(entries, parts)
    digest = hashlib.sha256("".join(u.id + u.text["ne"] + u.text["en"] + u.context["ne"] for u in units).encode()).hexdigest()[:12]
    return Corpus(versions, parts, entries, units, digest)


_lock = threading.Lock()
_corpus: Corpus | None = None


def get_corpus() -> Corpus:
    global _corpus
    with _lock:
        if _corpus is None:
            from ..core.db import SessionLocal

            with SessionLocal() as db:
                _corpus = load(db)
        return _corpus


def reset_corpus() -> None:
    global _corpus
    with _lock:
        _corpus = None
