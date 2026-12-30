"""Study aids for exam candidates, derived from the published text without a language model.

Key figures: a number and what it counts ("five years", "two thirds"), kept only where the Nepali and the
English text state the same one, so a figure that the two documents disagree on is never taught.
"""
from __future__ import annotations

import random
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from ingestion.normalizers.text import normalize_for_search, to_ascii_digits, to_nepali_digits

from ..rag.verify import _QUANTITY, _WORDS
from .corpus import Corpus, Entry

LANGS = ("ne", "en")
_FIND = re.compile(_QUANTITY.pattern, re.I)
_BLANK = "______"
UNIT_NAMES = {"year": ("वर्ष", "years"), "month": ("महिना", "months"), "day": ("दिन", "days"), "time": ("पटक", "times"), "third": ("तिहाइ", "thirds"),
              "fourth": ("चौथाइ", "fourths"), "percent": ("प्रतिशत", "percent")}
# the first spelling of each number word is the one used for wrong options
_NAMES: dict[str, dict[int, str]] = {"ne": {}, "en": {}}
for _w, _v in _WORDS.items():
    _NAMES["en" if _w[0].isascii() else "ne"].setdefault(_v, _w)


@dataclass
class Fact:
    provision_id: str
    article: int | None
    schedule: int | None
    part: int | None
    value: int
    unit: str
    sentence: dict[str, str]
    figure: dict[str, str]  # the words as printed, such as "पाँच वर्ष"
    number: dict[str, str]  # only the number word

    @property
    def key(self) -> str:
        return f"n:{self.provision_id}:{self.value}{self.unit}"


def _sentences(text: str, lang: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=।)\s*|\n+" if lang == "ne" else r"(?<=[.;])\s+(?=[A-Z(])|\n+", text) if s.strip()]


def _figures(text: str, lang: str) -> dict[tuple[int, str], list[tuple[str, str, str]]]:
    out = defaultdict(list)
    for s in _sentences(text, lang):
        for m in _FIND.finditer(s):
            word = m[1].lower()
            value = int(to_ascii_digits(word)) if word.isdecimal() else _WORDS.get(word)
            if value:
                out[value, m.lastgroup].append((s, m[0], m[1]))
    return out


def facts(corpus: Corpus) -> list[Fact]:
    if getattr(corpus, "_facts", None) is not None:
        return corpus._facts
    out = []
    for e in corpus.entries.values():
        if e.alignment is None or e.alignment.status not in ("auto_aligned", "verified") or (en := corpus.english_for(e)) is None:
            continue
        if "ne" not in e.texts or "en" not in en.texts:
            continue
        ne_f, en_f = _figures(e.texts["ne"].text, "ne"), _figures(en.texts["en"].text, "en")
        for k in ne_f:
            if len(ne_f[k]) == 1 and len(en_f.get(k, [])) == 1:
                (sn, fn, wn), (se, fe, we) = ne_f[k][0], en_f[k][0]
                root = corpus.root(e.id)
                out.append(Fact(e.id, root.article, root.schedule, root.part, *k, {"ne": sn, "en": se}, {"ne": fn, "en": fe}, {"ne": wn, "en": we}))
    corpus._facts = out
    return out


def _phrase(value: int, unit: str, lang: str) -> str:
    ne, en = UNIT_NAMES[unit]
    if lang == "ne":
        return f"{_NAMES['ne'][value]} {ne}"
    one = en if unit == "percent" else en[:-1]
    return f"{_NAMES['en'][value]}{'-' if unit in ('third', 'fourth') else ' '}{one if value == 1 else en}"


def _options(rng: random.Random, right: int, pool: list[int], n: int = 3) -> list[int]:
    near = sorted({v for v in pool if v != right}, key=lambda v: (abs(v - right), v))[:6]
    opts = [right, *rng.sample(near, n)]
    rng.shuffle(opts)
    return opts


def questions(corpus: Corpus) -> list[dict]:
    """Questions whose answer is printed in the Constitution: numbers, headings, Parts and Schedules."""
    out: list[dict] = []

    def add(key, kind, e: Entry, part, q_ne, q_en, o_ne, o_en, answer):
        if len(set(o_ne)) == len(o_ne) and len(set(o_en)) == len(o_en):
            out.append(dict(key=key, kind=kind, article_number=corpus.root(e.id).article, part_number=part, provision_id=e.id, question_ne=q_ne, question_en=q_en,
                            options_ne=o_ne, options_en=o_en, answer_index=answer))

    pools = {"year": (1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 18, 20, 21, 25, 30, 35, 40, 45, 60, 63, 65), "month": (1, 2, 3, 4, 6, 9),
             "day": (7, 15, 20, 30, 35, 45, 60), "time": (1, 2, 3, 4), "percent": (20, 25, 30, 40, 50, 60)}
    fractions = [(1, "third"), (2, "third"), (1, "fourth"), (3, "fourth")]
    for f in facts(corpus):
        right = (f.value, f.unit)
        if f.article is None or any(f.value not in _NAMES[g] for g in LANGS) or (f.unit in ("third", "fourth") and right not in fractions):
            continue
        if f.unit == "time" and any(_bare(f.figure[g]) != _bare(_phrase(*right, g)) for g in LANGS):
            continue  # "two terms" is not the same as "two times"
        rng = random.Random(f.key)
        if f.unit in ("third", "fourth"):
            opts = rng.sample(fractions, 4)
        else:
            opts = [(v, f.unit) for v in _options(rng, f.value, list(pools[f.unit]))]
        e, root = corpus.entries[f.provision_id], corpus.root(f.provision_id)
        text = {}
        for g in LANGS:
            text[g] = re.sub(r"[,;:–-]+$", "", f.sentence[g].replace(f.figure[g], _BLANK, 1)).strip()
            up = corpus.entries.get(e.parent) if e.parent else None
            lead = up.texts[g].text if up and g in up.texts else ""
            if e.kind != "sub_article" and lead and len(lead) < 220:  # a lettered clause means little without its opening words
                text[g] = f"{lead} {text[g]}"
        if any(len(t) > 480 for t in text.values()):
            continue
        add(f.key, "figures", e, f.part, f"{root.title('ne')}: “{text['ne']}” खाली ठाउँमा के हुन्छ?", f"{root.title('en')}: “{text['en']}” What belongs in the blank?",
            [_phrase(*o, "ne") for o in opts], [_phrase(*o, "en") for o in opts], opts.index(right))

    arts = corpus.articles
    for a in arts:
        rng = random.Random(f"s{a.article}")
        near = [b for b in arts if b is not a and abs(b.article - a.article) < 25 and b.title("ne") != a.title("ne") and b.title("en") != a.title("en")]
        for key, kind, q, texts in (
            (f"t:{a.article}", "article_title", (f"“{a.title('ne')}” कुन धारामा छ?", f"Which article is titled “{a.title('en')}”?"),
             lambda o: (f"धारा {to_nepali_digits(o.article)}", f"Article {o.article}")),
            (f"s:{a.article}", "article_subject", (f"धारा {to_nepali_digits(a.article)} कुन विषयमा छ?", f"What is Article {a.article} about?"), lambda o: (o.title("ne"), o.title("en")))):
            opts = [a, *rng.sample(near, 3)]
            rng.shuffle(opts)
            add(key, kind, a, a.part, *q, [texts(o)[0] for o in opts], [texts(o)[1] for o in opts], opts.index(a))
    for p in corpus.parts.values():
        opts = _options(random.Random(f"p{p.number}"), p.number, list(corpus.parts))
        first = next(a for a in arts if a.part == p.number)
        add(f"p:{p.number}", "part", first, p.number, f"“{p.title_ne}” संविधानको कुन भागमा छ?", f"Which Part of the Constitution is “{p.title_en}”?",
            [f"भाग {to_nepali_digits(n)}" for n in opts], [f"Part {n}" for n in opts], opts.index(p.number))
    return out


def _bare(text: str) -> str:
    out = re.sub(r"[\s,;:–-]+", "", normalize_for_search(text))
    for a, b in (("महीना", "महिना"), ("पैँ", "पैं"), ("तिहाई", "तिहाइ"), ("चौथाई", "चौथाइ")):  # spellings the document itself mixes
        out = out.replace(a, b)
    return out


def audit(corpus: Corpus, q: dict) -> str | None:
    """Check a finished question against the published text, separately from the code that wrote it. Returns what is wrong, if anything."""
    right = {g: q[f"options_{g}"][q["answer_index"]] for g in LANGS}
    e = corpus.entries[q["provision_id"]]
    for g in LANGS:
        if len(set(q[f"options_{g}"])) != 4:
            return "options repeat"
        asked = q[f"question_{g}"]
        if q["kind"] == "figures":
            src = e if g == "ne" else corpus.english_for(e)
            up = corpus.entries.get(src.parent)
            official = _bare((up.texts[g].text if up and g in up.texts else "") + " " + src.texts[g].text)
            quoted = asked[asked.index(": “") + 3: asked.rindex("”")]
            restored = [_bare(quoted.replace(_BLANK, o)) in official for o in q[f"options_{g}"]]
            if quoted.count(_BLANK) != 1 or [i for i, ok in enumerate(restored) if ok] != [q["answer_index"]]:
                return f"the {g} answer does not restore the published sentence"
        elif q["kind"] in ("article_title", "article_subject"):
            number = int(to_ascii_digits(re.search(r"[\d०-९]+", right[g] if q["kind"] == "article_title" else asked)[0]))
            title = re.search("“(.+)”", asked, re.S)[1] if q["kind"] == "article_title" else right[g]
            if [a.article for a in corpus.articles if a.title(g) == title].count(number) != 1:
                return f"the {g} title and number do not belong together"
            if q["kind"] == "article_title":
                others = {int(to_ascii_digits(re.search(r"[\d०-९]+", o)[0])) for o in q[f"options_{g}"]} - {number}
                if any(corpus.entries[f"a{n}"].title(g) == title for n in others):
                    return "two options carry the same title"
        elif q["kind"] == "part":
            number = int(to_ascii_digits(re.search(r"[\d०-९]+", right[g])[0]))
            title = re.search("“(.+)”", asked, re.S)[1]
            if [p.number for p in corpus.parts.values() if getattr(p, f"title_{g}") == title] != [number]:
                return f"the {g} Part title is not unique"
    return None


# days until a question comes back after 1, 2, 3... correct answers in a row
INTERVALS = (1, 3, 7, 21, 60)


@dataclass
class Memory:
    streak: int
    last: datetime
    missed: bool  # the latest answer was wrong

    def due(self, now: datetime) -> bool:
        return self.missed or now >= self.last + timedelta(days=INTERVALS[min(self.streak, len(INTERVALS)) - 1])


def remember(attempts) -> dict[int, Memory]:
    """(question_id, correct, created_at) rows, oldest first, to what the reader knows about each question."""
    out: dict[int, Memory] = {}
    for qid, ok, at in attempts:
        old = out.get(qid)
        # answering the same card twice within the hour is not a second day's recall
        again = old and not old.missed and (at - old.last) < timedelta(hours=1)
        out[qid] = Memory((old.streak if again else (old.streak if old else 0) + 1) if ok else 0, at, not ok)
    return out


_KIND_WEIGHT = {"knowledge": 4.0, "figures": 3.0, "article_subject": 1.0, "article_title": 1.0, "part": 1.5}


def choose(rows, memory: dict[int, Memory], count: int, now: datetime, rng=random) -> list[tuple[object, str]]:
    """Missed and due questions first (up to two thirds of the set), then new ones, leaning to weak Parts and never two on one article."""
    tries, wrong = defaultdict(int), defaultdict(int)
    for r in rows:
        if m := memory.get(r.id):
            tries[r.part_number] += 1
            wrong[r.part_number] += m.missed
    due = sorted((r for r in rows if r.id in memory and memory[r.id].due(now)), key=lambda r: (not memory[r.id].missed, memory[r.id].last))
    picked: list[tuple[object, str]] = [(r, "missed" if memory[r.id].missed else "review") for r in due[: max(1, count * 2 // 3)]]
    used = {(r.article_number, r.part_number) for r, _ in picked}

    def weight(r) -> float:
        weak = wrong[r.part_number] / tries[r.part_number] if tries[r.part_number] else 0.0
        return _KIND_WEIGHT.get(r.kind, 1.0) * (1 + 2 * weak)

    fresh = sorted((r for r in rows if r.id not in memory), key=lambda r: rng.random() ** (1 / weight(r)), reverse=True)
    for r in fresh:
        if len(picked) >= count:
            break
        if (r.article_number, r.part_number) not in used:
            used.add((r.article_number, r.part_number))
            picked.append((r, "weak" if tries[r.part_number] and wrong[r.part_number] / tries[r.part_number] >= 0.4 else "new"))
    have = {r.id for r, _ in picked}
    for r in [*due, *fresh, *sorted((r for r in rows if r.id in memory), key=lambda r: memory[r.id].last)]:
        if len(picked) >= count:
            break
        if r.id not in have:
            have.add(r.id)
            picked.append((r, "new" if r.id not in memory else "missed" if memory[r.id].missed else "review"))
    rng.shuffle(picked)
    return picked


_ASKS = re.compile(r"[?？]|\b(what|which|who|when|how|why|can|does|is|are|kati|kun|ke|kasle)\b|(^|\s)(के|कति|कुन|कसले|कसरी|कहिले|किन|को)(\s|$)", re.I)


def suggest(corpus: Corpus, glossary: list[dict], q: str, limit: int = 8) -> list[dict]:
    """What a reader is probably typing: numbers, headings and glossary terms, in either script. No model, so it keeps up with typing."""
    text = normalize_for_search(q).strip()
    out: list[tuple[float, dict]] = []

    def add(score, kind, label_ne, label_en, title_ne, title_en, href):
        out.append((score, {"kind": kind, "label": {"ne": label_ne, "en": label_en}, "title": {"ne": title_ne, "en": title_en}, "href": href}))

    def article(e: Entry, score):
        add(score, "article", f"धारा {to_nepali_digits(e.article)}", f"Article {e.article}", e.title("ne"), e.title("en"), f"/read/{e.id}")

    def match(*names) -> float:
        best = 0.0
        for n in names:
            n = normalize_for_search(n)
            if n.startswith(text):
                best = max(best, 3 + len(text) / max(1, len(n)))
            elif words and all(any(w.startswith(x) for w in n.split()) for x in words):
                best = max(best, 2 + len(text) / max(1, len(n)))
            elif len(text) > 3 and text in n:
                best = max(best, 1)
        return best

    words = text.split()
    number = re.search(r"\d{1,3}", to_ascii_digits(text))
    if number:
        n, rest = int(number[0]), re.sub(r"[\d०-९]+", "", text).strip()
        is_part, is_schedule = bool(re.match(r"(part|bhag|भाग)", rest)), bool(re.match(r"(sched|anus|अनुस)", rest))
        if f"a{n}" in corpus.entries and not is_part and not is_schedule:
            article(corpus.entries[f"a{n}"], 9)
        if n in corpus.parts and (is_part or not rest):
            p = corpus.parts[n]
            add(9 if is_part else 5, "part", f"भाग {to_nepali_digits(n)}", f"Part {n}", p.title_ne, p.title_en, f"/constitution#part-{n}")
        if f"s{n}" in corpus.entries and (is_schedule or not rest):
            s = corpus.entries[f"s{n}"]
            add(9 if is_schedule else 4, "schedule", f"अनुसूची {to_nepali_digits(n)}", f"Schedule {n}", s.title("ne"), s.title("en"), f"/read/s{n}")
    if len(text) >= 2:
        for e in corpus.articles:
            if s := match(e.title("ne"), e.title("en")):
                article(e, s)
        for p in corpus.parts.values():
            if s := match(p.title_ne, p.title_en):
                add(s + 0.5, "part", f"भाग {to_nepali_digits(p.number)}", f"Part {p.number}", p.title_ne, p.title_en, f"/constitution#part-{p.number}")
        for g in glossary:
            if s := match(g["term_ne"], g["term_en"], *filter(None, re.split(r"[,;|]", g.get("aliases") or ""))):
                add(s + 0.6, "term", "शब्द", "Term", g["term_ne"], g["term_en"], f"/search?q={g['term_ne']}")
    found, seen = [], set()
    for _, x in sorted(out, key=lambda x: -x[0]):
        if x["href"] not in seen:
            seen.add(x["href"])
            found.append(x)
    return found[:limit]


def is_question(q: str) -> bool:
    return len(q.split()) >= 3 and bool(_ASKS.search(q))
