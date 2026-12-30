"""Turn positioned lines into the constitutional hierarchy.

Both languages go through one parser driven by a small per-language grammar. Numbering is checked
as it is read: a marker is accepted only where it continues, or starts, a sequence. Anything else is
kept in the text and reported, never dropped.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..extractors.pdf import AMENDMENT_MARK, Line
from ..normalizers.text import to_ascii_digits

NE_LETTERS = "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह"
LATIN = "abcdefghijklmnopqrstuvwxyz"


@dataclass
class Grammar:
    lang: str
    part: re.Pattern
    schedule: re.Pattern
    article: re.Pattern
    title_end: re.Pattern
    numeric: re.Pattern
    letter: re.Pattern
    proviso: re.Pattern
    explanation: re.Pattern
    letters: str
    article_max_x: float = 100


NE = Grammar(
    "ne",
    re.compile(r"^भाग ?[–-] ?([०-९]+)$"),
    re.compile(r"^अनुसूची ?[–-] ?([०-९]+)$"),
    re.compile(r"^([०-९]+) ?\.? ?"),
    re.compile(r"ः(?=\s|\(|–|-|$)|(?= ?\(१\))"),
    re.compile(r"^\(([०-९]+)\) ?"),
    re.compile(rf"^\(([{NE_LETTERS}])\) ?"),
    re.compile(r"^तर[ ,]"),
    re.compile(r"^स्पष्टीकरण ?[ः:]"),
    NE_LETTERS,
)
EN = Grammar(
    "en",
    re.compile(r"^Part ?- ?(\d+)$"),
    re.compile(r"^Schedule ?- ?(\d+)$"),
    re.compile(r"^(\d+) ?\.? ?"),
    re.compile(r":(?=\s|\(|-|$)|(?= ?\(1\))"),
    re.compile(r"^\(?(\d+)\) ?"),
    re.compile(r"^\(([a-z])\) ?"),
    re.compile(r"^Provided (?:that|this|further|however)", re.I),
    re.compile(r"^Explanation ?:", re.I),
    LATIN,
)
GRAMMARS = {"ne": NE, "en": EN}


# A line that starts "(2) ..." right after one of these is a wrapped cross-reference, not a new unit.
_REFERENCE_TAIL = re.compile(r"(\b(?:sub-)?clauses?|\bArticles? ?\d*|उपधारा|खण्ड|धारा ?[०-९]*|भाग|\bin|\bof)$", re.I)


@dataclass
class Node:
    kind: str  # article | sub_article | clause | proviso | explanation | paragraph | item
    path: str
    marker: str = ""
    text: str = ""
    page: int = 0
    page_end: int = 0
    amended: bool = False
    children: list["Node"] = field(default_factory=list)
    counters: dict[str, int] = field(default_factory=dict)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


@dataclass
class Article:
    number: int
    title: str
    part: int
    page: int
    body: Node
    amended: bool = False


@dataclass
class Schedule:
    number: int
    title: str
    relates_to: str
    page: int
    body: Node
    amended: bool = False


@dataclass
class ParsedConstitution:
    lang: str
    preamble: Node
    parts: list[dict]
    articles: list[Article]
    schedules: list[Schedule]
    footnotes: list[dict]
    warnings: list[str]


def _join(a: str, b: str) -> str:
    if not a:
        return b
    return a + b if re.search(r"[A-Za-z]-$", a) and re.match(r"[a-z]", b) else f"{a} {b}"


class _Body:
    """Builds the nested sub-article/clause tree of one article."""

    def __init__(self, root: Node, g: Grammar, warnings: list[str], label: str):
        self.root, self.g, self.warnings, self.label = root, g, warnings, label
        self.stack = [root]

    def add_line(self, text: str, page: int, amended: bool = False):
        pending = amended
        wrapped = bool(_REFERENCE_TAIL.search(self.stack[-1].text))
        while not wrapped:
            marker = self._marker(text)
            if marker is None:
                break
            kind, ordinal, raw, rest = marker
            if not self._open(kind, ordinal, raw, page, pending):
                self.warnings.append(f"{self.label} p{page}: marker {raw} is out of sequence; kept as text")
                break
            pending, text = False, rest
            if not re.match(r"^\(", rest):
                break
        if self.g.proviso.match(text) and not (self.stack[-1].kind == "proviso" and not self.stack[-1].text):
            self._open_block("proviso", page)
        elif self.g.explanation.match(text):
            self._open_block("explanation", page)
        node = self.stack[-1]
        node.text = _join(node.text, text.strip())
        node.page_end = page
        node.page = node.page or page

    def _marker(self, text):
        if m := self.g.numeric.match(text):
            return "num", int(to_ascii_digits(m[1])), m[0].strip(), text[m.end():]
        if m := self.g.letter.match(text):
            return "let", self.g.letters.index(m[1]) + 1, m[0].strip(), text[m.end():]
        return None

    def _open(self, kind, ordinal, raw, page, amended) -> bool:
        parent = next((n for n in reversed(self.stack) if n.counters.get(kind, 0) and n.counters[kind] + 1 == ordinal), None)
        if parent is None:
            if ordinal != 1:
                return False
            parent = self.stack[-1]
        del self.stack[self.stack.index(parent) + 1:]
        parent.counters[kind] = ordinal
        step = str(ordinal) if kind == "num" else (LATIN[ordinal - 1] if ordinal <= 26 else f"z{ordinal - 26}")
        depth = sum(n.kind in ("sub_article", "clause", "sub_clause") for n in self.stack)
        name = "sub_article" if kind == "num" and depth == 0 else ("clause" if kind == "let" else "sub_clause")
        self._push(parent, Node(name, f"{parent.path}.{step}", raw, page=page, page_end=page, amended=amended))
        return True

    def _open_block(self, kind, page):
        # a proviso qualifies the enclosing sub-article, not the last clause in its list
        while self.stack[-1].kind in ("clause", "sub_clause", "proviso", "explanation"):
            self.stack.pop()
        parent = self.stack[-1]
        n = parent.counters[kind] = parent.counters.get(kind, 0) + 1
        self._push(parent, Node(kind, f"{parent.path}.{'pv' if kind == 'proviso' else 'ex'}{n}", page=page, page_end=page))

    def _push(self, parent, node):
        parent.children.append(node)
        self.stack.append(node)


def _columns(lines: list[Line], header_re: re.Pattern) -> list[dict]:
    """Province/district tables: read each column top to bottom instead of across rows."""
    numbered = re.compile(r"^[\d०-९]+ ?\.")
    blocks: list[dict] = []
    for ln in lines:
        if ln.cells and all(header_re.match(t) for _, t in ln.cells):
            blocks.append({"heads": [t for _, t in ln.cells], "page": ln.page, "cells": []})
        elif blocks:
            for x, t in ln.cells:
                # neighbouring columns can sit close enough to read as one cell: "1. A 1. B"
                parts = re.split(r"\s+(?=[\d०-९]+ ?\.)", t)
                blocks[-1]["cells"].append((x, parts))
    out = []
    for b in blocks:
        # each column's items share a left edge; the most frequent edges are the columns
        edges: list[list[float]] = []
        for x in sorted(x for x, parts in b["cells"] if numbered.match(parts[0])):
            if edges and x - edges[-1][0] < 30:
                edges[-1].append(x)
            else:
                edges.append([x])
        lefts = sorted(e[0] for e in sorted(edges, key=len, reverse=True)[: len(b["heads"])])
        cols = [{"head": h, "page": b["page"], "items": []} for h in b["heads"]]
        for x, parts in b["cells"]:
            first = min(range(len(lefts)), key=lambda k: abs(lefts[k] - x))
            for off, t in enumerate(parts):
                items = cols[min(first + off, len(cols) - 1)]["items"]
                if numbered.match(t) or not items:
                    items.append(t)
                else:
                    items[-1] += " " + t
        out += cols
    return out


def parse(lines: list[Line], lang: str) -> ParsedConstitution:
    g = GRAMMARS[lang]
    warnings: list[str] = []
    footnotes: list[dict] = []
    parts, articles, schedules = [], [], []
    preamble = Node("paragraph", "preamble")
    state, body, part = "front", None, None
    amended_next = False
    sched_lines: dict[int, list[Line]] = {}

    i = 0
    while i < len(lines):
        ln = lines[i]
        text = ln.text
        i += 1
        if ln.y > 740 and text.startswith(AMENDMENT_MARK):  # amendment footnote
            footnotes.append({"page": ln.page, "text": text.lstrip(AMENDMENT_MARK + " ")})
            continue
        if text == AMENDMENT_MARK:  # raised mark printed just above the amended line
            amended_next = True
            continue
        if AMENDMENT_MARK in text:
            text = text.replace(AMENDMENT_MARK, "")
            amended_next = True
        if m := g.schedule.match(text):
            if ln.bold_prefix or ln.x0 > 200:
                n = int(to_ascii_digits(m[1]))
                schedules.append(Schedule(n, "", "", ln.page, Node("schedule", f"s{n}", page=ln.page), amended_next))
                sched_lines[n], state, amended_next = [], "schedule", False
                continue
        if state == "schedule":
            sched_lines[schedules[-1].number].append(ln)
            continue
        if (m := g.part.match(text)) and ln.x0 > 200:
            part = {"number": int(to_ascii_digits(m[1])), "title": "", "page": ln.page}
            parts.append(part)
            state = "part_title"
            continue
        expected = len(articles) + 1
        m = g.article.match(text)
        if m and ln.x0 < g.article_max_x and int(to_ascii_digits(m[1])) == expected and part:
            head = text[m.end():]
            while not g.title_end.search(head) and i < len(lines) and len(head) < 400:
                head = _join(head, lines[i].text)  # titles may wrap
                i += 1
            t = g.title_end.search(head)
            title, rest = head[: t.start()].strip(), head[t.end():].strip(" -–") if t else ""
            root = Node("article", f"a{expected}", page=ln.page, page_end=ln.page, amended=amended_next)
            articles.append(Article(expected, title, part["number"], ln.page, root, amended_next))
            body = _Body(root, g, warnings, f"{lang} article {expected}")
            state = "article"
            if rest:
                body.add_line(rest, ln.page)
            amended_next = False
            continue
        if state == "part_title":
            part["title"] = _join(part["title"], text)
            continue
        if state == "front":
            if re.match(r"^(प्रस्तावना|Preamble ?:?)", text):
                state, preamble.page = "preamble", ln.page
            continue
        if state == "preamble":
            starts = not preamble.children or preamble.children[-1].text.endswith(";")
            if starts:
                k = len(preamble.children) + 1
                preamble.children.append(Node("paragraph", f"preamble.{k}", page=ln.page, page_end=ln.page))
            preamble.children[-1].text = _join(preamble.children[-1].text, text)
            preamble.children[-1].page_end = ln.page
            continue
        body.add_line(text, ln.page, amended_next)
        amended_next = False

    for s in schedules:
        _parse_schedule(s, sched_lines[s.number], g)
    if [a.number for a in articles] != list(range(1, len(articles) + 1)):
        warnings.append("article numbering is not contiguous")
    return ParsedConstitution(lang, preamble, parts, articles, schedules, footnotes, warnings)


def _parse_schedule(s: Schedule, lines: list[Line], g: Grammar) -> None:
    lines = list(lines)
    rel = ""
    while lines and (not rel or rel.count("(") > rel.count(")")):
        rel = _join(rel, lines.pop(0).text)
    s.relates_to = rel
    s.title = lines.pop(0).text if lines else ""
    header = re.compile(r"^(प्रदेश नं|Province No)")
    if any(ln.cells and header.match(ln.cells[0][1]) for ln in lines):
        for k, col in enumerate(_columns(lines, header), 1):
            parent = Node("group", f"s{s.number}.{k}", "", col["head"], col["page"], col["page"])
            for j, item in enumerate(col["items"], 1):
                m = re.match(r"^([\d०-९]+ ?\.) ?", item)
                parent.children.append(Node("item", f"{parent.path}.{j}", m[1] if m else "", item[m.end():] if m else item, col["page"], col["page"]))
            s.body.children.append(parent)
        return
    item_re = re.compile(r"^((?:[\d०-९]+ ?\.)|\([^()\s]{1,3}\)) ?")
    top_kind = None
    current_top = None
    for ln in lines:
        if ln.text == AMENDMENT_MARK or re.match(r"^(क्र\. ?सं|S\. ?N)", ln.text):
            continue
        m = item_re.match(ln.text)
        if m:
            kind = "dot" if m[1].endswith(".") else ("num" if to_ascii_digits(m[1][1:-1]).isdigit() else "let")
            top_kind = top_kind or kind
            if kind == top_kind or current_top is None:
                parent = s.body
            else:
                parent = current_top
            k = len(parent.children) + 1
            node = Node("item", f"{parent.path}.{k}", m[1], ln.text[m.end():], ln.page, ln.page)
            parent.children.append(node)
            if parent is s.body:
                current_top = node
            last = node
        elif s.number == 2 or not s.body.children or g.explanation.match(ln.text) or ln.bold_prefix == ln.text:
            last = Node("paragraph", f"{s.body.path}.{len(s.body.children) + 1}", "", ln.text, ln.page, ln.page)
            s.body.children.append(last)
        else:
            last.text = _join(last.text, ln.text)
            last.page_end = ln.page
