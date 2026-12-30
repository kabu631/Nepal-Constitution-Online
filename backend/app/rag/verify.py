"""Check a generated answer against its evidence, sentence by sentence.

A sentence survives only if a supplied passage entails it (natural-language inference) and it names no
article and no figure which that passage lacks. Citation numbers are kept when the cited passage is the
one that supports the sentence, and corrected when another supplied passage is. If any sentence says the
opposite of the evidence, the whole draft is thrown away: the rest was written by a model that misread it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ingestion.normalizers.text import normalize_for_search, to_ascii_digits
from ingestion.parsers.references import article_references

_CITE = re.compile(r"\[([\d०-९]{1,3}(?:\s*[,،;]\s*[\d०-९]{1,3})*)\]")
_JUNK = re.compile(r"\[[^\]]{1,12}\]|\bINSUFFICIENT\b\.?")
_SENTENCE = re.compile(r"(?<=[।?!])\s+|(?<=[a-z\])\"”]\.)\s+(?=[A-Z\"“\[])|(?<=\]\.)\s+|\n+")
# number words that carry legal weight; compared as values so that "twenty-four" matches "24"
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20,
          "thirty": 30, "thirty-five": 35, "twenty-five": 25, "twenty-four": 24, "fifty-nine": 59, "sixty": 60, "sixty-five": 65,
          "एक": 1, "दुई": 2, "तीन": 3, "चार": 4, "पाँच": 5, "छ": 6, "सात": 7, "आठ": 8, "नौ": 9, "दश": 10, "पन्ध्र": 15, "बीस": 20, "चौबीस": 24, "पच्चीस": 25,
          "तीस": 30, "पैंतीस": 35, "उनन्साठी": 59, "साठी": 60, "पैंसठ्ठी": 65, "पचहत्तर": 75,
          "twelve": 12, "eighteen": 18, "twenty-one": 21, "forty": 40, "forty-five": 45, "fifty": 50, "sixty-three": 63,
          "बाह्र": 12, "अठार": 18, "एक्काइस": 21, "चालीस": 40, "पैंतालिस": 45, "पैँतालिस": 45, "पचास": 50, "त्रिसठ्ठी": 63}
# what a number counts: "elected once" for "elected twice", or "one third" for "two thirds", reverses the law
_UNITS = {"time": "times?|पटक|terms?|कार्यकाल", "year": "years?|वर्ष", "month": "months?|महिना|महीना", "day": "days?|दिन", "third": "thirds?|तिहाइ|तिहाई",
          "fourth": "fourths?|quarters?|चौथाइ|चौथाई", "percent": "percent|per cent|प्रतिशत"}
_QUANTITY = re.compile(r"(?<![\w\u0900-\u097f])([a-z]+(?:-[a-z]+)?|\d+|[\u0900-\u097f]+)[\s-]+(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _UNITS.items()) + ")")


@dataclass
class Evidence:
    n: int
    articles: set[int]
    text: str  # both languages, headings included
    premise: str = ""  # the passage in the language of the answer


@dataclass
class Verdict:
    text: str = ""
    cited: list[int] = field(default_factory=list)
    kept: int = 0
    removed: list[dict] = field(default_factory=list)
    contradicted: bool = False
    # how the draft itself did, before correction; used by the evaluation
    draft_sentences: int = 0
    draft_citations_right: int = 0


def _digits(text: str) -> set[int]:
    return {int(n) for n in re.findall(r"\d+", _CITE.sub("", normalize_for_search(text)))}


def _values(text: str) -> set[int]:
    norm = normalize_for_search(text)
    out = _digits(text)
    for w in re.findall(r"[a-z]+(?:[- ][a-z]+)?|[\u0900-\u097f]+", norm):
        for form in (w, w.replace(" ", "-"), *w.split(" ")):
            if form in _WORDS:
                out.add(_WORDS[form])
    if "seventy" in norm and "five" in norm or "दुई सय पचहत्तर" in norm:
        out |= {275}
    for word, v in (("sixty five", 165), ("sixty-five", 165), ("hundred and ten", 110), ("एक सय दश", 110), ("एक सय पैंसठ्ठी", 165)):
        if word in norm:
            out.add(v)
    return out


def quantities(text: str) -> set[tuple[int, str]]:
    """Numbers together with what they count: {(2, "time"), (5, "year")}. Numbers it cannot read are left out."""
    norm = normalize_for_search(_CITE.sub("", text))
    words = {normalize_for_search(k): v for k, v in _WORDS.items()}
    out = {(1, "time")} if re.search(r"\bonce\b", norm) else set()
    if re.search(r"\btwice\b", norm):
        out.add((2, "time"))
    for m in _QUANTITY.finditer(norm):
        value = int(m[1]) if m[1].isdecimal() else words.get(m[1])
        if value is not None:
            out.add((value, m.lastgroup))
    return out


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(text) if s and re.search(r"[A-Za-z\u0900-\u097f]", s)]


def _cited(sentence: str, evidence: list[Evidence]) -> list[int]:
    known = {e.n for e in evidence}
    out = []
    for group in _CITE.findall(sentence):
        for n in map(int, re.findall(r"\d+", to_ascii_digits(group))):
            if n not in known:  # small models sometimes write the article number instead of the passage number
                n = next((e.n for e in evidence if n in e.articles), None)
            if n and n not in out:
                out.append(n)
    return out


def check(answer: str, evidence: list[Evidence], entails, threshold: float = 0.6) -> Verdict:
    known = {a for e in evidence for a in e.articles}
    for e in evidence:
        known |= article_references(e.text, "ne") | article_references(e.text, "en")
    v = Verdict()
    kept: list[str] = []
    for s in split_sentences(answer):
        cites = _cited(s, evidence)
        bare = re.sub(r"\s+([।.,!?])", r"\1", _JUNK.sub("", _CITE.sub("", s))).strip()
        if not re.search(r"[A-Za-z\u0900-\u097f]{2}", bare):
            continue
        v.draft_sentences += 1
        named = article_references(bare, "ne") | article_references(bare, "en")
        if named - known:
            v.removed.append({"sentence": bare, "reason": f"names an article that is not in the evidence: {sorted(named - known)}"})
            continue
        scores = dict(zip([e.n for e in evidence], entails(bare, [e.premise or e.text for e in evidence])))
        support = [n for n, (ent, _) in sorted(scores.items(), key=lambda x: -x[1][0]) if ent >= threshold]
        if not support:
            if any(scores[n][1] >= 0.8 for n in (cites or scores)):
                v.contradicted = True
                reason = "contradicts the cited passage"
            else:
                reason = "not supported by any supplied passage"
            v.removed.append({"sentence": bare, "reason": reason})
            continue
        right = [n for n in cites if n in support]
        v.draft_citations_right += bool(right)
        use = right or support[:1]
        by_n = {e.n: e for e in evidence}
        allowed = set().union(*(_values(by_n[n].text) | by_n[n].articles for n in use))
        # "छ" is both "six" and "is", and "one"/"एक" is mostly an article, so those words prove nothing
        stated = _digits(bare) | _values(re.sub(r"\bone\b|(?<![\u0900-\u097f])(?:एक|छ)(?![\u0900-\u097f])", " ", bare, flags=re.I))
        if extra := stated - allowed - named:
            v.removed.append({"sentence": bare, "reason": f"figure not found in the cited passage: {sorted(extra)}"})
            continue
        if changed := quantities(bare) - set().union(*(quantities(by_n[n].text) for n in use)):
            v.removed.append({"sentence": bare, "reason": f"quantity not found in the cited passage: {sorted(changed)}"})
            continue
        kept.append(bare + " " + "".join(f"[{n}]" for n in use))
        v.cited += [n for n in use if n not in v.cited]
    if v.contradicted:
        return Verdict(removed=v.removed + [{"sentence": k, "reason": "the draft contradicted the evidence elsewhere"} for k in kept], contradicted=True,
                       draft_sentences=v.draft_sentences, draft_citations_right=v.draft_citations_right)
    v.text, v.kept = "\n".join(kept), len(kept)
    return v
