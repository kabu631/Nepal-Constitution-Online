"""Tokenising and query understanding for Nepali, English and mixed text."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from functools import lru_cache

from ingestion.normalizers.text import normalize_for_search

from ..core.config import ROOT

_TOKEN = re.compile(r"[a-z]+|\d+|[\u0900-\u0963\u0970-\u097f]+")
# postpositions are written joined to the noun; longest first
_SUFFIXES = sorted(["हरूको", "हरूका", "हरूलाई", "हरूले", "हरूमा", "हरूबाट", "हरू", "हरु", "हरुको", "हरुका", "हरुले", "हरुलाई", "को", "का", "की", "ले", "लाई",
                    "मा", "बाट", "सँग", "संग", "देखि", "सम्म", "द्वारा", "सम्बन्धी", "भित्र", "माथि", "प्रति"], key=len, reverse=True)
STOP = set("""the a an of to in and or is are was be by on for with as at from that this which what who how when where does do did can shall may say says
about tell me it its any such nepal's constitution constitutional article articles
र वा को का की ले लाई मा छ छन् हो हुन् हुनेछ हुनेछन् के कुन कसरी कति यो यस त्यो गर्ने गर्न भएको भने पनि तथा अनि बारे बारेमा संविधान संविधानमा संविधानको नेपालको धारा धारामा कस्तो गर्छ""".split())


_NASAL = re.compile("ङ्(?=[क-घ])|ञ्(?=[च-झ])|ण्(?=[ट-ढ])|न्(?=[त-ध])|म्(?=[प-भ])")


def stem(tok: str) -> str:
    if tok.isascii():
        for suf in ("ies", "es", "s", "ing", "ed"):
            if tok.endswith(suf) and len(tok) - len(suf) >= 4:
                return tok[: -len(suf)] + ("y" if suf == "ies" else "")
        return tok
    for _ in range(2):
        for suf in _SUFFIXES:
            if tok.endswith(suf) and len(tok) - len(suf) >= 2:
                tok = tok[: -len(suf)]
                break
        else:
            break
    # everyday typing swaps ि/ी and ु/ू, and writes सङ्ग्रह as संग्रह
    tok = _NASAL.sub("ं", tok)
    return tok.replace("ी", "ि").replace("ू", "ु")


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN.findall(normalize_for_search(text)) if t not in STOP]


@dataclass
class Query:
    original: str
    normalized: str
    language: str  # ne | en | mixed
    kind: str  # provision_lookup | outline | conceptual
    articles: list[int] = field(default_factory=list)
    parts: list[int] = field(default_factory=list)
    schedules: list[int] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)  # references that do not exist
    expansion: str = ""

    @property
    def search_text(self) -> str:
        return f"{self.original} {self.expansion}".strip()


_REF = {
    "articles": re.compile(r"(?:\barticles?|\bart\.?|\bdhara|(?<!उप)धारा|अनुच्छेद)[ -]*(\d{1,4})(?:(?: ?, ?| and | र | or | वा )(\d{1,3})\b(?!\)))?", re.I),
    "parts": re.compile(r"(?:\bpart|\bbhag|भाग)[ -]*(\d{1,3})\b", re.I),
    "schedules": re.compile(r"(?:\bschedule|\bannex|\banusuchi|अनुसूची|अनुसुची)[ -]*(\d{1,3})\b", re.I),
}
_LIMITS = {"articles": 308, "parts": 35, "schedules": 9}
_OUTLINE = re.compile(r"\b(list|all the|what are the)\b|के के|कुन कुन|सबै|सूची", re.I)


def detect_language(text: str) -> str:
    deva = len(re.findall(r"[\u0900-\u097f]+", text))
    latin = len(re.findall(r"[A-Za-z]{2,}", text))
    if not deva:
        return "en"
    if not latin:
        return "ne"
    share = deva / (deva + latin)
    return "ne" if share > 0.9 else "en" if share < 0.1 else "mixed"


@lru_cache
def _aliases() -> list[tuple[re.Pattern, str]]:
    """Romanised Nepali and spelling variants from the glossary, e.g. "maulik hak"."""
    path = ROOT / "data" / "content" / "glossary.tsv"
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    return [(re.compile(rf"(?<![a-z\u0900-\u097f]){re.escape(a.strip().lower())}"), f"{r['term_ne']} {r['term_en']}") for r in rows for a in r["aliases"].split(",")]


def expand(normalized: str) -> str:
    """Extra search terms for aliases found in the query. The user's own wording is always kept."""
    return " ".join(dict.fromkeys(t for rx, t in _aliases() if rx.search(normalized)))


_FILLER = re.compile(r"\b(?:explain(?:ed)?|describe|define|meaning|overview|summary|details?|please|nepal|teach|learn|understand|bhaneko|bhanne|ke|k|ho|bujhau|bujhaunu|barema)\b|नेपाल\S*|बुझाउ\S*|व्याख्या\S*|भनेको|भन्नाले|परिचय")


def topic_words(q: Query) -> str:
    """What a question is about: its words without the asking, with romanised terms written as the glossary has them."""
    rest = q.normalized
    for rx, _ in _aliases():
        rest = rx.sub(" ", rest)
    return _FILLER.sub(" ", f"{rest} {q.expansion.lower()}")


def analyse(text: str, limits: dict[str, int] | None = None) -> Query:
    norm = normalize_for_search(text)
    q = Query(text.strip(), norm, detect_language(text), "conceptual")
    for name, rx in _REF.items():
        for m in rx.finditer(norm):
            for n in (int(g) for g in m.groups() if g):
                if 1 <= n <= (limits or _LIMITS)[name]:
                    getattr(q, name).append(n)
                else:
                    q.invalid.append(f"{name[:-1]} {n}")
    q.expansion = expand(norm)
    if q.articles or q.schedules or q.parts:
        q.kind = "provision_lookup"
    elif _OUTLINE.search(norm):
        q.kind = "outline"
    return q
