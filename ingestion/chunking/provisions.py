"""Build retrieval units that follow the legal structure rather than a fixed window.

A short article is one unit. A longer one is split by sub-article, and a long sub-article by groups of
clauses that keep their lead-in. A unit covers the same provisions in both languages, so results from
either language fuse on one id and every citation resolves to a real provision.
"""
from __future__ import annotations

from dataclasses import dataclass, field

MAX_CHARS = 1100
LANGS = ("ne", "en")


@dataclass
class TextNode:
    id: str
    marker: dict[str, str]
    text: dict[str, str]
    children: list["TextNode"] = field(default_factory=list)

    def own(self, lang: str) -> str:
        return f"{self.marker.get(lang, '')} {self.text.get(lang, '')}".strip()

    def flat(self, lang: str) -> str:
        return "\n".join(x for x in [self.own(lang)] + [c.flat(lang) for c in self.children] if x)

    def ids(self) -> list[str]:
        return [self.id] + [i for c in self.children for i in c.ids()]

    def size(self) -> int:
        return max(len(self.flat(lang)) for lang in LANGS)


@dataclass
class Unit:
    id: str
    provision_id: str  # smallest provision that contains the whole passage
    covers: list[str]
    text: dict[str, str]
    context: dict[str, str] = field(default_factory=dict)  # heading path, e.g. Part > Article title
    article: int | None = None
    schedule: int | None = None
    part: int | None = None
    kind: str = "provision"  # or "outline": a list of article headings in a Part


def _compose(lead: dict[str, str], nodes: list[TextNode]) -> dict[str, str]:
    return {g: "\n".join(x for x in [lead.get(g, "")] + [n.flat(g) for n in nodes] if x) for g in LANGS}


def split(node: TextNode, limit: int = MAX_CHARS, lead: dict[str, str] | None = None) -> list[Unit]:
    lead = lead or {}
    if node.size() <= limit or not node.children:
        return [Unit(node.id, node.id, node.ids(), _compose(lead, [node]))]
    top = "." not in node.id and node.id.startswith("a")
    own = {g: node.own(g) for g in LANGS}
    out: list[Unit] = []
    group: list[TextNode] = []
    if top and any(own.values()):
        out.append(Unit(node.id + "#lead", node.id, [node.id], own))
    inner = lead if top else {g: "\n".join(x for x in (lead.get(g, ""), own[g]) if x) for g in LANGS}

    def flush():
        if group:
            single = len(group) == 1
            uid = group[0].id if single else f"{group[0].id}~{group[-1].id.rsplit('.', 1)[-1]}"
            out.append(Unit(uid, group[0].id if single else node.id, [i for n in group for i in n.ids()], _compose(inner, group)))
            group.clear()

    for c in node.children:
        if c.size() > limit:
            flush()
            out += split(c, limit, inner)
            continue
        # sub-articles state separate rules, so each stands alone; clauses are grouped
        if top or sum(n.size() for n in group) + c.size() > limit:
            flush()
        group.append(c)
    flush()
    return out
