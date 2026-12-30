"""Match Nepali and English provisions and say how far each match can be trusted.

Structure proposes a match (same position in the numbering); three independent checks test it:
  * cross-references: both texts must cite the same articles;
  * meaning: multilingual embedding similarity;
  * siblings: the counterpart must be at least as similar as its neighbours.
Machines never set "verified"; only an administrator can.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..parsers.references import article_references

LOW_SIMILARITY = 0.55
SIBLING_MARGIN = 0.06
MIN_CHARS = 25  # embeddings of very short fragments are not informative


@dataclass
class Unit:
    id: str
    parent: str | None
    title: str
    text: str

    @property
    def content(self) -> str:
        return f"{self.title}. {self.text}".strip(". ") if self.title else self.text


@dataclass
class Match:
    id: str
    status: str
    confidence: float
    reasons: list[str] = field(default_factory=list)


def align(ne: dict[str, Unit], en: dict[str, Unit], embed) -> list[Match]:
    shared = [k for k in ne if k in en]
    usable = [k for k in shared if ne[k].content and en[k].content]
    vn = dict(zip(usable, embed([ne[k].content for k in usable])))
    ve = dict(zip(usable, embed([en[k].content for k in usable])))
    kids: dict[str, dict[str, set[str]]] = {"ne": {}, "en": {}}
    for lang, units in (("ne", ne), ("en", en)):
        for u in units.values():
            kids[lang].setdefault(u.parent or "", set()).add(u.id)

    out: list[Match] = []
    for k in shared:
        reasons = []
        status = "auto_aligned"
        sim = float(vn[k] @ ve[k]) if k in vn else None
        a, b = article_references(ne[k].text, "ne"), article_references(en[k].text, "en")
        if a != b:
            status = "requires_review"
            only = [f"Nepali only: {sorted(a - b)}"] * bool(a - b) + [f"English only: {sorted(b - a)}"] * bool(b - a)
            reasons.append("Cross-references differ (" + "; ".join(only) + ")")
        if kids["ne"].get(k, set()) != kids["en"].get(k, set()):
            status = "requires_review"
            reasons.append("The two texts divide this provision differently")
        if bool(ne[k].content) != bool(en[k].content):
            status = "requires_review"
            reasons.append("Wording is present in only one language at this level")
        long_enough = min(len(ne[k].content), len(en[k].content)) >= MIN_CHARS
        if sim is not None and long_enough:
            if sim < LOW_SIMILARITY:
                status = "requires_review"
                reasons.append(f"Low similarity of meaning ({sim:.2f})")
            sibs = [s for s in kids["en"].get(ne[k].parent or "", ()) if s != k and s in ve]
            if sibs:
                best = max(sibs, key=lambda s: float(vn[k] @ ve[s]))
                if float(vn[k] @ ve[best]) > sim + SIBLING_MARGIN:
                    status = "ambiguous"
                    reasons.append(f"English {best} is closer in meaning than {k}")
        out.append(Match(k, status, round(sim, 3) if sim is not None else 0.0, reasons))
    # when a unit's text belongs to its predecessor, the predecessor's own match is suspect too
    by_id = {m.id: m for m in out}
    for m in list(out):
        for r in m.reasons:
            if m.status == "ambiguous" and (hit := by_id.get(r.split()[1])) and hit.status == "auto_aligned":
                hit.status = "requires_review"
                hit.reasons.append(f"Neighbouring {m.id} may correspond to this English text")
    out += [Match(k, "unmatched", 0.0, ["No English counterpart at this position"]) for k in ne if k not in en]
    out += [Match(k, "unmatched", 0.0, ["No Nepali counterpart at this position"]) for k in en if k not in ne]
    return out
