"""Hybrid retrieval: BM25 + multilingual vectors -> RRF -> cross-encoder -> parent context.

Every stage can be switched off, and the ablation study runs this same code.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from ingestion.chunking.provisions import Unit

from ..core.config import settings
from ..services.corpus import Corpus, Entry
from .bm25 import BM25
from .text import Query, analyse
from .vectors import VectorIndex, passage_text


@dataclass(frozen=True)
class Config:
    bm25: bool = True
    dense: bool = True
    fusion: str = "rrf"  # rrf | interleave
    rerank: bool = True
    contextual: bool = True  # heading path indexed with each passage, and parent context returned
    expand: bool = True  # add glossary equivalents for romanised terms
    lookup: bool = True  # recognised references such as "Article 16" enter the candidate set directly
    bm25_k: int = settings.bm25_top_k
    dense_k: int = settings.dense_top_k
    rrf_k: int = settings.rrf_k
    bm25_weight: float = settings.bm25_weight
    dense_weight: float = settings.dense_weight
    candidates: int = settings.candidate_k
    final: int = settings.final_k


@dataclass
class Hit:
    unit: Unit
    score: float
    bm25_rank: int | None = None
    dense_rank: int | None = None
    rerank: float | None = None


@dataclass
class Result:
    query: Query
    hits: list[Hit]
    timings: dict[str, int] = field(default_factory=dict)


def rrf(lists: list[tuple[list[str], float]], k: int) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking, weight in lists:
        for rank, key in enumerate(ranking, 1):
            scores[key] = scores.get(key, 0) + weight / (k + rank)
    return dict(sorted(scores.items(), key=lambda x: -x[1]))


def interleave(lists: list[list[str]]) -> dict[str, float]:
    order: list[str] = []
    for i in range(max(map(len, lists), default=0)):
        order += [r[i] for r in lists if i < len(r) and r[i] not in order]
    return {k: 1 / (i + 1) for i, k in enumerate(order)}


class Retriever:
    def __init__(self, corpus: Corpus, client, embedder=None, reranker=None, contextual: bool = True):
        self.corpus, self.reranker, self.contextual = corpus, reranker, contextual
        self.units = {u.id: u for u in corpus.units}
        self.bm25 = BM25([(u.id, passage_text(u, g, contextual)) for u in corpus.units for g in ("ne", "en")])
        self.vectors = VectorIndex(client, embedder, corpus.units, corpus.fingerprint, contextual) if embedder else None

    def _lookup(self, q: Query) -> list[str]:
        out = []
        for u in self.corpus.units:
            if u.article in q.articles or u.schedule in q.schedules or (u.kind == "outline" and u.part in q.parts):
                out.append(u.id)
        return out

    def search(self, text: str, cfg: Config = Config(), part: int | None = None) -> Result:
        q = analyse(text)
        if not cfg.expand:
            q.expansion = ""
        t = {}
        lists: list[tuple[list[str], float]] = []
        ranks: dict[str, dict[str, int]] = {"b": {}, "d": {}}
        t0 = time.perf_counter()
        if cfg.bm25:
            r = [k for k, _ in self.bm25.search(q.search_text, cfg.bm25_k * (4 if part else 1)) if not part or self.units[k].part == part][: cfg.bm25_k]
            ranks["b"] = {k: i for i, k in enumerate(r, 1)}
            lists.append((r, cfg.bm25_weight))
        t["bm25"] = _ms(t0)
        t0 = time.perf_counter()
        if cfg.dense and self.vectors:
            r = [k for k, _ in self.vectors.search(q.search_text, cfg.dense_k, part)]
            ranks["d"] = {k: i for i, k in enumerate(r, 1)}
            lists.append((r, cfg.dense_weight))
        t["dense"] = _ms(t0)
        fused = rrf(lists, cfg.rrf_k) if cfg.fusion == "rrf" else interleave([r for r, _ in lists])
        if cfg.lookup and (named := self._lookup(q)):
            bonus = 1 + max(fused.values(), default=0)
            for k in named:  # keep fused order within the named provisions
                fused[k] = fused.get(k, 0) + bonus
            fused = dict(sorted(fused.items(), key=lambda x: -x[1]))
        hits = [Hit(self.units[k], s, ranks["b"].get(k), ranks["d"].get(k)) for k, s in list(fused.items())[: cfg.candidates]]
        t0 = time.perf_counter()
        if cfg.rerank and self.reranker and hits:
            self._rerank(q, hits)
            if cfg.lookup and (q.articles or q.schedules or q.parts):
                named = set(self._lookup(q))
                hits.sort(key=lambda h: (h.unit.id in named, h.score), reverse=True)
        t["rerank"] = _ms(t0)
        return Result(q, hits, t)

    def _rerank(self, q: Query, hits: list[Hit]) -> None:
        langs = ("ne", "en") if q.language == "mixed" else (q.language,)
        pairs = [passage_text(h.unit, g, self.contextual) for h in hits for g in langs]
        scores = self.reranker.score(q.search_text, pairs)
        if q.expansion:  # a romanised term means little to the reranker; its glossary equivalent does
            scores = [max(a, b) for a, b in zip(scores, self.reranker.score(q.expansion, pairs))]
        n = len(langs)
        for i, h in enumerate(hits):
            h.rerank = h.score = max(scores[i * n:(i + 1) * n])
        hits.sort(key=lambda h: -h.score)


def _ms(t0: float) -> int:
    return round((time.perf_counter() - t0) * 1000)


def ancestors(corpus: Corpus, pid: str) -> list[Entry]:
    out = []
    e = corpus.entries.get(pid)
    while e and e.parent:
        e = corpus.entries[e.parent]
        out.append(e)
    return out[::-1]
